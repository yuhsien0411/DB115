#!/usr/bin/env bash
# 驗證 pgbench 對照落差的機制（報告 4.3 第 5 點）：hot80 的吞吐是不是被「commit 的 WAL fsync」卡住。
# 交錯重跑（tx/crosscheck.sh）發現：吞吐掉到 1/3 的時段兩種量測端一起掉，而且掉的時候 IO:WALSync、
# LWLock:WALWrite 變多、整機 iowait 上升。如果 hot80 真的是受 fsync 延遲限制，把 synchronous_commit 關掉
# （commit 不等 fsync，只影響這次 pgbench 自己的連線，不改伺服器設定）吞吐應該大幅上升；
# uniform 的交易分散在 1,000 件商品上、可以多筆合併成一次 fsync，應該變化不大。
# 做法：hot80 c50 FOR UPDATE、uniform c200 FOR UPDATE，synchronous_commit on／off 交錯各 2 次；
# 每次前與 tx/cost.py 相同：tx_reset → VACUUM (ANALYZE) → CHECKPOINT，暖機 5 秒（不記錄）後量 30 秒。
#
# 用法（在 project/ 執行）：bash tx/fsync_check.sh [--out 資料夾]   約 6 分鐘，預設 tx/out/<台灣日期>_fsync_check
# 不能和 tx/run_all.sh、tx/crosscheck.sh 同時跑（共用 q01_tx 與同一個檔案鎖）。
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=tx/out/$(TZ=Asia/Taipei date +%Y%m%d)_fsync_check
[ "${1:-}" = "--out" ] && OUT=$2
[ -e "$OUT/fsync_check.txt" ] && { echo "$OUT 已經有結果，換一個 --out"; exit 1; }
mkdir -p "$OUT"
exec 9>tx/out/.run_all.lock
flock -n 9 || { echo "另一個交易實驗正在跑，等它結束再開始"; exit 1; }
exec > >(tee -a "$OUT/fsync_check.txt") 2>&1

DB=q01_tx
others=$(psql -X -d "$DB" -Atc "SELECT count(*) FROM pg_stat_activity WHERE datname = '$DB' AND pid <> pg_backend_pid()")
[ "$others" = 0 ] || { echo "$DB 還有 $others 條其他連線，請先關掉再跑"; exit 1; }

( while :; do echo "$(date +%s.%N) $(grep -E '^(cpu |procs_running)' /proc/stat | tr '\n' ' ')"; sleep 1; done ) > "$OUT/cpu_stat.txt" &
CPU_PID=$!
trap 'kill $CPU_PID 2>/dev/null' EXIT

# 交易腳本與 tx/cost.py 的 pgbench 對照完全相同（同一個產生函式）
python3 - "$OUT/x" <<'EOF'
import os, sys
sys.path.insert(0, "tx")
import cost
paths = cost.make_scripts(os.path.dirname(sys.argv[1]))
EOF
SCRIPTS=$OUT/cost/scripts

echo "== synchronous_commit 對照 $(TZ=Asia/Taipei date '+%F %T') 台灣時間；commit $(git rev-parse --short HEAD)；資料庫 $DB"
echo "== 伺服器設定：synchronous_commit=$(psql -X -d "$DB" -Atc 'SHOW synchronous_commit')，fsync=$(psql -X -d "$DB" -Atc 'SHOW fsync')，wal_sync_method=$(psql -X -d "$DB" -Atc 'SHOW wal_sync_method')"
for rep in 1 2; do
  for sc in on off; do
    for cell in "hot80 50" "uniform 200"; do
      set -- $cell; scen=$1 conc=$2 jobs=$(( conc < 8 ? conc : 8 ))
      psql -X -q -d "$DB" -c "CALL tx_reset(100000000)" -c "VACUUM (ANALYZE) products, orders, order_items" -c "CHECKPOINT" >/dev/null
      PGOPTIONS="-c synchronous_commit=$sc" pgbench -n -c "$conc" -j "$jobs" -T 5 -f "$SCRIPTS/${scen}_for_update.sql" "$DB" >/dev/null 2>&1 || true
      psql -X -q -d "$DB" -c "CALL tx_reset(100000000)" -c "VACUUM (ANALYZE) products, orders, order_items" -c "CHECKPOINT" >/dev/null
      w0=$(psql -X -d "$DB" -Atc "SELECT wal_sync FROM pg_stat_wal")
      echo
      echo "===== 第 $rep 次 synchronous_commit=$sc $scen c$conc FOR UPDATE 開始 $(date -u +%FT%TZ)"
      echo "\$ PGOPTIONS='-c synchronous_commit=$sc' pgbench -n -c $conc -j $jobs -T 30 -f ${scen}_for_update.sql $DB"
      PGOPTIONS="-c synchronous_commit=$sc" pgbench -n -c "$conc" -j "$jobs" -T 30 -f "$SCRIPTS/${scen}_for_update.sql" "$DB" 2>&1 \
        | grep -E "^(number of (clients|transactions actually|failed)|latency average|tps)"
      w1=$(psql -X -d "$DB" -Atc "SELECT wal_sync FROM pg_stat_wal")
      echo "[pg_stat_wal] 量測期間 WAL fsync 次數 $((w1 - w0))"
    done
  done
done
psql -X -q -d "$DB" -c "CALL tx_reset(100000000)" >/dev/null
echo; echo "== 完成 $(TZ=Asia/Taipei date '+%F %T') 台灣時間"
