#!/usr/bin/env bash
# pgbench 對照落差的交錯重跑（報告 4.3 第 5 點）
# 正式批次 tx/out/20261220 裡，hot80 的 FOR UPDATE c200、原子 UPDATE c50／c200 三格，pgbench（1 輪）比
# python 量測端（3 輪）低 45–61%。當時 pgbench 只跑 1 輪，而且排在 python 全部跑完之後，
# 分不出是「那一輪偏低」還是「兩種量測端行為不同」。這裡把兩種工具交錯各跑 3 輪：
#   第 1 輪 python → pgbench，第 2 輪 pgbench → python，第 3 輪 python → pgbench
# 格子：hot80 c50、hot80 c200 × FOR UPDATE、原子 UPDATE。
# 其中 hot80 c50 FOR UPDATE 當初兩邊只差 0.4%，留作對照組：它如果這次也對得上，代表這次的環境沒問題。
# 每次量測的程序與正式批次相同（tx/cost.py：暖機 10 秒、tx_reset → VACUUM → CHECKPOINT、30 秒），
# python 用 --first-round 取得與正式第 1–3 輪相同的亂數種子與寫法輪換；pgbench 保留逐筆紀錄（--keep-logs）。
#
# 用法（在 project/ 執行；q01_tx 要已經存在，先跑過 tx/setup.sh 或 tx/run_all.sh）：
#   bash tx/crosscheck.sh                 # 正式，約 20 分鐘，寫到 tx/out/<台灣日期>_crosscheck
#   bash tx/crosscheck.sh --out <資料夾>
#   bash tx/crosscheck.sh --smoke         # 煙霧測試，約 4 分鐘，寫到 tx/out/_smoke_crosscheck_<台灣日期>（不採用）
# 跑之前：關掉網站、psql 和其他壓測。不能和 tx/run_all.sh 同時跑（共用 q01_tx，用同一個檔案鎖）。
set -euo pipefail
cd "$(dirname "$0")/.."
DAY=$(TZ=Asia/Taipei date +%Y%m%d)
OUT="" SMOKE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --out) OUT=$2; shift 2 ;;
    --smoke) SMOKE=1; shift ;;
    *) echo "不認得的參數 $1"; exit 2 ;;
  esac
done
[ -n "$OUT" ] || { [ $SMOKE = 1 ] && OUT=tx/out/_smoke_crosscheck_$DAY || OUT=tx/out/${DAY}_crosscheck; }
if [ -e "$OUT/summary.md" ] || ls "$OUT"/r*_* >/dev/null 2>&1; then echo "$OUT 已經有結果，換一個 --out"; exit 1; fi
mkdir -p "$OUT"
exec 9>tx/out/.run_all.lock
flock -n 9 || { echo "另一個交易實驗（tx/run_all.sh 或 tx/crosscheck.sh）正在跑，等它結束再開始"; exit 1; }
exec > >(tee -a "$OUT/crosscheck.log") 2>&1

# 整機 CPU 取樣（每秒一次 /proc/stat 的 cpu 行與 procs_running）：落差如果又出現，用來看當時是不是有別的東西在搶 CPU。
# 正式批次 20261220 沒有這項紀錄，事後無法查證 pgbench 那段時間機器上的負載。
( while :; do echo "$(date +%s.%N) $(grep -E '^(cpu |procs_running)' /proc/stat | tr '\n' ' ')"; sleep 1; done ) > "$OUT/cpu_stat.txt" &
CPU_PID=$!
trap 'kill $CPU_PID 2>/dev/null' EXIT

DB=q01_tx
psql -d "$DB" -Atc "SELECT 1" >/dev/null 2>&1 || { echo "連不到 $DB：先跑 bash tx/setup.sh"; exit 1; }
others=$(psql -d "$DB" -Atc "SELECT count(*) FROM pg_stat_activity WHERE datname = '$DB' AND pid <> pg_backend_pid()")
if [ "$others" != 0 ]; then
  echo "$DB 還有 $others 條其他連線（網站、psql 或其他壓測？），請先關掉再跑"
  psql -d "$DB" -Atc "SELECT pid, application_name, client_addr, state FROM pg_stat_activity WHERE datname = '$DB' AND pid <> pg_backend_pid()"
  exit 1
fi

CELLS=(--cells hot80:50 hot80:200 --variants for_update atomic)
if [ $SMOKE = 1 ]; then
  ROUNDS=1 TIMING=(--duration 5 --warmup 2)
else
  ROUNDS=3 TIMING=()
fi

echo "== pgbench 對照交錯重跑 $(TZ=Asia/Taipei date '+%F %T') 台灣時間；輸出 $OUT；commit $(git rev-parse --short HEAD)"
git status --porcelain -- tx pg schema.sql | sed 's/^/   未提交：/' || true
t0=$(date +%s)
for r in $(seq 1 $ROUNDS); do
  if [ $((r % 2)) = 1 ]; then order="python pgbench"; else order="pgbench python"; fi
  for tool in $order; do
    echo; echo "== [$(TZ=Asia/Taipei date +%T)] 第 $r 輪 $tool"
    extra=()
    [ "$tool" = pgbench ] && extra=(--keep-logs)
    mkdir -p "$OUT/r${r}_$tool"
    python3 tx/cost.py --out "$OUT/r${r}_$tool" --db "$DB" --tool "$tool" "${CELLS[@]}" \
      --rounds 1 --first-round "$r" "${TIMING[@]}" "${extra[@]}" | tee "$OUT/r${r}_$tool/cost.txt"
  done
done

# 各次的原始輸出依時間順序併成一份（報告附錄 D-3 引用）
for f in $(for d in "$OUT"/r*_*/; do d=${d%/}; echo "$(grep -m1 -o '開始 [0-9T:+-]*' "$d/cost_raw.txt" | cut -d' ' -f2) $d/cost_raw.txt"; done | sort | cut -d' ' -f2); do
  echo "##### $(basename "$(dirname "$f")")（$f）"; cat "$f"; echo
done > "$OUT/cost_raw_all.txt"

echo; echo "== [$(TZ=Asia/Taipei date +%T)] 摘要（tx/crosscheck_summary.py）"
python3 tx/crosscheck_summary.py "$OUT" --ref tx/out/20261220 > "$OUT/summary.md"
cat "$OUT/summary.md"
echo; echo "== 完成，共 $(( ($(date +%s) - t0) / 60 )) 分鐘；摘要在 $OUT/summary.md"
