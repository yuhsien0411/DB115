# 任務 T10（Codex）：對照實驗預設顯示正式量測、交付檢查 02 卡狀態

- 日期：2026-10-24
- 依據：[decisions.md](../decisions.md) D33
- 權限：`codex exec --sandbox danger-full-access`（D20），防護同 [codex_T456_dispatch.md](codex_T456_dispatch.md)

## 背景

第一批正式矩陣已由組員跑完（`results/runs.csv` 54 輪全部有效）；`results/_smoke/` 目前是空的。後台「對照實驗」頁預設資料來源是煙霧測試，一打開就顯示「尚無資料」。故障實驗 T=1、5 各只有第 3 次，第 1、2 次待組員補跑（D29）。

## 要做

1. `web/static/admin/admin.js`
   - 「對照實驗」頁的資料來源預設改為「正式量測」（`state.source` 初值 `formal`）。下拉選單仍可切回煙霧測試，其他行為不變。
   - 交付檢查「題 01 對照實驗」卡：狀態標籤改為「主矩陣已完成，故障測試待補」；說明文字改為「兩方案 × 50／200／500 併發 × hot80／uniform1000（另加 hot5），每格 3 輪、暖機 30 秒＋正式 60 秒，已保留原始 log；Redis 故障少算量 T=1、5 各需 3 次，目前各 1 次。」。標籤顏色比照其他「尚待完成」的卡片。
2. `web/tests/frontend.js`：調整或新增檢查，確認對照實驗頁預設選取正式量測、02 卡的新文字。
3. `web/README.md`：若有提到預設顯示煙霧測試，一併改正。

## 可以修改的範圍（其他一律不准動）

- 檔案：`project/web/static/**`、`project/web/tests/frontend.js`、`project/web/README.md`、`project/docs/tasks/codex_T10_report.md`。
- 資料庫：不需要動。

## 明確禁止

- 修改 `web/server.py`、`docs/decisions.md`、`docs/design/*`、`docs/frontend_scope.md`、`security/`、`schema.sql`、`run_cell.py`、`run_matrix.sh`、`loader/`、`redis/`、`pg/`、`tools/`、`results/`、`project/README.md`。需要改時寫在回報。
- 修改帳號、授權、任何資料表；動 `/workspace` 以外的檔案；安裝套件；使用 git。
- 執行任何壓測（`run_cell.py`、`run_matrix.sh`、`crash_test.py`、`tools/web_rush.py`、`tools/watch_demo.sh`）。
- **不要停止或重啟正在執行的 `project/web/server.py`**。

## 完成條件

- `frontend.js` 的檢查全部通過（無 node 時照 T9 的方式）。
- 回報寫在 `docs/tasks/codex_T10_report.md`：改了哪些檔案、測試指令與結果、偏離規格之處。

遇到規格矛盾時不要自行改規格，在回報中說明並採最保守做法。
