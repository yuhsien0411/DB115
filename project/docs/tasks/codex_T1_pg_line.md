# 任務 T1（Codex）：PostgreSQL 量測線

先讀 `project/README.md`，裡面是已定案的規格與負責範圍。你只能修改 `project/pg/`；其他路徑若需要更動，請寫在回報裡由 PM 處理。

環境：資料庫 `q01`（`psql -d q01`，帳號 student，走 unix socket）。不要碰 `shop`、`graph`、`norm`，也不要改 PG 的設定。

## 要交付

1. `pg/run_cell.sh <scenario> <concurrency> <round> [warmup_s] [measured_s]`
   - scenario 為 `hot80`、`uniform1000` 或 `hot5`，對應同名的 pgbench 腳本。
   - 流程：暖機（不開 log）→ 記錄期初 `SUM(view_count)` → 正式期開 `-l` 並同時啟動鎖等待取樣 → 記錄期末總數與每商品增量。
   - 輸出目錄 `project/results/<run_id>/`，`run_id` 格式為 `pg_<scenario>_c<conc>_r<round>_<yyyymmddHHMMSS>`。
   - 結束時把一列 append 到 `project/results/runs.csv`，欄位嚴格照 `results/runs_template.csv`（檔案不存在時先寫表頭）。不適用的欄位留空。
   - 自動驗證：pgbench 成功交易數 = 期末 − 期初總數。不一致時印出警告，並寫進 notes。
2. `pg/sample_waits.py`（或 .sh）：每 1 秒取樣一次 `pg_stat_activity`，範圍限 `datname='q01'`、`state='active'`，並排除自己。輸出 CSV：`ts, wait_event_type, wait_event, count`。另提供摘要：Lock 或 transactionid 出現比例 = 有此類等待的樣本秒數 ÷ 總樣本秒數，並清楚寫出這個定義。只能用 python3 標準庫，或呼叫 psql 子程序；已安裝 asyncpg 0.30 可用。
3. `pg/order_tx.sql`：pgbench 下單交易腳本。在同一個交易內新增 orders 一筆、order_items 1–3 筆，並扣 products.stock；庫存不足時要正確處理，不可變成負數。這是期末「計數與扣庫存搶同一把行鎖」的補充實驗，只需要寫好並煙霧測試。注意 orders.order_id 是 int、沒有預設值，要自己想辦法產生不衝突的 ID，並在回報說明做法。
4. 更新 `pg/p95_pgbench.py`，讓它能被 run_cell.sh 呼叫，並輸出機器可讀的結果。
5. `pg/README.md`：用法，以及 500 併發前要檢查的連線名額。

## 驗收（只做煙霧測試）

- 併發 ≤ 20、正式期 ≤ 10 秒、暖機 ≤ 3 秒。**不要跑 200 或 500 併發**，正式數據由組員自己跑。
- 三種 scenario 各跑一次，確認 runs.csv 每列欄位齊全、計數驗證通過。
- 煙霧測試的結果目錄跑完後移到 `project/results/_smoke/`，避免混進正式數據。
- 跑完把 `q01` 的計數歸零：`UPDATE products SET view_count = 0`。

## 回報（繁體中文，300 字內）

列出：交付的檔案、煙霧測試結果摘要、order_id 的做法、發現的風險，以及需要 PM 決定的事。
