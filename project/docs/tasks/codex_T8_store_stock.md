# 任務 T8（Codex）：前台顯示剩餘庫存

- 日期：2026-10-24
- 依據：[decisions.md](../decisions.md) D30（取代 D17 中「前台不顯示確切庫存」的部分）
- 規格：[design/web_split.md](../design/web_split.md)「前台」一節的供貨狀態表與「剩餘庫存的規則」
- 權限：`codex exec --sandbox danger-full-access`（D20），防護同 [codex_T456_dispatch.md](codex_T456_dispatch.md)

## 要做

1. `web/server.py`
   - `store_product` 白名單加入 `stock`（整數）。其他後台欄位（view_count、live_count、sold、revenue、counter 等）仍不得出現在前台回應。
   - 結帳庫存不足的 409 訊息改成附上目前剩餘數：`{name} 庫存不足（目前剩 {stock} 件），本次未建立訂單。` 行為不變：整筆回滾、不部分扣庫存。
2. `web/static/store/store.js`（必要時 `index.html`、`common.css`）
   - 商品卡與商品詳情：有貨／剩少量顯示「標籤 · 剩 N 件」，剩少量用醒目色；已售完維持「已售完」且按鈕停用。
   - 詳情的說明改成「庫存為目前數字，結帳時由伺服器重新確認。」之類，意思要清楚。
   - 購物車：存入商品時一併存 `stock`；數量上限為該值（+ 按鈕在上限時停用、輸入框 max 與手動輸入都夾在上限內）。購物車可顯示「最多 N 件」。舊的 localStorage 購物車項目沒有 `stock` 時沿用原上限 10000，不可壞掉。
   - 不得改動結帳冪等／重試、顧客切換等既有行為。
3. 測試 `web/tests/`
   - `test_store.py`：前台欄位集合改為 `{product_id, name, category, price, availability, stock}`，並保留「不含 view_count 等後台欄位」的斷言；新增 409 訊息含剩餘數的斷言。
   - `frontend.js`：前台洩漏檢查不再把「庫存 N 件／剩 N 件」視為洩漏，但仍檢查營收、瀏覽次數、Redis 等；新增剩餘數顯示與購物車上限的檢查。
4. 文件
   - `docs/interfaces.md` §7「前台 HTTP API」：白名單加 stock、移除「庫存不足錯誤不含確切剩餘數量」，改寫成新規則並標 D30。
   - `web/README.md`：更新供貨狀態那一段。
   - `docs/audit.md`：人工操作單若有「前台不顯示庫存」的預期，改成「前台剩餘數 = SQL 查到的 stock」，並在案例中加一列核對。

## 可以修改的範圍（其他一律不准動）

- 檔案：`project/web/**`、`project/docs/interfaces.md` §7、`project/docs/audit.md`、`project/docs/tasks/codex_T8_report.md`。
- 資料庫：只能讀寫 `q01` 資料庫的 `q01_web_demo` schema（測試本來就會建立／清理自己的商品）。
- 可以執行：`web/tests`、`bash project/security/verify_web_role.sh`。

## 明確禁止

- 修改 `docs/decisions.md`、`docs/design/*`、`security/`、`schema.sql`、`run_cell.py`、`run_matrix.sh`、`loader/`、`redis/`、`pg/`、`tools/`、`results/`、`project/README.md`。需要改時寫在回報。
- 修改帳號、授權、`q01` public 表或其他資料庫；動 `~/.pgpass`、`~/.codex`、`~/.claude`、`/workspace` 以外的檔案；安裝套件；使用 git。
- 執行正式壓測（`run_cell.py`、`run_matrix.sh`、`crash_test.py`）。
- **不要停止或重啟正在執行的 `project/web/server.py`（甲方可能正在使用）**。測試請用測試本身的方式或另開其他 port。

## 完成條件

- `python3 -m unittest discover -s project/web/tests -v` 全部通過（以 `q01_web` 執行）。
- `frontend.js` 能跑就跑（容器若無 node，照 README 說明的方式並寫明）。
- `bash project/security/verify_web_role.sh` 仍全數通過（D18 起為 22/22）。
- 回報寫在 `docs/tasks/codex_T8_report.md`：改了哪些檔案、測試指令與結果、偏離規格之處、需要 PM 處理的事項。

遇到規格矛盾時不要自行改規格，在回報中說明並採最保守做法。
