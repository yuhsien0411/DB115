# 介面規格

修改任何介面時，同一次交付要更新本檔，並在 [decisions.md](decisions.md) 記一筆。
標示「草案」的項目尚未實作，實作者可提出修改。

## 1. 資料庫 `q01`

DDL 見 [`../schema.sql`](../schema.sql)（可重跑，重跑後計數歸零）。

| 物件 | 用途 |
|---|---|
| `products.view_count bigint` | 計數正本。方案 A 直接 `+1`；方案 B 由回寫 worker 寫入 |
| `view_flush_log(run_id, flushed_at, product_id, snapshot)` | 方案 B 每次回寫時，只記有變動的商品，用來畫故障時間軸 |
| `products.price`、`orders.amount`、`order_items.unit_price` | `numeric(10,2)`，與 seed 相同（D36 撤銷 D16 的整數元） |
| `q01_order_id_seq` | 下單實驗的新訂單編號，從 1,000,001 開始 |
| `place_order(customer int, products int[], qty int[]) → int` | 下單交易；回傳新訂單編號，庫存不足時回傳 NULL。設計見 [design/pg_line.md](design/pg_line.md) |
| `orders.status = 'pending'` | 標記下單實驗的訂單；重跑 schema.sql 會刪除 |

## 2. Redis key

| key | 型別 | 說明 |
|---|---|---|
| `q01:<run_id>:views:<product_id>` | string（整數） | 從 PG 的 `view_count` 初始化，之後只會 `INCR` |
| `q01:<run_id>:meta` | hash | `started_at`、`baseline_sum`、`status` |

課程 Redis 在 port 6379；故障實驗用私有 Redis，預設 port 6380，不持久化。
`run_cell.py --backend redis` 每輪開跑前以 `SCAN MATCH q01:*`＋`UNLINK` 刪掉所有 `q01:` 開頭的舊 key（不用 FLUSHDB），notes 寫 `redis_cleared_keys=N`；跑完一格後 6379 應只有本輪的 1,001 個 key（D46）。

不變式見 [`../README.md`](../README.md)。

## 3. run_id

一般格：`<backend>_<scenario>_c<concurrency>_r<round>_<yyyymmddHHMMSS>`
故障實驗：`crash_<scenario>_c<concurrency>_T<interval>_r<repeat>_<yyyymmddHHMMSS>`

- backend：`pg`（pgbench）、`pgl`（PG ＋ 統一負載器）、`redis`
- scenario：`hot80`、`uniform1000`、`hot5`；實驗 B 寫成 `uniformN<N>`（例：`pg_uniformN2000_c200_r1_…`）

例：`pg_hot80_c200_r1_20261105143000`

## 4. 流量分布

| scenario | 定義 |
|---|---|
| `hot80` | 80% 的請求均勻落在商品 1–5，20% 均勻落在 6–1000 |
| `uniform1000` | 均勻落在 1–1000 |
| `hot5` | 100% 均勻落在 1–5（補充組；設計書實驗 C） |
| `uniformN` | 均勻落在 1–N，N 由 `--nprod` 指定（設計書實驗 B）；只在 `q01_nprod`（products 10,000 列，`tools/make_nprod.sh` 建立）以 pgbench 跑。runs.csv 的 scenario 欄寫 `uniformN`，N 寫在 notes 的 `nprod=N` |

## 5. 結果目錄與 CSV

- 正式量測依批次分資料夾：`results/<YYYYMMDD>/`（開跑當天日期，D39；第一批是 `results/20261024/`）。以下 `<批次>` 指這個資料夾；煙霧測試固定放 `results/_smoke/`，觀察用放 `results/_watch/`。
- 每輪一個目錄：`<批次>/<run_id>/`。CSV 的 `raw_log_path`、`summary_path` 是相對專案根目錄的路徑（含批次資料夾）；每輪目錄內的 JSON／log 記的是執行當時的路徑，搬移批次時不改。
- 每輪一列，append 到 `<批次>/runs.csv`，欄位照 [`../results/runs_template.csv`](../results/runs_template.csv)。
- 故障實驗每次一列，append 到 `<批次>/failures.csv`，欄位照 [`../results/failure_template.csv`](../results/failure_template.csv)。
- p95 一律採 nearest-rank（第 ceil(0.95N) 筆），單位 ms。`mean_ms` 是同一批成功請求逐筆延遲的算術平均（D46；舊批次沒有這欄）。pgbench stdout 的 `latency average` 由「併發 × 時間 ÷ 交易數」推算，會比 `mean_ms` 略高（煙霧測試差 1–5%）。
- 寫入時若既有 CSV 的表頭是舊版，照舊表頭寫、新欄位不寫，並在 stderr 警告（`tools/csv_append.py`）；新批次一律用範本表頭。
- 整批執行的紀錄：`<批次>/matrix_<yyyymmddHHMMSS>.log`；摘要：`<批次>/summary.md`（由 `tools/summarize.py` 產生，可隨時重建）。範本 `runs_template.csv`、`failure_template.csv` 留在 `results/` 根目錄。

