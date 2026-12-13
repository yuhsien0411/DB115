# 開跑前確認 `tools/preflight.py`（D26）

壓測開始前一次確認三件事：沒有額外連線、沒有殘留行程、名額夠用。`run_matrix.sh` 開頭會自動呼叫；單獨跑 `run_cell.py` 之前也可以手動執行。

## 檢查項目
| 項目 | 怎麼查 | 不通過的影響 |
|---|---|---|
| 殘留行程 | `pgrep -af` 找 `load.py`、`flush_worker`、`pgbench`、`crash_test.py`、`web/server.py` | 殘留負載會汙染量測；網站的連線池斷開後會立刻重連 |
| PG 其他連線 | `pg_stat_activity` 中 `backend_type='client backend'`、不是自己的連線（所有資料庫都算，因為 `max_connections` 是全伺服器共用） | 占用 500 條上限，500 併發會連不上 |
| Redis 其他連線 | `CLIENT LIST` 中不是自己的連線 | 其他 client（網站 Redis 模式、`redis-cli MONITOR` 等）會分走 Redis 的單執行緒時間 |
| PG 名額 | `--concurrency` ≤ `max_connections`；取樣器多 1 條，不夠時只提醒，由 `run_cell.py` 自動關閉取樣器（D21） | — |
| Redis 名額 | `--concurrency` ≤ `maxclients` | — |
| 檔案描述元 | `ulimit -n` ≥ 併發數＋256 | 連線開到一半出現 `Too many open files` |

背景行程（autovacuum、checkpointer 等）不算 client，不會列出也不會斷開。

## `--close`
1. 對 PG 其他 client 連線執行 `pg_terminate_backend`；對 Redis 其他連線逐一執行 `CLIENT KILL ID`。
2. 等 `--settle` 秒（預設 2 秒），再重新檢查一次。仍有連線，表示有程式會自動重連，需要使用者停掉那個程式。

**不會砍任何行程**。殘留行程只列出來，理由與 `run_matrix.sh` 相同：可能是別人正在跑的實驗，不能替使用者決定（T7 #3）。

`--close` 會斷開你開著的 psql、VS Code 資料庫工具等**所有**其他連線，執行前請先存好工作。

## 自我測試 `tools/test_preflight.sh`
故意開一條 PG 連線（`pg_sleep`）和一條 Redis 連線（`BLPOP`），確認：只檢查時抓到各 1 條、結束碼 1；`--close` 之後結束碼 0；再檢查一次仍是 0。起始狀態不乾淨時不測，結束碼 2。

## 與 `run_matrix.sh` 的關係
`run_matrix.sh` 開頭用矩陣中最大的併發數呼叫本程式，輸出寫進 matrix log；給了 `--close-others` 就加 `--close`。沒通過時整批不開始，結束碼 1。每格之前仍由 `run_matrix.sh` 自己檢查殘留行程；連線名額則由 `run_cell.py` 每格再檢查（D21）。

## CLI
見 [interfaces.md §6](../interfaces.md#6-腳本-cli)。
