# T5 回報：前台與後台分離

2026-10-24；接續 T4，再完成 T6 的執行期角色切換。

## 修改檔案

- `web/server.py`：移除舊 API，新增 store／admin 路由、商品白名單投影、顧客訂單篩選、權杖與 cookie 驗證、靜態檔白名單、庫存查詢／篩選／排序／已售數量；庫存不足訊息不顯示確切件數。
- `web/static/common.css`、`common.js`：共用既有樣式、整數金額、escape、API、訂單顯示工具。
- `web/static/store/index.html`、`store/store.js`：商品、購物車、頁首目前顧客、我的訂單；原請求重試時鎖定顧客及購物車，切換顧客後忽略舊明細的延遲回應。
- `web/static/admin/index.html`、`admin/admin.js`：營運總覽、唯讀庫存、全部訂單、計數與回寫、原 CSV 對照實驗與交付檢查。
- 刪除 `web/static/index.html`、`app.js`、`style.css`，HTTP 舊靜態入口也已移除。
- `web/tests/test_store.py`、`frontend.js`、`check_cli.py`；證據為同目錄 `integration.log`、`frontend-v8.log`、`cli.log`。
- `web/README.md`、`docs/interfaces.md` §7／§8、`docs/audit.md` 與本回報。

## 新 API 清單

| 前台（公開） | 行為 |
|---|---|
| GET `/api/store/bootstrap` | 分類、展示顧客，不含 counter |
| GET `/api/store/products` | q／category／page，每頁 12 件，商品只含 product_id、name、category、price、availability |
| POST `/api/store/products/<id>/view` | 計數 +1，回應仍限前台商品欄位 |
| POST `/api/store/orders` | request_id、customer_id、items；整數成交價、交易扣庫存與冪等 |
| GET `/api/store/orders?customer_id=...` | 僅該顧客最近 100 筆；customer_id 必填 |
| GET `/api/store/orders/<id>?customer_id=...` | 僅該顧客訂單，非本人 404 |

| 後台（有效 cookie 必填） | 行為 |
|---|---|
| GET `/api/admin/bootstrap` | 分類、顧客與計數模式 |
| GET `/api/admin/products` | q／category／page／availability／sort；確切庫存、價格、瀏覽數、明細累計 sold |
| GET `/api/admin/orders` | 全部顧客最近 100 筆 |
| GET `/api/admin/orders/<id>` | 訂單及成交明細 |
| GET `/api/admin/dashboard` | 營收、訂單、庫存、熱門與 PG／Redis／回寫狀態 |
| GET `/api/admin/experiments` | 原正式／煙霧 CSV，不修改格式或結果 |

availability：空／in_stock／low／out；sort：id／stock_asc／stock_desc。供貨顯示遵守 >10、1–10、0 三段。舊 `/api/bootstrap`、`/api/products`、商品 view、`/api/orders`、訂單詳情、`/api/dashboard`、`/api/experiments` 全部移除。

Q01_ADMIN_TOKEN 未設定時隨機產生。有效 `/admin/?token=...` 換得 HttpOnly、SameSite=Strict cookie 後 303 至 `/admin/`。無 cookie 時頁面顯示「需要後台權杖」且不載入資料／腳本；`/api/admin/*` 各種方法都先回 401。API query token 不作為 cookie 替代。前台頁面沒有後台連結。

## 測試與結果

- `python3 -m unittest discover -s project/web/tests -v`：12/12 通過；以 q01_web 執行網站功能。實際 HTTP 檢查未授權 GET／POST／PUT／DELETE／PATCH／OPTIONS／HEAD 皆 401、cookie flags／303、授權後 200、舊入口 404；並驗證前台欄位與訂單隔離、庫存篩選／排序及已售數量。
- 同套測試保留並行相同請求只建立一單、十筆競爭庫存 1 不超賣、整車回滾、成交快照、無效輸入、PG 計數及 Redis 回寫／遺失 key 停止。
- `web/tests/frontend.js` 以既有工具 V8 執行：9 組通過，兩個前台與六個後台頁面可執行；含整數格式、顧客切換、延遲明細防護與購物車結果不明重試。
- `python3 project/web/tests/check_cli.py`：PG／Redis 實際程序啟動、隨機權杖、前後台 HTTP、q01_web advisory lock、SIGTERM 正常停止通過；錯誤帳號會提示 setup_web_role.sh。
- `bash project/security/verify_web_role.sh`：22/22。

## 偏離規格與 PM 待處理

功能依 web_split.md 實作。未進行真實瀏覽器排版／人工點擊：環境無瀏覽器、Node，且派工禁止安裝套件；已完成真實 HTTP、資料庫對帳與 V8 簡化 DOM 檢查。請 PM 以瀏覽器核對前台不出現後台內容，以及後台庫存與 SQL 一致。

此為**展示等級**分離；目前顧客選單可切換身份，customer_id 不是身份驗證。後台權杖也不是正式登入系統。既有 T4 歷史訂單 #1、#5 的金額差額詳 T4 回報，未自行改規格或修歷史成交資料。

## 啟動與停止

同一程序同時提供前後台：`python3 project/web/server.py`。前台 `http://127.0.0.1:8000/`；後台用終端機印出的 `http://127.0.0.1:8000/admin/?token=...`，轉址後為 `/admin/`。首次初始化／授權步驟見 web/README.md；Redis 啟動用 `--counter redis --interval 5`。正常 Ctrl+C 或 SIGTERM 停止；**交付時網站已停止**。
