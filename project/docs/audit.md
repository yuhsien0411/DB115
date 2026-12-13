# 功能與資料庫稽核操作單

適用：`web/` 本機網站（D37 起直接用 q01 的 public 表）；不是正式效能結論。稽核期間不要跑正式壓測。稽核時只由一人、單一瀏覽器分頁操作，暫停其他展示流量，避免把其他人的操作當成錯誤。請在 VS Code 分別開「網站」與「SQL」兩個終端機。

## 1. 準備與稽核紀錄

從 `/workspace` 啟動 PG 模式（如已有網站執行，先正常停止舊服務）：

```bash
# 首次或重跑 project/schema.sql 後，由管理者執行既有授權腳本
bash project/security/setup_web_role.sh
python3 project/web/server.py --counter pg
```

瀏覽前台 `http://127.0.0.1:8000/`，在頁首右側選擇目前顧客。另開啟終端機印出的 `/admin/?token=...`，換得 cookie 並轉址至 `/admin/` 後，才可查後台庫存／計數／實驗資料；前台商品卡與詳情可直接查看剩餘庫存（D30）。Dev Container 需轉送 8000。前後台共用一個網站程序，完成稽核以 Ctrl+C 停止。另一個終端機：

```bash
psql -X -d q01
```

D37 起所有對帳都查 public（和壓測同一份表）。不要為了稽核重跑主專案 `project/schema.sql`，它會把瀏覽數歸零、庫存重設、清掉 pending 訂單。

記錄每個案例的：時間、計數模式、商品 ID、顧客 ID、操作／請求、預期、畫面／API 結果、SQL 結果、是否通過。至少保留成功與庫存不足案例的畫面，以及 Network 的回應。

## 2. 成功流程：先記錄、操作，再對帳

先在畫面清空購物車，確認只有本次測試會送出訂單（購物車存在資料庫，可用 `SELECT * FROM public.cart_items WHERE customer_id = <頁首顧客編號>;` 確認是空的）。查商品 1 的基準（如果庫存不足 2，改用另一個庫存足夠商品）：

```sql
SELECT product_id, name, stock, price, view_count,
       (SELECT count(*) FROM public.orders) AS order_count
FROM public.products
WHERE product_id = 1;
```

把輸出複製或截圖，記下操作前的 stock、view_count、order_count。這段只使用 SQL，不使用 `\set`／`\gset`，避免多行貼上時 psql 把後續內容當成反斜線指令的參數。每次查詢都以分號結束；測試過程不要開 BEGIN 維持舊快照。

如果先前已把 `pid` 設成錯誤內容，本段不會引用該變數，因此可直接繼續。若要清理舊變數，單獨輸入 `\unset pid` 再按 Enter，不要與 SQL 一起貼上。

在畫面操作並逐項檢查：

| 操作 | 預期 |
|---|---|
| 列表搜尋、分類、翻頁 | 顯示符合條件的商品；不增加瀏覽、不減庫存 |
| 點一次指定商品的「瀏覽商品」 | PG 模式 view_count 恰好 +1 |
| 核對前台商品卡與詳情的剩餘數（D30） | 前台剩餘數 = SQL 查到的 stock；少量醒目、售完不可加入，標示庫存以結帳時為準 |
| 將這件商品加入購物車，數量調成 2 | 金額更新；庫存仍等於操作前記錄值；`SELECT * FROM public.cart_items WHERE customer_id = <顧客>;` 有一列、quantity = 2、added_price = 目前價格 |
| 重新整理瀏覽器，或換一個瀏覽器／無痕視窗選同一位顧客 | 購物車商品與數量都在（D38：存在資料庫，不在瀏覽器） |
| 切換到另一位顧客再切回來 | 另一位顧客的購物車是空的；切回後原購物車仍在 |
| 確認下單一次 | 成功畫面顯示訂單 ID；購物車清空，SQL 查 cart_items 該顧客已無這件商品；訂單頁有同一筆明細 |

接著回到 psql，再執行相同查詢，保存操作後值：

```sql
SELECT product_id, name, stock, price, view_count,
       (SELECT count(*) FROM public.orders) AS order_count
FROM public.products
WHERE product_id = 1;
```

比較兩次輸出：stock 應減少 2、view_count 應增加 1、order_count 應增加 1。再核對最新訂單與明細：

```sql
SELECT o.order_id, o.customer_id, o.amount,
       i.product_id, i.quantity, i.unit_price,
       i.quantity * i.unit_price AS line_amount
FROM public.orders o
JOIN public.order_items i USING (order_id)
WHERE o.order_id = (SELECT max(order_id) FROM public.orders)
ORDER BY i.line_no;
```

