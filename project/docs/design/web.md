# 本機網站與 API 設計

## 架構與資料

前端為無建置依賴的 HTML／CSS／JavaScript；Python `ThreadingHTTPServer` 提供同源靜態檔與 API。HTTP 執行緒透過 `run_coroutine_threadsafe` 將資料庫操作交給同一 asyncio loop，使用 asyncpg pool。沿用既有 requirements，不加入 Node／外部字型／圖庫依賴。

D37（2026-11-05）起網站直接使用 q01 的 public 表，和正式壓測是同一份 customers／products／orders／order_items；原本的 `q01_web_demo` 展示副本、`web/schema.sql` 與 `--init-demo` 已移除。資料不再分開，是因為 `run_matrix.sh` 開跑前 `tools/preflight.py` 會要求網站停止、PG／Redis 沒有其他連線，`run_cell.py` 也只看每輪 `view_count` 的增量，共用不影響正式數據。

相較提案，只多一張冪等紀錄表 `order_requests(request_id PK, order_id UNIQUE FK)`，定義在 project/schema.sql；orders 本身不加欄位，seed 與 `place_order()` 都不必改。網站帳號只能讀 customers 的 id／name。期末報告的 schema 變更說明要列入這張表。

## 下單與重送

前端購物車存 localStorage。伺服器不接受前端的成交價格／總額；在 READ COMMITTED 交易中依 product_id 排序 FOR UPDATE 鎖住全部要求商品，確認顧客、商品、庫存與 expected_total，再呼叫壓測同一個 `place_order()` 建立 orders（pending）／order_items、扣庫存（它在同一交易內再鎖一次已持有的列），最後寫 order_requests。任何一項失敗整筆回滾，避免超賣與半張訂單。

UUID request_id 唯一約束＋同 token 的 transaction advisory lock，確保重複／並行重送只產生一張訂單。重送時核對顧客與商品數量，不同內容回 409。網路或 503 結果不明時，前端保存原請求並鎖住購物車編輯；重試查回同筆訂單。此鎖只處理相同 token 的重送，不代表提供會員身分驗證。

網站以 session advisory lock 排除同 schema 的第二個服務。正常停止會等待在途 HTTP 請求，再停止背景 worker 並做最後回寫。HTTP 連線閒置或請求讀取停頓超過 5 秒即逾時，避免瀏覽器預連線使關閉程序一直等待；已收到請求後的資料庫交易仍依原本流程完成。

## 計數與儀表板

啟動參數選 pg 或 redis，切換須先停止舊服務。PG 在明確開啟商品詳情時 +1，列表和加入購物車不計數。Redis 每輪新建 q01:web_<uuid>:views:<product_id>，從 public.products 的 view_count 初始化，定期絕對快照＋GREATEST 回寫展示 products 與 view_flush_log；key 不設 TTL、不清零。Redis 身分改變、key 遺失、倒退或連線異常會停止本輪計數，保留狀態後重啟新 run，不自動切 PG。

展示的 Redis 用 Lua 原子檢查 key 後 INCR，以免遺失後默默從零建立。這與正式負載器不同，只用於互動展示，不把展示 API 延遲當正式微基準。

營運頁讀 public 的資料（訂單數與營收含 seed 歷史訂單，「已售」只算 pending 訂單）；熱門排行按 PG 已保存值排序，Redis 即時計數另列。頁面使用手動重新整理，不假裝每個欄位皆即時。實驗頁僅讀既有正式／煙霧測試 CSV，逐輪列條件及原始判定；不平均不同條件，不將無效 run 混入結論，也不從網頁啟動壓測／故障注入。

## 驗證

測試命令與啟動方式見 web/README.md。以獨立隨機 schema 驗證資料庫原子性、重送、並行競爭、回滾與 Redis 行為；驗證結束移除測試 schema 與該次測試的 Redis keys，不修改正式表。這些正確性檢查不是課程的完整超賣對照實驗。瀏覽器驗收仍需於有瀏覽器環境實際執行。
