#!/usr/bin/env bash
# 定時重跑 W15 正式批次（D48 之後的重跑；故障實驗不重跑）。
#
# 用法（組員自己下指令；正式數據不由 AI 代跑）：
#   bash tools/scheduled_rerun.sh                          # 下一個台灣時間 03:00 開跑
#   bash tools/scheduled_rerun.sh --at "2026-12-15 03:00"  # 指定台灣時間
#   bash tools/scheduled_rerun.sh --now                    # 立刻開跑
#   bash tools/scheduled_rerun.sh --steps "C B"            # 只跑指定的步驟（補跑；可寫進已有資料的批次）
#   bash tools/scheduled_rerun.sh --cancel                 # 取消（會先顯示排程內容，輸入 yes 才取消）
#
# 步驟名稱：main（主矩陣）、cross（交叉檢查）、C（實驗 C）、c50（只跑 PG hot80 c50，D54）、B（實驗 B）；暖機一律先跑。
# 含 main 或 cross 時，批次資料夾不能已有 runs.csv（同一輪會被後跑的蓋掉）。
# 指令下完就會脫離終端機在背景等待，關掉 VS Code 的終端機分頁也不影響。
# 但容器必須一直活著：VS Code 視窗不能關、Windows 不能登出／關機／睡眠（鎖定螢幕可以）。
#
# 順序：開跑前確認 → 暖機（煙霧測試，不採用）→ 主矩陣 → 交叉檢查 → 實驗 C → c50 → 實驗 B → 摘要。
# 任何一步失敗（開跑前確認沒過、有指令結束碼不為 0）就停在那一步，不往下跑，等人看 log。
# 全部紀錄寫在 <批次>/scheduled_run.log。
set -u
cd "$(dirname "$0")/.." || exit 1

OUT=results/20261214_rerun
STEPS="main cross C B"
AT=""
NOW=0
CANCEL=0
while [ $# -gt 0 ]; do
  case "$1" in
    --at) AT="$2"; shift ;;
    --now) NOW=1 ;;
    --out) OUT="$2"; shift ;;
    --steps) STEPS="$2"; shift ;;
    --cancel) CANCEL=1 ;;
    -h|--help) sed -n 2,21p "$0"; exit 0 ;;
    *) echo "未知參數：$1" >&2; exit 64 ;;
  esac
  shift
done

for st in $STEPS; do
  case "$st" in main|cross|C|c50|B) ;; *) echo "未知步驟：$st（可用 main cross C c50 B）" >&2; exit 64 ;; esac
done
has_step() { case " $STEPS " in *" $1 "*) return 0 ;; esac; return 1; }

PIDFILE="$OUT/scheduled_run.pid"
INFOFILE="$OUT/scheduled_run.info"
LOGFILE="$OUT/scheduled_run.log"
tw() { TZ=Asia/Taipei date -d "@$1" '+%Y-%m-%d %H:%M:%S'; }

if [ "$CANCEL" = 1 ]; then
  if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    echo "目前的排程：$(cat "$INFOFILE" 2>/dev/null)"
    echo "最新進度：$(grep '台灣\]' "$LOGFILE" 2>/dev/null | tail -1)"
    if pgrep -g "$(cat "$PIDFILE")" -f run_matrix.sh >/dev/null; then  # 只看這個排程自己的行程群組
      echo "⚠ 實驗正在執行中，取消會中斷正在跑的那一格，要重跑缺的格子。"
    fi
    read -r -p "確定要取消嗎？輸入 yes 確認，其他任何輸入都不取消：" ans
    if [ "$ans" != yes ]; then echo "沒有取消。"; exit 0; fi
    kill -TERM -- "-$(cat "$PIDFILE")" && echo "已取消（行程群組 $(cat "$PIDFILE")）。跑到一半的格子請看 $LOGFILE，必要時重跑缺的格子。"
    echo "[$(tw "$(date +%s)") 台灣] 已由 --cancel 取消" >>"$LOGFILE"
    rm -f "$PIDFILE" "$INFOFILE"
  else
    echo "沒有正在等待或執行的排程。"
  fi
  exit 0
fi