判定：三個前後差額都符合預期；訂單 ID 與畫面一致，商品為所選 ID、quantity 為 2，amount 與成交單價加總一致。若多點了一次詳情或多下了一單，須照實記錄並重新建立基準，不能硬套預期。

## 3. 失敗流程與整筆回滾

先清空購物車，選兩件商品。記錄這兩件的庫存及訂單數：

```sql
SELECT product_id, stock FROM public.products WHERE product_id IN (1, 2);
SELECT count(*) FROM public.orders;
```

購物車已依最近取得的 stock 限制輸入，先核對手動輸入超過上限會夾回上限，+ 按鈕在上限停用。要驗證庫存不足，使用下方隔離整合測試的 `test_insufficient_stock_rolls_back_entire_cart`；若人工驗證，使用同一分頁的瀏覽器開發工具，直接送出 POST `/api/store/orders` 的 JSON：使用新的 UUID request_id、頁首目前 customer_id 與兩件商品的 items，其中一件 quantity 為正常數量，另一件為 SQL 查到的 stock +1（須 ≤10,000）。不要沿用成功訂單的 request_id，否則會測到識別碼內容衝突。這是 API 拒絕驗證，不是繞過前台上限的正常購物操作。下單前重新記錄 SQL 基準，再核對：

- 顯示「商品名稱 庫存不足（目前剩 N 件），本次未建立訂單。」；瀏覽器 Network 的 POST `/api/store/orders` 回 409，N 與下單檢查時 SQL 庫存一致。
- 訂單數沒有增加，兩件商品庫存都沒變。
- 購物車保留（cart_items 不變），讓使用者可修改數量；不存在只扣第一件的半成品。

再次執行上述 SQL，將前後輸出一起保留。若測其他商品，請同步修改 IN 的 ID。

## 4. 批次資料對帳（唯讀）

在終端機執行，無需進入 psql：

```bash
psql -X -v ON_ERROR_STOP=1 -d q01 -f project/web/audit.sql
```

七個檢查只看 `pending` 訂單（網站與下單實驗經 `place_order()` 成立的），預期都是 PASS，會同時列最近五張訂單與明細加總（`from_web` 表示有 `order_requests` 紀錄）。舊 demo 的歷史訂單 #1、#5 差額問題已隨 `q01_web_demo` 移除（D37）。SQL 的 exit code 0 僅表示查詢成功，仍須看每一列 PASS／FAIL。空訂單庫也可能 PASS，所以必須先走完成功與失敗流程。

庫存檢查以「schema.sql 重設時每件 100、之後無補貨／取消／人工修改」為前提；`tools/web_rush.py --restore` 會刪搶購訂單並加回庫存，對帳仍成立。未來加入庫存異動功能時，要改用異動帳本對帳，不能沿用固定 100。

若失敗，可用下面查詢查看錯誤訂單：

```sql
SELECT o.order_id, o.amount, count(i.line_no) AS lines,
       sum(i.quantity * i.unit_price) AS calculated_amount
FROM public.orders o
LEFT JOIN public.order_items i USING (order_id)
WHERE o.status = 'pending'  -- 只看網站與下單實驗成立的訂單；seed 100 萬筆不在範圍
GROUP BY o.order_id
HAVING count(i.line_no) = 0
    OR o.amount <> coalesce(sum(i.quantity * i.unit_price), 0);
```

## 5. 重送與並行稽核

從 `/workspace` 重跑隔離測試：

```bash
python3 -m unittest discover -s project/web/tests -v
```

預期 19 項 Python 測試全部 OK，網站功能、連線池與 advisory lock 均使用 q01_web；student 只在 public 準備及清理獨立 fixture（商品與顧客編號 700000 以上）。特別查看：

- `test_concurrent_duplicate_request_creates_one_order`：相同 request_id 並行送五次，只建立一單、扣一次庫存；不同內容使用同 token 被拒絕。
- `test_competing_checkouts_do_not_oversell`：庫存 1、十個不同訂單競爭，成功 1、拒絕 9，最後庫存 0。
- `test_insufficient_stock_rolls_back_entire_cart`：其中一件不足，整車不建立訂單、不扣任何商品。
- `test_redis_flush_and_missing_key_stop`：Redis 計數回寫及 key 遺失停止。
- `test_cart_persists_in_postgres_with_absolute_quantity`、`test_checkout_clears_only_ordered_items_in_same_transaction`、`test_failed_checkout_keeps_cart`：購物車存在 cart_items、依顧客區分；下單成功只清掉已下單商品，失敗時購物車不變（D38）。

