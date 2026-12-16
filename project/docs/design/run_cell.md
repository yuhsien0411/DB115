# 單格執行器 `run_cell.py`

一次執行實驗矩陣的一格，結束時 append 一列到批次資料夾的 `runs.csv`（預設 `results/<今天日期>/`，D39）。

## 終端機進度
以共用的 `tools/terminal_progress.py::Spinner` 在 stderr 顯示 `- \ | /` 與該階段的已用時間，每 0.2 秒更新。PG pgbench 的暖機、正式期分別顯示；統一負載器顯示暖機／正式期設定秒數，Redis 另顯示最後回寫等待。這是等待提示，不是依交易數估算的完成率。

動畫只在 stderr 為 TTY 且 `TERM` 不是 `dumb` 時啟用；非互動輸出不啟動執行緒。等待放在 context manager 內，正常結束、例外與 Ctrl+C 都先停止動畫並清掉該行，再交由原本的清理流程處理。stdout JSON、CSV、負載器及量測時序維持原介面；顯示執行緒只更新終端機，不讀取資料庫。

## 三種模式
| 模式 | 流程 | 對帳 |
|---|---|---|
| `--backend pg --tool pgbench`（主實驗） | pgbench 暖機（不開 log）→ 記錄每商品期初值 → 啟動取樣器 → pgbench 正式期（`-l`）→ 停止取樣器 → 期末值 → p95 | pgbench 回報的成功交易數 ＝ PG 期末 − 期初 |
| `--backend pg --tool loader`（交叉驗證） | 期初總數 → 負載器（指定 `--start-at`）→ 在正式期開始時啟動取樣器、正式期結束時停止 | 負載器成功總數（含暖機）＝ PG 增量 |
| `--backend redis` | 清掉 6379 上所有 `q01:` 舊 key → 期初總數 → `flush_worker init` → 啟動 worker → 負載器（正式期開始、結束各讀一次 `INFO persistence`／`INFO cpu`）→ SIGTERM worker（最後一次回寫） | 負載器成功總數（含暖機）＝ 最後回寫後的 PG 增量 |

實驗 B（`--scenario uniformN --nprod N`）走 pgbench 那一列，只是在 `q01_nprod` 以 `pgbench -D nprod=N -f pg/pg_uniformN.sql` 執行；其他模式不接受 `uniformN`（D46）。

## Redis 的干擾記錄（設計書第二節、第三節第 4、6 點，D46）
- **清 key**：開跑前用 `SCAN MATCH q01:*`＋`UNLINK` 刪掉前幾輪留下的計數與 meta key，只刪 `q01:` 前綴，不 FLUSHDB。網站每次啟動用新的 `web_<uuid>` run_id，且 preflight 已確認網站停止，所以不會刪到使用中的 key。刪除數寫 `redis_cleared_keys=N`。
- **BGSAVE**：課程 Redis 的 `save 60 10000` 可能在正式期內觸發。正式期開始與結束各讀一次 `rdb_saves`、`rdb_bgsave_in_progress`，`bgsave_in_measure`＝增加數＋結束時仍在進行的 1 次，也就是「和正式期有重疊的 BGSAVE 次數」。
- **redis-server CPU**：`used_cpu_user＋used_cpu_sys` 的增量 ÷ 兩次讀取間隔，寫 `redis_cpu_util`。遠低於 1.0 表示 Redis 沒吃滿，吞吐卡在負載器；接近 1.0 表示卡在 Redis 單執行緒。
- **PG checkpoint（D48）**：兩種方案、兩種工具都記。正式期開始與結束各讀一次 `pg_stat_bgwriter` 的 `checkpoints_timed`、`checkpoints_req`（PG 17 起改讀 `pg_stat_checkpointer`），相減寫 `checkpoints_in_measure=N; checkpoints_req_in_measure=M`；讀不到寫 `checkpoints_in_measure=?`。checkpoint 是整個叢集共用的，數的是正式期內開始的次數（checkpointer 在寫入期間就回報計數）。PG 16 的 `checkpoints_timed` 連「時間到了但資料庫閒置而跳過」的也算，壓測期間一定有 WAL，不會跳過，所以正式期內的增量就是實際做的次數；跨長時間看累計值時要記得這點。手動 `CHECKPOINT` 算在 req。只記錄，不改 `max_wal_size` 等設定（與 BGSAVE 相同理由）。pgbench 在正式期 pgbench 啟動前、結束後讀；loader 對準正式期的開始與結束。
- 兩次讀取都靠等待迴圈對準正式期的開始與結束（與 PG 取樣器同一套），等待期間仍每 0.2 秒檢查 worker 是否提早結束。

