# T8 回報：前台顯示剩餘庫存

日期：2026-10-24。實作者：Codex；PM：Claude。

## 交付狀態

程式、測試斷言與文件已實作。V8 前端檢查通過，權限驗證 22/22；**Python 整合測試未通過驗收**：12 項皆在初始化時被既有網站持有的 schema 單例鎖拒絕，尚未執行功能斷言。沒有停止或重啟服務，也沒有繞過／修改單例鎖。

## 修改檔案

| 檔案（相對 project/） | 內容 |
|---|---|
| `web/server.py` | 前台商品白名單加入 stock；庫存不足 409 訊息使用鎖列時的剩餘數，保留原交易與回滾邏輯。 |
| `web/static/store/store.js` | 商品卡與詳情顯示剩餘數、少量醒目樣式、庫存時效說明；購物車保存 stock，限制加入／+／輸入數量，最近瀏覽詳情時更新上限；相容舊 localStorage 與仍在執行的舊 API。 |
| `web/static/common.css` | 新增 `.stock-low` 醒目色與粗體。 |
| `web/tests/test_store.py` | 列表、PG 詳情、Redis 詳情、HTTP 商品回應的白名單斷言加入 stock，保留後台欄位禁入；核對整數型別與 11／10／1／0 邊界，新增剩 0 件及 HTTP 剩 3 件的 409 訊息與庫存／訂單不變斷言。 |
| `web/tests/frontend.js` | 允許剩餘庫存文字，保留營收、瀏覽次數、Redis 等洩漏檢查；新增數量上限、手動夾值、持久化、最近瀏覽、售完及舊項目相容檢查，保留顧客切換與原請求重試檢查。 |
| `web/README.md` | 更新 D30 供貨狀態、購物車與 409 說明，記錄本次驗證限制。 |
| `docs/interfaces.md` | 僅修改 §7 的前台 API 規則，標明 D30。 |
| `docs/audit.md` | 新增前台剩餘數與 SQL stock 核對案例；更新少量／售完與庫存不足操作。因購物車已限制數量，超量拒絕改以隔離測試或開發工具直接驗證 API。 |
| `web/tests/t8-unittest.log` | Python 整合測試原始輸出。 |
| `web/tests/t8-role.log` | 權限驗證原始輸出。 |
| `web/tests/t8-frontend-v8.log` | V8 前端驗證結果與執行方式摘要。 |
| `docs/tasks/codex_T8_report.md` | 本回報。 |

## 測試指令與結果

1. `python3 -m unittest discover -s project/web/tests -v`
   - 結束碼 1，`Ran 12 tests`、`FAILED (errors=12)`。
   - 全部在 `asyncSetUp → Store.start` 遇到 `RuntimeError: 此展示 schema 已有網站執行中，請先停止舊網站。`，fixture 尚未建立。
   - 網站功能測試仍設定為 q01_web／127.0.0.1；沒有改用高權限角色執行功能，也沒有更改正式鎖。student 的既有用途仍僅為測試準備／清理與唯讀指紋核對。
   - 此結果不能稱為功能測試通過，也尚不能證明新版 HTTP／結帳／Redis 整合驗收。

2. `frontend.js`：PATH 沒有 `node`，依既有 README 使用工具內建 V8，讀入實際 `common.js`、`store/store.js`、`admin/admin.js`，呼叫同一份 `runFrontendChecks(sources)`，沒有安裝套件。
   - 10 組檢查全部通過：前台兩頁、後台六頁、庫存／購物車檢查及原有行為檢查。
   - 涵蓋有貨／少量剩餘數、售完停用、+ 到頂停用、input max、超量／負數／零／小數輸入夾值、stock 與數量持久化、詳情更新上限、售完降為 0、舊項目 10,000 上限。
   - 同時核對結果不明時不因瀏覽詳情或重新整理而改動待確認請求／購物車、重試內容一致、顧客切換與延遲訂單回應隔離。
   - 簡化 DOM 檢查不取代瀏覽器排版與實際點擊驗收。具備 Node 的環境可直接執行 `node project/web/tests/frontend.js`。

3. `bash project/security/verify_web_role.sh`
   - 結束碼 0：22 項符合預期，0 項不符。使用既有腳本，未改帳號、授權或安全設定。

4. 補充無資料庫驗證：以 Python `ast.parse` 檢查 `server.py`、`test_store.py`，直接呼叫 `Store.store_product`，核對 11／10／1／0 四個邊界的六欄白名單、整數 stock、供貨狀態及後台欄位排除，全部 PASS。

5. `ps -p 54691 -o pid=,lstart=,stat=,comm=`：作業前後同一個 Python 網站程序仍在執行，啟動時間為 2026-10-24 13:46:04。未送任何停止／重啟訊號。

## 規格邊界與保守處理

- 任務要求全數整合測試通過，同時禁止停止現有網站；現有程式禁止同 schema 多個 Store，另開 HTTP port 仍會被同一把鎖擋下。因此保留現有保護與服務，將整合驗收列為未完成。
- 原 API 每項 quantity 最多 10,000，未更動此既有介面；前端採 `min(stock, 10000)`。沒有 stock 的舊項目仍為 10,000。展示商品的初始 stock 為 100，不影響本次展示規則。
- 最近瀏覽發現已售完時，購物車數量降為 0，停用該項數量控制及結帳；可移除或重新瀏覽確認供貨。此狀態也能保存／還原。若已有結果未明的結帳請求，仍優先保留原內容重試。
- 現有 Python 程序不會自動載入新版 `server.py`；新前端遇到舊 API 尚無 stock 時保留供貨標籤，避免顯示 undefined 或捏造庫存。完整剩餘數與新 409 訊息仍需新版程序。
- 未修改 decisions.md 或 docs/design/*；介面更新依既有 D30 註記於獲准修改的 §7，沒有另訂決策。

## 需要 PM 處理

1. 使用者結束目前展示後，由 PM 安排服務釋放 schema 鎖的時段，再執行上述 unittest，取得 12 項全部通過的實際證據；本次未代為停止現有網站。
2. 合適時機由 PM 載入新版服務並進行瀏覽器驗收，依 audit.md 核對商品卡／詳情剩餘數 = SQL stock、少量醒目、售完按鈕、購物車上限與 409 整筆回滾。

本次沒有使用 git、沒有安裝套件、沒有執行正式壓測；未修改禁止路徑、public 表、其他資料庫、帳號或授權。權限腳本的測試操作依其既有交易回滾機制執行；整合測試未取得鎖，未建立商品／顧客／訂單 fixture，也未啟動測試 Redis 回寫。
