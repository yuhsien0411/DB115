# tx/：交易實驗（說明書五.8，評分 R3）

在專題系統上重現超賣，用三種方法修好，量出修好的代價，並證明系統實際跑在哪個隔離級別。
全部跑在專用資料庫 `q01_tx`（由 `q01` 複製），不動 `q01` 與主實驗結果。

## 一鍵跑完

```bash
cd project
bash tx/run_all.sh --smoke    # 先跑煙霧測試，約 3 分鐘，寫到 tx/out/_smoke_<日期>（不採用）
bash tx/run_all.sh            # 正式，約 40 分鐘，寫到 tx/out/<台灣日期>
python3 tools/build_tx_report.py --data tx/out/<日期>    # → 題01-C_交易實驗報告.pdf
```

跑之前：關掉網站、psql 和其他壓測。`setup.sh` 要求 `q01` 沒有連線，壓測要用掉 500 條連線（`max_connections` = 500）。
`run_all.sh` 用檔案鎖，同一時間只能跑一份；正式批次執行期間不要另外跑下面的單一腳本，它們會重設 `q01_tx`。

## 檔案

| 檔案 | 做什麼 | 輸出 |
|---|---|---|
| `setup.sh` | `createdb -T q01 q01_tx`；建 `tx_reset()`、`place_order_atomic()`；從正本自動產生 `place_order_nolock()`（只刪 `FOR UPDATE`，印 diff） | `setup.txt` |
| `functions.sql` | `tx_reset(庫存)`、修法二 `place_order_atomic()` | — |
| `two_sessions.py` | 兩個真的 psql 逐步重現（情境 A）與三種修法（B、C、D），每行輸出記時間，被擋住時查 `pg_stat_activity` | `two_sessions.txt` |
| `oversell_stress.py` | 500 人同時搶 100 件，四種寫法各 5 回合，結束後直接查資料庫 | `oversell.txt/.csv`、`oversell_buyers.csv` |
| `cost.py` | 代價矩陣：hot80 c50、hot80 c200、uniform c200 × 四種寫法 × 3 輪 × 30 秒；`--tool pgbench` 做對照 | `cost_runs.csv`、`cost_raw.txt`、`cost/<run>/` |
| `isolation.sh` | 隔離級別證據：設定、各連線路徑實際級別、程式碼 grep，加上 `rc_anomalies.py` | `isolation.txt` |
| `rc_anomalies.py` | READ COMMITTED 下仍會發生的五種異常（對照 REPEATABLE READ／SERIALIZABLE） | （併入 `isolation.txt`） |
| `summarize.py` | CSV → 報告用的 Markdown 表格（分段，報告以 `<!-- md: … -->` 引入） | `summary.md` |
| `crosscheck.sh` | pgbench 對照落差的交錯重跑：hot80 c50／c200 × FOR UPDATE／原子 UPDATE，python 與 pgbench 交錯各 3 輪（約 20 分鐘；`--smoke` 約 2 分鐘） | `tx/out/<日期>_crosscheck/` |
| `crosscheck_summary.py` | 交錯重跑的摘要：逐輪並排、時間順序（含 WAL 等待、整機 CPU／iowait）、pgbench 每秒吞吐、正式批次的 WAL 等待對照；報告用的段落是 `#timeline`、`#ref_wal` | `summary.md` |
| `fsync_check.sh` | 驗證 hot80 的吞吐受 commit 的 WAL fsync 限制：hot80 c50、uniform c200 的 FOR UPDATE，`synchronous_commit` on／off 交錯各 2 次（約 6 分鐘；只對 pgbench 自己的連線關閉，不改伺服器設定） | `tx/out/<日期>_fsync_check/fsync_check.txt` |
| `fsync_check_summary.py` | 上一項的摘要：吞吐、WAL fsync 次數、每次 fsync 合併的 commit 數；報告用的段落是 `#report` | `summary.md` |

## 四種寫法

| 名稱 | 函式 | 隔離級別 |
|---|---|---|
| nolock（重現用） | `place_order_nolock`（正本只刪 `FOR UPDATE`） | READ COMMITTED |
| for_update（修法一） | `place_order`（正本） | READ COMMITTED |
| atomic（修法二） | `place_order_atomic`（`UPDATE … WHERE stock >= qty`） | READ COMMITTED |
| serializable（修法三） | `place_order_nolock`，一字不改 | SERIALIZABLE |

## 已知狀況（寫進報告）

- SERIALIZABLE 在 hot80 下偶爾出現 PostgreSQL 內部錯誤 `XX000 new multixact has more than one updating member`。pgbench 16 遇到就中止該 client，所以代價主矩陣改用 `cost.py` 的 asyncpg 量測端（40001／40P01 重試、其他錯誤記為失敗，量測繼續）；pgbench 只做對照。
- 數百筆 SERIALIZABLE 交易同時在跑時，會出現 `53200 not enough elements in RWConflictPool`（PostgreSQL 依 `max_connections` 預配的衝突紀錄空間用完）。
