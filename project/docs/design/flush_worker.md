# 快照回寫 worker `redis/flush_worker.py`

決策依據：[decisions.md](../decisions.md) D2。不變式見 [README](../../README.md#快照回寫的不變式codex-提出)。

## 為什麼不用 delta 回寫
提案原本的做法是「讀取 → PG 加上 delta → 清零」。這做法有兩個問題：
- 清零時可能把剛 `INCR` 進來的新計數一起刪掉，造成少算。
- PG 寫入成功後、清零前若當掉，重送時會重複加總。

Redis 和 PG 之間沒有跨庫交易，所以這兩個問題無法用交易解決。

## 快照做法
1. `init`：先對 `q01:<run_id>:meta` 做 `HSETNX status`。這是原子操作，同一個 run_id 只有第一個 init 會成功，其餘結束碼 2。接著讀 PG 每件商品的 `view_count` 寫成 key 的初始值，並在 meta 記下 `baseline_sum` 和 Redis 的 `redis_run_id`（`INFO server` 的 run_id，Redis 每次啟動都會換一個）。
2. `run`：以固定節拍每 T 秒執行一次：
   - `MGET` 全部 1,000 個 key。`MGET` 是單一指令，所以這次讀到的是同一個時間點的快照。
   - 檢查不變式，下列任一情況就記錄 `abort`，以結束碼 3 結束，該 run 作廢：
     - 任何 key 不見（`key_missing`）。
     - 任何值比上次小（`counter_went_back`）。比較基準在 worker 啟動時從 PG 現值初始化，不從 0 開始。
     - Redis 的 run_id 和 init 時不同（`redis_restarted`）。`INCR` 會從 0 重建遺失的 key，光看 key 存不存在會漏判，所以要另外比對 run_id。
   - 在單一 PG 交易內，只更新快照值大於現值的商品：`view_count = GREATEST(view_count, snapshot)`。更新到的列同時寫進 `view_flush_log`。
3. 收到 SIGTERM／SIGINT：做最後一次回寫再結束。

## 正確性
- **重送安全**：同一份快照寫兩次，第二次不會改任何列。
- **不倒退**：舊快照晚到時，`GREATEST` 會保留較大的現值。
- **鎖範圍小**：只鎖有變動的列。熱點情境下，回寫實際上只會碰到一小部分商品。
- **Redis 連不上**：記錄 `redis_unreachable` 後繼續下一輪，不寫 PG。故障實驗正是靠這點，讓 PG 停在最後一次成功回寫的值。

## 不保證的事
- Redis 當掉時，還沒回寫的計數會遺失。這正是遺失視窗實驗要量的。
- 不處理請求本身的重送去重（沒有 request_id），所以不具備 exactly-once。
- **殘餘漏判**（T3 #3）：Redis 沒重啟、但某個 key 被手動 `DEL` 或被逐出時，`INCR` 會從 0 重建它。如果在下一次快照前它又追過舊值，就偵測不到。這需要 Redis 設定 `maxmemory-policy noeviction`（課程環境的預設），且實驗期間不能手動刪 key。要完全避免，得把負載端改成用 Lua「key 存在才 INCR」，但這會改變被測的操作本身，所以不採用。

## 事件記錄（JSONL）
每列一個事件，都帶有 `ts`（epoch 秒）：

| event | 欄位 |
|---|---|
| `worker_start` | `run_id`, `interval_s` |
| `flush` | `final`, `changed`（更新的列數）, `redis_sum`, `snap_ts`（送出 MGET 的時間，略早於快照實際時點，用它算曝光時間會偏保守）, `ms`；事件的 `ts` 是 PG commit 之後的時間 |
| `redis_unreachable` | `error`, `final` |
| `abort` | `reason`（`key_missing`、`counter_went_back` 或 `redis_restarted`）, 細節 |
| `worker_stop` | `code` |