此測試只在 public 新增／清理獨立商品、顧客、訂單、order_requests、cart_items 及其已結束 run 的 q01:web_* keys，不建立 schema、不改授權。網站與壓測需先停止；測試會消耗 `q01_order_id_seq`，不重設序列（訂單編號有缺號是正常的）。每項結束時核對原有 1,000 件商品整列指紋、seed 與 pending 訂單數都沒變。測試結果不取代課程要求的「先重現超賣、再比較兩種修法」。

若人工稽核重送，必須重送相同 request_id 與相同內容。重新點一筆新的結帳會產生新識別碼，那是新訂單，不能拿來當重送測試。

## 6. Redis 回寫稽核

先正常停止 PG 網站，再啟動 Redis 模式：

```bash
python3 project/web/server.py --counter redis --interval 5
```

記錄商品的 PG 基準瀏覽數，瀏覽商品一次，再停止操作。前台顯示供貨狀態與剩餘庫存（D30），不顯示計數。請在已驗證後台的「計數與回寫」查看 Redis／PG 計數及差額，再以 SQL 查單品；PG 可能已回寫，也可能暫時落後。等待下一個成功回寫週期後，重新整理後台並查：

```sql
SELECT product_id, view_count FROM public.products WHERE product_id = 1;
SELECT run_id, flushed_at, product_id, snapshot
FROM public.view_flush_log
WHERE product_id = 1 ORDER BY flush_id DESC LIMIT 5;
```

預期 PG 最終等於基準 +1，log 有對應快照；頁面無錯誤，最近回寫時間前進。5 秒是排程間隔，還有回寫與服務延遲；如果未同步，要查錯誤與回寫紀錄，不應只憑短暫落差判定資料遺失。

不要用「關掉瀏覽器」當 Redis 故障，也不要直接停掉課程共用 Redis。正式故障驗證使用既有私有實例實驗腳本，由組員另行執行。

## 7. 資料完整與儀表板

D37 起網站會改動 public 的庫存與瀏覽數，所以這個指紋只用在「沒有任何網站操作」的期間，例如確認 `python3 -m unittest` 的網站測試結束後商品回到原狀。`web_rush.py` 會增加瀏覽數且 `--restore` 不還原，跑過之後指紋一定不同：

```sql
SELECT md5(string_agg(row_to_json(p)::text, '' ORDER BY product_id)) AS public_products_fingerprint
FROM public.products p;
```

此指紋只證明 public.products 前後內容一致，不代表已檢查整個資料庫。

後台實驗頁逐筆對照 `project/results/_smoke/runs.csv`（煙霧）或 `project/results/<批次日期>/runs.csv`（正式，先在頁面選批次），核對同一 run_id 的 backend、scenario、concurrency、暖機／正式秒數、吞吐與 p95。沒有正式檔案時，正式頁顯示尚無資料才是正確；無效 run 不能計入結論。故障頁要保留少算上下界與在途請求，不只看 N−P。

## 稽核記錄模板

| 案例 | 模式／商品／時間 | 預期 | 畫面／HTTP | SQL／測試證據 | 結果 |
|---|---|---|---|---|---|
| 瀏覽一次 | 待填 | 計數 +1 | 待填 | 前後值 | 待填 |
| 前台剩餘庫存（D30） | 待填 | 商品卡／詳情剩餘數 = SQL stock；數量不超過上限 | 待填 | stock 與購物車上限 | 待填 |
| 加購物車 | 待填 | 不扣庫存 | 待填 | stock 前後值 | 待填 |
| 成功下單2件 | 待填 | 一單、扣2、金額一致 | 待填 | 訂單ID、庫存、明細 | 待填 |
| 整車庫存不足 | 待填 | 409、整車回滾 | 待填 | 訂單數與兩件庫存 | 待填 |
| 相同識別碼重送 | 待填 | 同一單、只扣一次 | 待填 | 並行重送測試 | 待填 |
| Redis 最終同步 | 待填 | 成功回寫後 PG +1 | 待填 | 計數與 flush log | 待填 |
| 儀表板來源 | 待填 | 與同run原始CSV一致 | 待填 | CSV 對應列 | 待填 |

以上通過可確認目前基本功能與資料一致性；瀏覽器排版、實際點擊與正式效能／超賣報告仍須依各自標準驗收。
