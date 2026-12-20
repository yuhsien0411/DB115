#!/usr/bin/env bash
# 交易實驗（說明書五.8）一鍵跑完：建 q01_tx → 兩條 session → 500 人搶 100 件 → 代價矩陣 → pgbench 對照 → 隔離級別 → 摘要
# 用法（在 project/ 執行）：
#   bash tx/run_all.sh                       # 正式，約 40 分鐘，寫到 tx/out/<台灣日期>
#   bash tx/run_all.sh --out tx/out/20261222 # 指定資料夾
#   bash tx/run_all.sh --smoke               # 煙霧測試，約 5 分鐘，寫到 tx/out/_smoke_<台灣日期>（不採用）
# 跑之前：關掉網站、psql、其他壓測（setup 要求 q01 沒有連線；壓測要用到 500 條連線）。
set -euo pipefail
cd "$(dirname "$0")/.."
DAY=$(TZ=Asia/Taipei date +%Y%m%d)
OUT="" SMOKE=0 SETUP=1
while [ $# -gt 0 ]; do
  case "$1" in
    --out) OUT=$2; shift 2 ;;
    --smoke) SMOKE=1; shift ;;
    --no-setup) SETUP=0; shift ;;
    *) echo "不認得的參數 $1"; exit 2 ;;
  esac
done
[ -n "$OUT" ] || { [ $SMOKE = 1 ] && OUT=tx/out/_smoke_$DAY || OUT=tx/out/$DAY; }
if [ -e "$OUT/cost_runs.csv" ]; then echo "$OUT 已經有結果，換一個 --out"; exit 1; fi
mkdir -p "$OUT"
# 同一時間只能有一個交易實驗在跑（大家共用 q01_tx；重設會互相干擾）
exec 9>tx/out/.run_all.lock
flock -n 9 || { echo "另一個 tx/run_all.sh 正在跑，等它結束再開始"; exit 1; }
exec > >(tee -a "$OUT/run_all.log") 2>&1

if [ $SMOKE = 1 ]; then
  OVERSELL=(--rounds 1)
  COST=(--cells hot80:50 uniform:200 --rounds 1 --duration 5 --warmup 2)
  CROSS=(--cells hot80:50 --rounds 1 --duration 5 --warmup 2)
else
  OVERSELL=()
  COST=()
  CROSS=(--rounds 1)
fi

echo "== 交易實驗 $(TZ=Asia/Taipei date '+%F %T') 台灣時間；輸出 $OUT；commit $(git rev-parse --short HEAD)"
git status --porcelain -- tx pg schema.sql | sed 's/^/   未提交：/' || true
t0=$(date +%s)
step() { echo; echo "== [$(TZ=Asia/Taipei date +%T)] $1"; }

if [ $SETUP = 1 ]; then
  step "0/6 建立 q01_tx"
  bash tx/setup.sh | tee "$OUT/setup.txt"
fi
step "1/6 兩條 session 逐步重現（tx/two_sessions.py）"
python3 tx/two_sessions.py > "$OUT/two_sessions.txt"
grep "判定" "$OUT/two_sessions.txt"
step "2/6 500 人搶 100 件（tx/oversell_stress.py）"
python3 tx/oversell_stress.py --out "$OUT" "${OVERSELL[@]}" | tee "$OUT/oversell.txt"
step "3/6 代價矩陣（tx/cost.py，python 量測端）"
python3 tx/cost.py --out "$OUT" "${COST[@]}" | tee "$OUT/cost.txt"
step "4/6 pgbench 對照（tx/cost.py --tool pgbench）"
mkdir -p "$OUT/pgbench"
python3 tx/cost.py --out "$OUT/pgbench" --tool pgbench "${CROSS[@]}" | tee "$OUT/pgbench/cost.txt"
step "5/6 隔離級別證據（tx/isolation.sh）"
bash tx/isolation.sh > "$OUT/isolation.txt"
sed -n '/== 4/,$p' "$OUT/isolation.txt"
step "6/6 摘要（tx/summarize.py）"
python3 tx/summarize.py "$OUT" > "$OUT/summary.md"
echo "已寫入 $OUT/summary.md"
echo
echo "== 完成，共 $(( ($(date +%s) - t0) / 60 )) 分鐘。下一步：python3 tools/build_tx_report.py --data $OUT"