# ---------- 前景：檢查、算時間、脫離終端機 ----------
if [ -z "${SCHEDULED_RERUN_CHILD:-}" ]; then
  if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    echo "已經有一個排程在等待或執行（PID $(cat "$PIDFILE")），要重排先下 --cancel。" >&2
    exit 1
  fi
  if [ -e "$OUT/runs.csv" ] && { has_step main || has_step cross; }; then
    echo "$OUT 已經有 runs.csv，含主矩陣或交叉檢查的重跑要寫到新的資料夾（同一輪會被後跑的蓋掉），請用 --out 換一個名字；只補跑實驗 C、B 用 --steps \"C B\"。" >&2
    exit 1
  fi
  if [ "$NOW" = 1 ]; then
    TARGET=$(date +%s)
  elif [ -n "$AT" ]; then
    TARGET=$(TZ=Asia/Taipei date -d "$AT" +%s) || { echo "看不懂時間：$AT（格式例：2026-12-15 03:00）" >&2; exit 64; }
  else
    TARGET=$(TZ=Asia/Taipei date -d "today 03:00" +%s)
    [ "$TARGET" -le "$(date +%s)" ] && TARGET=$(TZ=Asia/Taipei date -d "tomorrow 03:00" +%s)
  fi
  if [ "$TARGET" -lt "$(( $(date +%s) - 60 ))" ]; then
    echo "指定的時間 $(tw "$TARGET") 已經過了。" >&2
    exit 64
  fi

  # 現在先做一次開跑前確認：到時候才失敗就白等一晚
  echo "現在先做一次開跑前確認（到了開跑時間還會再確認一次）："
  if ! python3 tools/preflight.py --concurrency 500; then
    echo
    echo "開跑前確認沒通過，沒有排程。處理好上面標失敗的項目（常見：VS Code 的 PostgreSQL 擴充套件、psql、網站還連著）再下一次。" >&2
    exit 1
  fi

  mkdir -p "$OUT"
  SCHEDULED_RERUN_CHILD=1 SCHEDULED_TARGET="$TARGET" setsid nohup bash "$0" --out "$OUT" --steps "$STEPS" \
    >>"$LOGFILE" 2>&1 </dev/null &
  echo $! >"$PIDFILE"
  mins=5; has_step main && mins=$((mins + 60)); has_step cross && mins=$((mins + 10))
  has_step C && mins=$((mins + 10)); has_step c50 && mins=$((mins + 5)); has_step B && mins=$((mins + 18))
  echo "台灣時間 $(tw "$TARGET") 開跑，步驟：暖機 $STEPS，寫到 $OUT/（下指令時間 $(tw "$(date +%s)")）" >"$INFOFILE"
  echo
  echo "已排程：台灣時間 $(tw "$TARGET") 開跑，結果寫到 $OUT/"
  echo "  步驟：暖機 → $STEPS，預計約 $mins 分鐘跑完"
  echo "  看進度：tail -f $LOGFILE"
  echo "  取消：  bash tools/scheduled_rerun.sh --cancel --out $OUT"
  echo "  提醒：VS Code 視窗不要關；Windows 接電源、睡眠設成「永不」、不要登出或關機（Win+L 鎖定可以）"
  exit 0
fi

# ---------- 背景：等時間、依序執行 ----------
log() { echo "[$(tw "$(date +%s)") 台灣] $*"; }
TARGET=$SCHEDULED_TARGET

log "排程啟動，等到 $(tw "$TARGET") 開跑（PID $$）"
# 用實際時鐘逐分鐘比對，不一次 sleep 到底：電腦若短暫睡眠，醒來後照樣在時間到時開跑
while [ "$(date +%s)" -lt "$TARGET" ]; do
  left=$(( TARGET - $(date +%s) ))
  sleep $(( left < 60 ? left : 60 ))
done
log "時間到，開始"

# 版本紀錄：重跑用的是哪一版程式
log "git HEAD：$(git rev-parse --short HEAD 2>/dev/null)"
dirty=$(git status --short -- run_cell.py run_matrix.sh tools/summarize.py tools/preflight.py loader pg redis 2>/dev/null)
[ -n "$dirty" ] && log "注意：下列程式有未提交的修改（照現在的檔案執行）：" && echo "$dirty"

# 容器若重啟過，服務可能沒起來；照 .devcontainer/start.sh 的做法叫起來
pg_isready -q || { log "PostgreSQL 沒有回應，嘗試啟動"; sudo pg_ctlcluster 16 main start; sleep 5; }
redis-cli ping >/dev/null 2>&1 || { log "Redis 沒有回應，嘗試啟動"; redis-server --daemonize yes --dir /home/student --port 6379; sleep 2; }

# 跑一步（log 在 $STEP_DIR）：run_matrix 本身遇到格子失敗不會回傳非 0，所以另外讀它 log 的「結束：N 個指令」
step() {
  local name="$1"; shift
  local rc last
  log "=== $name 開始：bash run_matrix.sh $*"
  bash run_matrix.sh "$@"
  rc=$?
  last=$(ls -t "$STEP_DIR"/matrix_*.log 2>/dev/null | head -1)
  if [ "$rc" != 0 ]; then
    log "=== $name 失敗（run_matrix 結束碼 $rc），停止，後面的步驟都沒跑。明細：$last"
    exit 1
  fi
  if ! grep -q "結束：0 個指令結束碼不為 0" "$last" 2>/dev/null; then
    log "=== $name 有指令結束碼不為 0，停止，後面的步驟都沒跑。明細：$last"
    grep "結束：" "$last" 2>/dev/null
    exit 1
  fi
  log "=== $name 完成"
}

T0=$(date +%s)
WARM="results/_warmup_$(TZ=Asia/Taipei date +%Y%m%d)"
STEP_DIR=$WARM; step "暖機（煙霧測試，不採用）" --smoke --no-crash --out "$WARM"
STEP_DIR=$OUT
log "步驟：$STEPS"
has_step main  && step "主矩陣"   --out "$OUT" --no-crash
has_step cross && step "交叉檢查" --out "$OUT" --no-main --no-crash --crosscheck
has_step C     && step "實驗 C"   --out "$OUT" --scenarios hot5 --concurrency 200 --no-crash
has_step c50   && step "PG hot80 c50" --out "$OUT" --backends pg --scenarios hot80 --concurrency 50 --no-crash
has_step B     && step "實驗 B"   --out "$OUT" --no-main --no-crash --nprod "1000 2000 4000 10000"

log "整批摘要"
python3 tools/summarize.py --dir "$OUT" --out "$OUT/summary.md" >/dev/null && log "摘要：$OUT/summary.md"
log "全部完成，共 $(( ($(date +%s) - T0) / 60 )) 分鐘"
rm -f "$PIDFILE" "$INFOFILE"
