# PostgreSQL 量測線

## pgbench 腳本（`pg/pg_*.sql`）
每筆交易只做一次 `UPDATE products SET view_count = view_count + 1 WHERE product_id = :pid`。商品分布依 [interfaces.md §4](../interfaces.md#4-流量分布)，三支腳本對應 `hot80`、`uniform1000`、`hot5`。

## p95（`pg/p95_pgbench.py`）
讀取 PG16 預設的逐交易 `-l` log（不能用 `--aggregate-interval`），以 nearest-rank 計算成功交易的 p95，單位 ms。一次呼叫只能合併**同一輪**的多個 log 檔。

## 鎖等待取樣（`pg/sample_waits.py`）
每 100 ms 查一次 `pg_stat_activity`（提案判準 2 的規定；D41 前是每秒一次），範圍是 `datname = q01`、`state = active`、client backend，並排除取樣器自己。

| 指標 | 定義 |
|---|---|
| `share_active_backends_on_lock` | 所有取樣中，等 `Lock` 類事件的連線數總和 ÷ active 連線數總和。**提案判準 2 的「Lock 等待比例」採用這項**（D8） |
| `share_samples_with_lock` | 至少有一個連線在等 Lock 的取樣次數 ÷ 總取樣次數。熱點下幾乎恆為 1，參考用 |
| `max_client_connections_seen` | 取樣期間看到的最大 client 連線數，填入 `pg_connections_actual` |

這是取樣比例，不是累計等待時間。各事件「出現在幾次取樣中」的頻率（例如 `Lock:transactionid`）由 [summarize.md](summarize.md) 從 `waits.csv` 計算（D23）。

取樣的 SQL 就是題目指定的 `SELECT wait_event_type, wait_event, count(*) FROM pg_stat_activity WHERE state='active' GROUP BY 1,2`，另外加了三個條件：只看 `q01`、只看 client backend、排除取樣器自己。這樣背景行程和其他資料庫的連線不會混進來。

### 手動查看鎖等待
影片示範或想親眼看鎖時，壓測進行中另開一個 psql（200 併發以下才有名額，見下方「500 併發前的檢查」）：

```sql
SELECT wait_event_type, wait_event, count(*) FROM pg_stat_activity
WHERE state = 'active' GROUP BY 1, 2 ORDER BY 3 DESC \watch 1
```

hot80 時會一直看到 `Lock | transactionid`（等持有該列的交易 commit）和 `Lock | tuple`（排隊搶同一列）；uniform1000 時幾乎看不到。這仍是「當下」的快照，不是累計時間。

## 下單交易（`schema.sql` 的 `place_order` ＋ `pg/order_tx.sql`）
補充實驗，用來觀察計數 UPDATE 與扣庫存搶同一列的行鎖（提案 §3 提到的已知取捨）。

- **訂單編號**：`q01_order_id_seq` 序列，從 seed 的最大值（1,000,000）之後開始，併發也不會衝突。
- **金額**：`numeric(10,2)`，與 seed 相同（D36）。numeric 是精確十進位，amount = Σ 單價 × 數量只有加與乘，沒有捨入問題。
- **交易內容**：檢查參數 → 合併重複商品 → 依 `product_id` 排序、**無條件** `FOR UPDATE` 鎖住所有要求的商品（避免死結）→ 檢查商品都存在、庫存足夠 → 寫 `orders`（amount = Σ 單價 × 數量）、`order_items` → 扣庫存。
- **為什麼先無條件鎖**（Codex 審查 T2 #1）：如果把庫存條件和 `FOR UPDATE` 寫在同一個查詢裡，條件可能先過濾掉庫存足夠的列，讓它們沒被鎖住。兩筆訂單就可能同時通過檢查，造成負庫存。
- **參數錯誤**（陣列不等長、空陣列、數量 ≤ 0）：丟錯。這是呼叫端的程式錯誤，不是業務情況。
- **商品不存在或庫存不足**：回傳 NULL，整筆不成立，也不丟錯（丟錯的話 pgbench 會中斷該 client）。
- **新訂單標記**：`status = 'pending'`，seed 裡沒有這個狀態。重跑 `schema.sql` 會刪掉這些訂單，並把庫存還原為 100。
- **用法**：`pgbench -n -c <C> -j <J> -T <S> -f pg/pg_hot80.sql@8 -f pg/order_tx.sql@2 q01`。跑之前先 `UPDATE products SET stock = 1000000`，否則熱門商品很快就會賣光。

煙霧測試已驗證以下各點：
- 每件庫存 5、50 併發搶熱門商品時，庫存最低到 0，不會變負。
- 賣出數量等於明細數量總和，訂單金額等於明細加總。
- 不存在的商品會讓整筆被拒，參數錯誤會丟錯。

## 500 併發前的檢查
`max_connections = 500`，其中 3 條保留給 superuser。取樣器和回寫 worker 也各占 1 條連線，所以一般帳號實際上開不滿 500 個負載 client。跑之前先查：

```sql
SHOW max_connections; SHOW superuser_reserved_connections;
SELECT count(*) FROM pg_stat_activity WHERE backend_type = 'client backend';
```

開不滿時，依說明書 p.9 降到可行的併發數，並在報告中寫明。不要用 pooler 冒充 500 條真連線。