## 6. 腳本 CLI

以下指令都從 `project/` 執行。

### `run_cell.py`：跑矩陣的一格（設計：[design/run_cell.md](design/run_cell.md)）
```
python3 run_cell.py --backend pg|redis [--tool pgbench|loader] --scenario hot80|uniform1000|hot5|uniformN
                    [--nprod N] --concurrency C --round R [--warmup 30] [--duration 60] [--interval 5]
                    [--seed S] [--db q01] [--pgbench-jobs 16] [--results results] [--note TEXT]
                    [--sampler auto|on|off] [--sample-every 0.1] [--close-others]
```
- `--scenario uniformN --nprod N`：實驗 B，只限 `--backend pg --tool pgbench`；`--db` 預設改為 `q01_nprod`，開跑前確認 products 有完整的 1–N。pgbench 以 `-D nprod=N` 執行 `pg/pg_uniformN.sql`；`hot_share_actual` 留空，notes 加 `nprod=N; db=…`。
- Redis 模式的 notes 另有：`redis_cleared_keys=N`（開跑前刪掉的 `q01:` 舊 key）、`bgsave_in_measure=N`（正式期內有重疊的 BGSAVE 次數＝期間 `rdb_saves` 增加數＋結束時仍在進行的 1 次；結束時仍在進行另寫 `bgsave_in_progress_at_end=1`）、`redis_cpu_util=0.xx`（redis-server 在正式期的 `used_cpu_user＋used_cpu_sys` 增量 ÷ 經過秒數，1.0＝一核）。負載提早結束時這兩個值寫 `?`（D46）。
- 所有模式的 notes 另有：`checkpoints_in_measure=N`（正式期內開始的 PG checkpoint 次數，`pg_stat_bgwriter` 的 timed＋req 增量）、`checkpoints_req_in_measure=M`（其中因 WAL 寫滿觸發的次數）；讀不到時寫 `checkpoints_in_measure=?`（D48）。
- runs.csv 的 `mean_ms`：PG 由 `p95_pgbench.py`、負載器由 `loader_summary.json` 帶入。
- `--sample-every`：鎖等待取樣間隔，預設 0.1 秒（提案判準 2 規定每 100 ms，D41）。notes 會寫 `sample_every=0.1s (actual …s); samples=N`。
- PG 模式開跑前會檢查連線名額（需要：併發數＋取樣器 1 條，上限 `max_connections`=500）。名額不足時預設列出占用者並以結束碼 1 中止，不建立結果目錄；加 `--close-others` 會先斷開其他 client 連線。
- `--sampler auto`（預設）在名額不夠時關閉取樣器，例如 500 併發。關閉時 notes 會寫 `sampler=off`，`pg_connections_actual` 和 `lock_share` 留空。
- 輸出：`<批次>/<run_id>/`（原始 log、`cell_summary.json`），並 append 一列到 `<批次>/runs.csv`；`--results` 預設 `results/<今天日期>`。
- 結束碼：0 表示對帳一致且有效；1 表示對帳不一致（notes 有 `COUNT MISMATCH`）；2 表示 run 作廢（notes 有 `RUN VOID`）。不論哪一種，那一列都會寫入。
- pgbench 模式的 `--warmup`、`--duration` 必須是整數秒。
- 互動終端機的 stderr 顯示 `- \ | /` 旋轉圖示、目前等待階段與已用時間；PG pgbench 分暖機／正式期，負載器顯示設定的暖機與正式秒數。stderr 非 TTY 或 `TERM=dumb` 時不顯示動畫。stdout 仍輸出原本的結果 JSON。