## 結束碼與作廢
| 結束碼 | 意義 | notes |
|---|---|---|
| 0 | 計數對帳一致，run 有效 | — |
| 1 | 對帳不一致 | `COUNT MISMATCH: ...` |
| 2 | run 作廢 | `RUN VOID: ...` |

不論結束碼為何，那一列都會寫入。判準 1 直接看這兩個標記。

作廢的情況：
- Redis 模式下，執行器每 0.2 秒檢查一次回寫 worker。worker 提早結束（例如 abort）時，立刻 kill 整個負載器行程群組，保留證據並跳過對帳。
- 負載器回報 `valid=false`，也就是有行程在指定開始時間前沒建好連線。

所有子行程（包括 pgbench）都在新的 session 中啟動。執行器結束、發生例外，或收到 SIGTERM／SIGHUP（Ctrl-C 也一樣）時，會以行程群組為單位 SIGKILL 仍存活的子行程，避免舊 worker 跟下一輪競態。

**例外**：執行器本身被 SIGKILL 時無法清理（T3 #6）。下一輪開始前，請先確認沒有殘留：`pgrep -af 'load.py|flush_worker|pgbench'`。

## 連線名額（D21）

PG 的 `max_connections`=500 是全伺服器共用的。一輪 PG 實驗在正式期需要「併發數＋取樣器 1 條」；網站、psql、VS Code 的資料庫工具等其他連線也會占名額。

| 情況 | 行為 |
|---|---|
| 併發數＋1 ≤ 500 | 取樣器開啟（`--sampler auto`） |
| 併發數＋1 > 500（例如 500 併發） | 取樣器自動關閉，notes 寫 `sampler=off (connection limit)`。判準 2 只看 200 併發，不受影響 |
| 加上其他連線後超過 500 | 預設：列出占用者（pid、帳號、資料庫、程式名稱、來源），以結束碼 1 中止，不建立結果目錄 |
| 同上，但加了 `--close-others` | 對其他 client 連線執行 `pg_terminate_backend`，notes 寫 `closed_others=N`。斷開後如果又有程式立刻重連（例如網站的連線池），仍會中止並提醒先停掉那個程式 |

`--close-others` 會斷開**所有**資料庫的其他 client 連線，包括你開著的 psql 和 VS Code 資料庫工具，執行前會先列出要斷開的連線。正式實驗時，建議一開始就先停掉網站。

## 欄位補充
- pgbench 模式的 `--warmup`、`--duration` 必須是整數秒，因為 pgbench `-T` 只接受整數。這樣實際執行時間、CSV 和吞吐的分母才會一致。
- `seed` 預設 `round*1000 + concurrency`，可用 `--seed` 覆寫。pgbench 的暖機用 `seed`、正式期用 `seed+1`。
- `hot_share_actual`：pgbench 模式只算正式期的每商品增量；負載器模式算全期（含暖機）。
- `worker_flush_ms`：每次回寫耗時的中位數。
- `worker_backlog`：相鄰快照之間計數增量的最大值，第一段從 init 的期初總數算起。它近似遺失視窗的大小，但不包含 MGET 到 PG commit 之間（約數十 ms）新增的計數，所以略為低估（T3 #10，接受為已知限制）。
- `mean_ms`：正式期成功請求的平均延遲（D46）。PG 由 pgbench 逐筆 log 計算，與 stdout 的 `latency average`（由吞吐推算）略有差距。
- `notes`：會寫入 `lock_share=<share_active_backends_on_lock>`、`sample_every=0.1s (actual …s); samples=N`（僅 PG，D41）、`redis_cleared_keys`／`bgsave_in_measure`／`redis_cpu_util`（僅 Redis，D46）、`checkpoints_in_measure`／`checkpoints_req_in_measure`（全部，D48）、`nprod=N; db=…`（僅實驗 B）以及 `tool=pgbench|loader`。

## 注意
- 每格開始前不會重設計數，靠期初、期末差來對帳，所以不同格可以連續跑。
- 方案 A、B 不可同時對 `q01` 執行（不變式 4）。
