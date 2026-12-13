# 任務 T9（Codex）：後台自動更新

- 日期：2026-10-24
- 依據：[decisions.md](../decisions.md) D32（甲方要在網站上看見高併發的效果；搶購腳本 `tools/web_rush.py` 由 PM 寫）
- 權限：`codex exec --sandbox danger-full-access`（D20），防護同 [codex_T456_dispatch.md](codex_T456_dispatch.md)

## 背景

PM 另寫 `tools/web_rush.py`，用很多虛擬顧客同時打 `/api/store/*`（瀏覽 +1、下單）。甲方要開著後台看數字一直變；目前後台只有「重新整理」按鈕，要手動按才會更新。

## 要做

1. `web/static/admin/admin.js`（必要時 `admin/index.html`、`common.css`、`common.js`）
   - 營運總覽、庫存、訂單管理、計數與回寫四頁的標題列，在「重新整理」旁加「自動更新」切換按鈕（`aria-pressed`）。開啟時每 2 秒重畫目前頁面，旁邊顯示「每 2 秒更新 · HH:MM:SS」（最後一次成功更新的時間）。
   - 對照實驗、交付檢查兩頁不顯示按鈕，計時器在這兩頁不重畫。
   - 這幾種情況要跳過這一次更新：分頁在背景（`document.hidden`）、訂單明細 dialog 開著、上一次重畫還沒完成、焦點在庫存篩選表單裡（使用者正在打字）。
   - 重畫後保持捲動位置、庫存頁的頁碼與篩選條件。
   - 偏好存在 `localStorage`（key `q01_admin_autorefresh`），讀寫都包 try/catch，讀不到就預設關閉。
   - 數字跟上一次不同時短暫標示（例如統計卡數值、庫存與已售欄位閃一下）；`prefers-reduced-motion: reduce` 時不做動畫。這項做不到可以略過，寫在回報。
   - 更新失敗時不要把整頁換成錯誤畫面，維持上一次內容並在旁邊標示「更新失敗」；下一次成功就恢復。
2. 測試 `web/tests/frontend.js`：加上自動更新按鈕存在於四頁、不在另外兩頁的檢查，以及 localStorage 例外時不會壞掉的檢查（照現有測試方式）。
3. 文件：`web/README.md` 補一句自動更新的用法。

## 可以修改的範圍（其他一律不准動）

- 檔案：`project/web/static/**`、`project/web/tests/frontend.js`、`project/web/README.md`、`project/docs/tasks/codex_T9_report.md`。
- 資料庫：不需要動。只能讀 `q01_web_demo`。

## 明確禁止

- 修改 `web/server.py`、`docs/decisions.md`、`docs/design/*`、`security/`、`schema.sql`、`run_cell.py`、`run_matrix.sh`、`loader/`、`redis/`、`pg/`、`tools/`、`results/`、`project/README.md`。需要改時寫在回報。
- 修改帳號、授權、任何資料表或其他資料庫；動 `~/.pgpass`、`~/.codex`、`~/.claude`、`/workspace` 以外的檔案；安裝套件；使用 git。
- 執行正式壓測（`run_cell.py`、`run_matrix.sh`、`crash_test.py`）。
- **不要停止或重啟正在執行的 `project/web/server.py`（甲方正在使用）**。靜態檔案改完後重新整理瀏覽器就會生效。

## 完成條件

- `python3 -m unittest discover -s project/web/tests -v` 仍全部通過（以 `q01_web` 執行）。
- `frontend.js` 能跑就跑（容器若無 node，照 README 說明的方式並寫明）。
- 回報寫在 `docs/tasks/codex_T9_report.md`：改了哪些檔案、測試指令與結果、偏離規格之處、需要 PM 處理的事項。

遇到規格矛盾時不要自行改規格，在回報中說明並採最保守做法。