### `loader/load.py`：統一負載器（設計：[design/loader.md](design/loader.md)）
```
python3 loader/load.py --backend pg|redis --scenario S --concurrency C --run-id ID --out DIR
                       [--warmup 30] [--duration 60] [--procs 8] [--seed 1] [--timeout 10]
                       [--stop-on-error] [--ack-log] [--start-at EPOCH] [--pg-db q01] [--redis-port 6379]
```
- 輸出：`lat_us.<i>.bin`（正式期逐筆延遲，uint32 微秒）、`part.<i>.json`、`sent_per_product.json`（全期每商品成功次數，index 0 不用）、`loader_summary.json`。
- `--ack-log`（故障實驗用，D41）：另輸出 `ack_us.<i>.bin`（每筆成功請求收到回應的時刻）與 `fail_sent_us.<i>.bin`（每筆失敗／逾時請求的送出時刻），都是 uint64 微秒、距 `loader_summary.json` 的 `t_start`。
- `loader_summary.json` 另含暖機期的計數（`successful_ops_warmup`、`error_ops_warmup`、`unknown_ops_warmup`）、`late_start_s`、`valid`，以及正式期成功請求的平均延遲 `mean_ms`（D46）。
- 結束碼：任一負載行程異常，或有行程趕不上開始時間（`valid=false`）時為 1。

