# T9：後台自動更新實作回報

- 日期：2026-10-24
- 依據：完整閱讀 `codex_T9_admin_autorefresh.md`，並查閱其引用的 T456 防護、現有前端、測試與 `web/README.md`。
- 狀態：前端功能與前端測試完成；Python 整合測試因本次唯讀／不得停站限制尚未執行，不能宣稱已全數通過。

## 修改檔案

1. `project/web/static/admin/admin.js`
   - 營運總覽、庫存、訂單管理、計數與回寫的標題列，在重新整理旁增加「自動更新」按鈕與 `aria-pressed`、最後成功時間。對照實驗與交付檢查不顯示此切換按鈕，計時器不讀取或重畫這兩頁。
   - 開啟後以單一 2 秒計時器更新目前頁面，關閉時清除計時器。以 `q01_admin_autorefresh` 保存布林字串偏好，讀寫分別使用 try/catch；讀取失敗預設關閉，寫入失敗仍可在目前分頁切換。
   - 背景分頁、訂單明細 dialog 開啟、上次重畫未完成、庫存篩選表單內有焦點時跳過。請求完成時再次檢查背景／dialog／焦點／開關，避免請求途中開始輸入時仍替換畫面；序號與目前 hash 檢查避免舊回應覆蓋新頁。
   - 同頁更新保存視窗水平與垂直捲動位置；沿用庫存頁碼、查詢、分類、庫存狀態與排序，不重設為第一頁。
   - 總覽的 dashboard 與最近訂單都取得成功後才提交整頁內容。四個指定頁面更新失敗時不寫入 `#main.innerHTML`，僅在旁標示「更新失敗」，保留原內容與最後成功時間；下一次成功清除錯誤。
   - 統計卡、庫存／已售欄位、計數頁的 PG／Redis／差額數字使用穩定識別碼比較前後值，僅對改變者短暫標示。
2. `project/web/static/common.css`
   - 增加更新控制區、啟用與錯誤狀態、窄螢幕換行樣式；數值變動動畫為 0.8 秒。
   - JavaScript 在 `prefers-reduced-motion: reduce` 時不加動畫標記，CSS 亦僅在 `no-preference` 時啟用動畫。
3. `project/web/tests/frontend.js`
   - 延用純 JavaScript 與簡化 DOM，加入可控制的計時器、焦點、dialog、延遲與失敗回應等測試替身，保留既有前台檢查。
   - 新增四頁有切換按鈕／另外兩頁沒有、2 秒頻率、偏好還原與開關保存、跳過條件、延遲回應、捲動還原、庫存篩選與頁碼、失敗不替換內容與成功復原、數值標示及減少動態效果檢查。
   - 分別驗證 localStorage 讀取例外、寫入例外、讀寫同時例外，均可正常顯示、開啟、更新與關閉。
4. `project/web/README.md`
   - 後台章節補充自動更新用法、頻率、偏好保存、跳過情況及失敗行為。
5. `project/docs/tasks/codex_T9_report.md`
   - 本回報。

未修改 `admin/index.html`、`common.js` 或其他檔案；未修改後端、設計與決策文件。未使用 git、安裝套件、執行正式壓測、修改資料庫／Redis／帳號／授權，也未停止或重啟現有網站。

## 測試與結果

### 前端 JavaScript：通過

以 `command -v node`、`command -v nodejs` 確認容器沒有這兩個指令，因此依 README 的方式改以工具內建 V8 執行相同 `runFrontendChecks`，沒有安裝套件。

以 `python3 -B` 讀取下列四個檔案的 UTF-8 文字，作為 V8 的 `sources`：

```text
common = project/web/static/common.js
store  = project/web/static/store/store.js
admin  = project/web/static/admin/admin.js
tests  = project/web/tests/frontend.js
```

V8 執行內容：

```javascript
const run = new Function(sources.tests + '\nreturn runFrontendChecks;')();
const checks = await run(sources);
// checks.length === 12；未拋出例外。
```

最終版本 12 組全部通過：前台 4 組、後台六頁樣板與按鈕範圍 6 組、自動更新行為 1 組、localStorage 例外 1 組。自動更新行為包含總覽最近訂單 API 失敗時，統計卡與訂單內容均不被部分更新。

有 Node 的環境可直接重跑：

```bash
node project/web/tests/frontend.js
```

### Python：僅測試載入通過，完整執行未進行

實際執行：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B - <<'PY'
import unittest
suite = unittest.defaultTestLoader.discover('project/web/tests')
print(suite.countTestCases())
PY
```

結果：成功載入 **12 項**測試。這僅證明測試與後端模組可匯入，並非整合測試通過；使用 `-B` 與環境變數避免修改允許範圍外的 bytecode 檔。

未執行任務單要求的 `python3 -m unittest discover -s project/web/tests -v`：`test_store.py` 的 fixture 以 student 連線、讀取 public 指紋，並在 `q01_web_demo` 新增／刪除商品、顧客與訂單；測試本體也包含扣庫存、瀏覽計數與 Redis 操作。檔頭及 README 均要求網站停止，`Store.start()` 亦以 schema 單例鎖阻擋與展示服務並行。這與 T9「只能讀 q01_web_demo」及「不要停止或重啟正在執行的 server.py」衝突。依任務單要求採最保守做法，保留服務與資料，不為完成測試擴大權限或繞過鎖。

### q01_web 唯讀連線：通過

以 `python3 -B` 與既有 asyncpg 執行以下唯讀檢查：

```python
conn = await asyncpg.connect(
    database='q01', user='q01_web', host='127.0.0.1',
    server_settings={'default_transaction_read_only': 'on'},
)
try:
    async with conn.transaction(readonly=True):
        role = await conn.fetchval('SELECT current_user')
        products = await conn.fetchval('SELECT count(*) FROM q01_web_demo.products')
        orders = await conn.fetchval('SELECT count(*) FROM q01_web_demo.orders')
finally:
    await conn.close()
```

結果：`role=q01_web, products=1000, orders=6`，沒有執行資料寫入。這不代替上述整合測試。

### 現有服務與靜態檔：通過

使用 Python 標準庫 `urllib.request.urlopen` 讀取現有 `http://127.0.0.1:8000/common.css` 與 `/common.js`，結果均為 HTTP 200，內容與磁碟目前檔案一致（分別 16,552 與 4,415 bytes）。未取得或輸出後台權杖。

以 `ps -eo pid,lstart,args` 確認原有網站 PID **67840**、啟動時間 **2026-10-24 14:25:51 UTC**，仍執行 `python3 project/web/server.py --counter redis --interval 5`；本次沒有對其送出停止／重啟訊號。

## 偏離規格與 PM 待辦

- 功能項目均已實作，包含可選的數值變動提示；沒有略過動畫需求。
- 完成條件中的 Python 整合測試尚未驗證。請 PM 在甲方允許停站、且另行允許測試資料寫入的時段，依既有 README 安排完整測試；本次不自行變更唯讀限制、停止服務或調整測試／後端以繞過限制。
- 前端已依既有 README 使用 V8 替代 Node；簡化 DOM 無法驗證實際瀏覽器排版、捲動布局與動畫觀感，請 PM 重新整理已登入後台的瀏覽器，確認四頁開關、窄螢幕顯示、實際捲動與減少動態效果。自動更新需在希望觀察的後台分頁保持前景；開啟訂單明細或在庫存篩選表單輸入時會依規格暫停。
- 不需要 PM 修改後端、資料表、帳號或授權；`tools/web_rush.py` 仍由 PM 負責，本次未修改或執行。