### `redis/flush_worker.py`：快照回寫（設計：[design/flush_worker.md](design/flush_worker.md)）
```
python3 redis/flush_worker.py init --run-id ID [--pg-db q01] [--redis-port 6379]
python3 redis/flush_worker.py run  --run-id ID --interval T [--log FILE.jsonl] [...]
```
- 結束碼：0 正常；2 表示 init 時 run 已存在；3 表示 key 遺失、計數倒退或 Redis 重啟，run 作廢。
- 事件記錄格式見 [design/flush_worker.md](design/flush_worker.md#事件記錄jsonl)。
- `run` 收到 SIGTERM 時會做最後一次回寫再結束。

### `redis/crash_test.py`：遺失視窗實驗（設計：[design/crash_test.md](design/crash_test.md)）
```
python3 redis/crash_test.py --interval T [--repeat N] [--concurrency 200] [--scenario hot80]
                            [--kill-after 30] [--phase 0.8] [--port 6380] [--procs 8]
                            [--batch YYYYMMDD] [--out-root results/<batch>] [--csv results/<batch>/failures.csv]
```
- `--repeat N` 是「第幾次重複」，只寫進 run_id 與 CSV，不會重複執行；要跑 3 次就呼叫 3 次（`--repeat 1`、`2`、`3`）（D29）。
- `--batch` 預設今天日期；補跑舊批次用 `--batch 20261024`。
- 輸出：`<批次>/<run_id>/`（`flush.jsonl`、負載器結果、`crash_summary.json`），並 append 一列到 `failures.csv`。notes 會寫判準 3 的門檻 `bound=acks_after_last_snapshot=…`（最後一批寫入 PG 的快照取得後才確認成功的請求數，D41）、少算量的上下界、實際中斷相位，以及判定（PASS、FAIL、UNCERTAIN 或 VOID）；`ref throughput*T` 是舊門檻，只留參考。
- `--kill-after` 預設 30：負載先跑滿 30 秒（暖機，對應提案共同條件），再以下一批快照的取得時刻為起點、過 `phase × T` 秒中斷（D46）。負載器的開始時刻由本程式以 `--start-at` 指定。
- failures.csv 另有 `R_ops_per_s`（已確認成功次數 ÷ 負載時間）與 `loss_ratio`（少算下界 ÷（R × phase × T），設計書實驗 D 預期 0.9–1.05）；notes 另寫 `kill_after=…; load_before_crash_s=…`（中斷時負載已跑的秒數）與 `flush_ms_median=…; flush_ms_max=…`（本次所有回寫耗時）。
- 指定的 port 已有 Redis 在跑時，會拒絕執行。
- 互動終端機的 stderr 在等待中斷相位及收尾時顯示旋轉圖示與已用時間；非 TTY 或 `TERM=dumb` 時不顯示動畫。

### `pg/sample_waits.py`：鎖等待取樣（設計：[design/pg_line.md](design/pg_line.md)）
```
python3 pg/sample_waits.py --out DIR [--db q01] [--every 0.1]
```
- 會一直跑到收到 SIGTERM／SIGINT 為止。輸出 `waits.csv`、`waits_summary.json`。

### `pg/p95_pgbench.py`
```
python3 pg/p95_pgbench.py '<結果目錄>/pgbench_log.*'
```
- 以 JSON 印出 `p95_ms`、`mean_ms`、`successful_samples`。

### `run_matrix.sh`：跑完整矩陣（設計：[design/run_matrix.md](design/run_matrix.md)）
```
bash run_matrix.sh [--rounds "1 2 3"] [--concurrency "50 200 500"] [--scenarios "hot80 uniform1000"]
                   [--backends "pg redis"] [--interval 5] [--hot5] [--crash-t "1 5"] [--crash-repeat 3]
                   [--no-crash] [--no-main] [--crash-only] [--crosscheck] [--nprod "1000 2000 4000 10000"]
                   [--close-others] [--smoke] [--dry-run] [--out DIR]
```
- 對照實驗設計書的其他實驗（D46），用同一個 `--out` 批次資料夾，摘要會一起彙整：
  - `--crosscheck`：主矩陣之後加跑工具交叉檢查，`run_cell.py --backend pg --tool loader`，c200 × hot80／uniform1000 × `--rounds`。
  - `--nprod "LIST"`：加跑實驗 B，`--scenario uniformN --nprod N --db q01_nprod`，只跑 PG、c200 × `--rounds`；每格前 VACUUM 的是 `q01_nprod`。
  - `--no-main`：跳過主矩陣；`--crash-only`：只跑 `--crash-t` 指定的故障實驗（同時取消 `--crosscheck`、`--nprod`）。
  - 實驗 C 不用新選項：`--scenarios hot5 --concurrency 200 --no-crash`。
- 每格前檢查殘留行程、執行 `VACUUM (ANALYZE) products`（D24），再呼叫 `run_cell.py`；VACUUM 失敗時該格 notes 加 `vacuum_failed`。故障實驗呼叫 `redis/crash_test.py`；最後寫 `<批次>/summary.md`。`--out DIR` 指定批次資料夾，預設 `results/<開跑當天日期>`；`--dry-run` 不建資料夾。
- `--smoke`：暖機 1 秒、正式 3 秒、故障實驗 20 併發 1 次（`--kill-after 2`），預設寫到 `results/_smoke/`，有給 `--out` 時寫到該處。
- 輸出：`<批次>/matrix_<yyyymmddHHMMSS>.log`（每個指令的開始與結束碼）。個別格失敗不會中止整批。
- `RUN [目前/總數]` 與 `EXIT ... [目前/總數] 完成 N%` 顯示整批進度，按實際實驗指令數計算；每次呼叫故障實驗算一項，失敗的指令也算已執行。摘要不計入百分比。`--dry-run` 維持只印指令。
- 開頭以最大併發數（含交叉檢查、實驗 B、故障實驗的 200）呼叫 `tools/preflight.py`（有 `--close-others` 時加 `--close`），沒通過就不開始（D26）。
- 結束碼：0 跑完且摘要成功；1 有殘留行程或開跑前確認沒通過而中止；3 摘要失敗；64 未知參數。

### `tools/preflight.py`：開跑前確認（設計：[design/preflight.md](design/preflight.md)）
```
python3 tools/preflight.py [--db q01] [--redis-host localhost] [--redis-port 6379]
                           [--concurrency 500] [--close] [--settle 2]
```
- 檢查殘留行程（實驗四支＋`web/server.py`）、PG 與 Redis 的其他 client 連線、PG／Redis 名額、`ulimit -n`。
- `--close`：斷開 PG（`pg_terminate_backend`）與 Redis（`CLIENT KILL ID`）的其他連線，等 `--settle` 秒後再確認。不砍行程。
- 結束碼：0 全部通過；1 有項目沒通過；2 連不上 PG 或 Redis。
- 自我測試：`bash tools/test_preflight.sh`（會斷開其他連線）。

### `tools/summarize.py`：量測摘要（設計：[design/summarize.md](design/summarize.md)）
```
python3 tools/summarize.py [--dir results/<批次>] [--runs <dir>/runs.csv] [--failures <dir>/failures.csv]
                           [--out <dir>/summary.md] [--rounds 3] [--duration 60|any] [--interval 5]
                           [--rerun results/<批次>_rerun]
```
- 沒給 `--dir` 時用 `results/` 底下最新、已有 `runs.csv` 的日期批次。
- 只取正式期 `--duration` 秒、Redis 回寫間隔 `--interval` 秒的列；同一格同一輪有多次時只取最後一次。
- `--rerun`：重跑資料夾（同樣篩選）。表 S 超過 1.10、且重跑資料夾有同一格的，改標「已重跑」並在表下並列重跑結果，摘要開頭不再列為需要重跑；其他表不受影響（D56）。
- 輸出 Markdown：表 1 吞吐、平均延遲與 p95（含 Redis CPU、正式期 BGSAVE）、表 2 鎖競爭代價（p95 熱點 − p95 均勻）、表 3 鎖等待取樣頻率、表 4 遺失視窗（含 `loss_ratio`、回寫耗時、負載是否滿 30 秒）、表 5 判準逐輪判定，以及設計書對照用的表 S 穩定性、表 A 實驗 A 預期、表 X 工具交叉檢查、表 B 商品數 N、表 C hot5 ÷ hot80（D46）。沒給 `--out` 時印到 stdout。
- 讀每輪 `raw_log_path` 下的 `waits.csv`、`waits_summary.json`；排除 notes 含 `RUN VOID`、`MISMATCH` 或吞吐／p95 缺值的列；表 4 另排除 `criterion3=VOID` 與 notes 無法解析的故障實驗。

### `pg/order_tx.sql`
pgbench 腳本，呼叫 `place_order`。用法見 [design/pg_line.md](design/pg_line.md)。

## 7. 本機電商網站（D15、D17、D18、D36、D37）

從 `/workspace` 依序執行：

```bash
bash project/security/setup_web_role.sh
python3 project/web/server.py [--db q01] [--db-user q01_web] [--db-host 127.0.0.1]
                              [--port 8000] [--counter pg|redis] [--interval 1|5]
```

D37 起沒有 `--init-demo`：網站直接使用 public 表，啟動時只檢查 `public.order_requests`、`public.cart_items`（D38）存在。執行期連線池與 advisory lock（鍵 `q01_web`，同時只允許一個網站行程）預設使用 q01_web／127.0.0.1，密碼由 asyncpg 自動取得；連線或權限失敗提示 setup_web_role.sh。正式壓測前必須停站（`tools/preflight.py` 會擋）。

HTTP 綁定 127.0.0.1。前台 `http://127.0.0.1:8000/`；後台 `http://127.0.0.1:8000/admin/`，共用單一程序，以 Ctrl+C 或 SIGTERM 正常停止。前台不提供後台連結。靜態檔為 common.css／common.js、store/index.html／store.js、admin/index.html／admin.js，HTTP 只提供明列白名單路徑。

### 資料模型與金額

網站用 public 的 customers（只讀 customer_id、name）、products、orders(order_id,customer_id,order_date,status,amount)、order_items、view_flush_log，加上冪等紀錄 order_requests(request_id PK, order_id UNIQUE FK) 與購物車 cart_items(customer_id, product_id) PK → quantity（1–10,000）, added_price numeric(10,2), added_at（D38）。完整約束見 project/schema.sql。下單在同一交易內：advisory lock(request_id) → 查 order_requests → 鎖商品列、檢查庫存與 expected_total → `place_order()` → 寫 order_requests → 刪除該顧客購物車中已下單的商品。

購物車（D38）存在 PostgreSQL，每位顧客一台，換分頁、換瀏覽器都在；加入購物車不扣庫存，也不預留庫存。added_price 是第一次加入時的價格，之後改數量不變；它和成交價 unit_price 一樣是當時的事實，不是現價的副本。結帳時只刪本次下單的商品，結帳期間在其他分頁新加入的商品留在車上。瀏覽器只保存結果未確認的結帳（localStorage `q01-checkout`：request_id、送出內容與當時畫面），以同一 request_id 重試；舊的 `q01-cart` 啟動時刪除。

price、amount、unit_price 均為 PostgreSQL `numeric(10,2)`（D36，與 seed 相同）。JSON 以**兩位小數的字串**回傳（如 `"1234.50"`），避免轉成 float 失去精度；前端以 `Number()` 顯示，畫面固定兩位小數 `NT$ 1,234.50`，購物車預估總額以「分」加總。新訂單總額超過 99,999,999.99 回 400。

庫存在重跑 schema.sql 時重設為 100；前台顧客選單取前 10 位。網站成立的訂單 status 為 `pending`、`order_date` 為當天（`YYYY-MM-DD` 字串，直接顯示）；seed 訂單為 completed／shipped／cancelled。request_id 為唯一 UUID，相同內容重送回同一訂單，訂單回應附 `request_id`（seed 訂單為 null）。新訂單編號從 1,000,001 起，可能有缺號。後台「已售」只算 `pending` 訂單。

### 前台 HTTP API

| 方法／路徑 | 輸入 | 輸出／行為 |
|---|---|---|
| GET `/api/store/bootstrap` | 無 | categories、前 10 位 customers（id／name）；不含 counter |
| GET `/api/store/products` | q、category、page（1 起，每頁 12 件） | items、total、page；列表不計數 |
| GET `/api/store/products/lookup` | ids（逗號分隔，最多 100 個；重複自動合併） | items：這些商品的現價與庫存（前台欄位）；唯讀、不計數；不存在的 id 略過（D38 起購物車改用 `/cart`，此端點保留） |
| GET `/api/store/cart` | **必填 customer_id** | customer_id、items（前台商品欄位＋quantity、added_price）、total（現價 × 數量，兩位小數字串）；唯讀、不計數 |
| POST `/api/store/cart` | customer_id、product_id、quantity（0–10,000 的**絕對數量**，0＝移除） | 整台購物車（同 GET）。同一顧客以 advisory lock 依序處理；重送結果相同。顧客不存在 400、商品不存在 404、數量超過目前庫存 409「{name} 庫存不足（目前剩 N 件），無法放入 M 件。」（庫存只是上限提示，結帳時仍鎖列重查） |
| POST `/api/store/products/<id>/view` | `{}` | 商品並計數 +1，只回傳前台欄位 |
| POST `/api/store/orders` | request_id（UUID）、customer_id、items: [{product_id,quantity}]、**expected_total**（字串，最多兩位小數，如 `"26.90"`；新訂單必填） | 訂單及成交明細；忽略前端單價，於同一交易 `FOR UPDATE` 鎖商品後以現價計算成交金額，與 expected_total 不符回 409「商品價格已變動…本次未建立訂單」，相符才建立訂單、扣庫存，並在同一交易刪除購物車中這些商品（失敗時購物車不變）。重送已成立的 request_id 可省略 expected_total；若帶了且與原訂單金額不同回 409 |
| GET `/api/store/orders` | **必填 customer_id** | 該顧客最近 100 筆訂單 |
| GET `/api/store/orders/<id>` | **必填 customer_id** | 該顧客的訂單及明細，不屬於該顧客回 404 |

商品欄位白名單為 product_id、name、category、price、availability、stock（整數，D30）。availability：stock >10 為「有貨」，1–10 為「剩少量」，0 為「已售完」。商品卡與詳情顯示「有貨／剩少量 · 剩 N 件」（少量用醒目色）；售完顯示「已售完」且停用加入按鈕，並註明「庫存以結帳時為準」。購物車每次載入都帶回目前的 stock，以該值限制數量（仍保留每項 10,000 件的上限）；數量超過目前庫存或已售完時顯示提示並停用下單，價格與加入時不同時顯示「加入時 NT$ X → 目前 NT$ Y」。前台回應不含 view_count、live_count、revenue、sold、counter 或回寫／實驗資料。庫存不足回 409：`{name} 庫存不足（目前剩 {stock} 件），本次未建立訂單。`，剩餘數為交易鎖列檢查時的值，整筆回滾且不部分扣庫存（D30）。缺少／無效 customer_id 回 400。展示身份可由前台選單切換，並非正式登入或身份驗證。

### 後台權杖與 HTTP API

啟動時讀 Q01_ADMIN_TOKEN；未設定則隨機產生並印出 `http://127.0.0.1:8000/admin/?token=...`。首次帶有效 token 進入後設 HttpOnly、SameSite=Strict、Path=/ cookie，303 轉址至 `/admin/` 移除 query。無有效 cookie 時 `/admin/` 顯示「需要後台權杖」且不載入資料／腳本；`/api/admin/*` 一律 401，query token 本身不能直接授權 API。存取紀錄省略 query；回應設 no-store 與 no-referrer。此為本機展示區隔，不是正式帳號系統。

| 方法／路徑 | 輸入 | 輸出／行為 |
|---|---|---|
| GET `/api/admin/bootstrap` | 有效 cookie | categories、customers、counter |
| GET `/api/admin/products` | q、category、page、availability、sort | items（包含確切 stock、view_count、sold）、total、page |
| GET `/api/admin/orders` | 無 | 全部顧客最近 100 筆訂單 |
| GET `/api/admin/orders/<id>` | 無 | 訂單與成交明細 |
| GET `/api/admin/dashboard` | 無 | products、stock、pg_views、orders、revenue、top、counter、live_views、interval、last_flush、run_id、error |
| GET `/api/admin/experiments` | 無 | runs、failures；每列加 source=formal 或 smoke，原欄位不變 |

後台商品 availability 篩選為空（全部）、in_stock（>10）、low（1–10）、out（0）；sort 為 id（預設）、stock_asc、stock_desc，非法值回 400。sold 為訂單明細 quantity 累計，庫存頁只讀，不提供調整庫存。計數頁顯示 PG 與 Redis 差額，PG 模式或 Redis 無法取得時不捏造數字。

舊 `/api/bootstrap`、`/api/products`、`/api/products/<id>/view`、`/api/orders`、`/api/orders/<id>`、`/api/dashboard`、`/api/experiments` 均移除（404）。前台使用 `/store/store.js`，後台使用 `/admin/admin.js`；舊 /app.js、/style.css、/index.html 不再提供。

錯誤 JSON 為 `{error: 訊息}`。400 輸入錯誤、401 缺少有效後台權杖、403 跨來源寫入、404 不存在／非該顧客訂單、409 庫存不足／相同 request_id 內容不同、415 非 JSON、503 暫時失敗或計數作廢。POST 需要 application/json，body 最大 32 KiB。409 不會部分扣庫存，購物車也不變；503／斷線可能已提交，前端保存同一請求重試，並鎖定購物車畫面（顯示送出當下的內容）與目前顧客，不能逕用新 token 重送。

### Redis key 與實驗來源

展示 run_id=`web_<uuid>`；key=`q01:web_<uuid>:views:<product_id>`，與正式 run 分離。由 public.products 的 view_count 初始化並回寫到同一欄，不設 TTL，有效 run 不清零／刪 key；原子檢查存在再 INCR，以 GREATEST 回寫展示表，正常停止做最後回寫。同一 schema 只容許一個網站；切換模式先正常停止。展示 API 延遲不當正式微基準。Redis 異常停止本輪計數，不自動降級。

僅後台讀各批次 `results/<YYYYMMDD>/` 與 `_smoke/` 的 runs.csv、failures.csv，不更改格式；每列加 source（formal／smoke）與 batch（批次資料夾名），回應另附 batches（有資料的正式批次，新的在前）。畫面預設顯示最新一批，可切換，不同批次不混在同一張表。無正式檔回空陣列，不產生模擬值。保留無效／對帳異常標記與原 notes，不自動計入平均或排名。錯誤率／未知率分母為正式期 successful_ops + error_ops + unknown_ops；缺欄或分母 0 顯示尚無資料。Lock 比例讀 notes.lock_share，仍依 D8 定義，不當累計等待時間。

## 8. 唯讀稽核 SQL（D19）

從 `/workspace` 執行 `psql -X -v ON_ERROR_STOP=1 -d q01 -f project/web/audit.sql`。在 REPEATABLE READ、READ ONLY 交易輸出展示概況、七個 check_name／problem_count／result 及最近五單的金額加總，最後 ROLLBACK。PASS 代表異常列數 0，psql 結束碼只表示查詢成功。固定初始庫存 100 的檢查僅適用無補貨／取消／手動改庫存的展示規則。

不可把 SQL exit 0 當全數驗收（PASS 要看 result 欄）。人工購物流程在前台執行；庫存、瀏覽數、營收與 Redis 回寫只能在已驗證後台或 SQL 查閱。操作與證據格式見 [audit.md](audit.md)。

## 9. 資料庫帳號（D18）

| 帳號 | 用途 | 連線方式 |
|---|---|---|
| `student` | 管理、初始化、核心實驗 | unix socket（peer） |
| `q01_web` | 網站執行期 | `host=127.0.0.1 port=5432 dbname=q01 user=q01_web`，scram 密碼存在 `~/.pgpass` |

```
bash security/setup_web_role.sh    # 建立或更新帳號與授權（可重跑；需要 public.order_requests 已存在）
bash security/verify_web_role.sh   # 驗證權限；全部符合預期時結束碼 0
```

權限表見 [design/least_privilege.md](design/least_privilege.md#權限表)。
