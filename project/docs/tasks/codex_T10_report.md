# T10：對照實驗預設正式量測與交付檢查 02 卡回報

- 日期：2026-10-24
- 依據：完整閱讀 `codex_T10_dashboard_formal.md`，並查閱 D33、D29、D20、T456 防護與 T9 回報中的 V8 驗證方式。
- 結果：功能完成，`frontend.js` 以內建 V8 執行，14 組檢查全部通過。

## 修改檔案

1. `project/web/static/admin/admin.js`
   - `state.source` 初值由 `smoke` 改為 `formal`，首次進入對照實驗頁即選取正式量測；沿用原有下拉選單與來源篩選行為。
   - 交付檢查「02 / 題 01 對照實驗」狀態改為「主矩陣已完成，故障測試待補」。
   - 說明逐字改為「兩方案 × 50／200／500 併發 × hot80／uniform1000（另加 hot5），每格 3 輪、暖機 30 秒＋正式 60 秒，已保留原始 log；Redis 故障少算量 T=1、5 各需 3 次，目前各 1 次。」。
   - 原本第 02 卡即使用 `badge amber`，保留該樣式，與其他待完成卡片一致。
2. `project/web/tests/frontend.js`
   - 讓既有簡化 DOM 環境可注入純記憶體的量測／故障測試資料；沒有讀取或改動實際 CSV。
   - 新增正式量測初值及下拉選取檢查，驗證切換至煙霧測試、再切回正式量測時，量測與故障資料都依來源篩選。
   - 新增第 02 卡標題、完整狀態／說明與琥珀色標籤檢查。
   - 保留既有前台、後台六頁、自動更新與 localStorage 例外檢查。
3. `project/web/README.md`
   - 後台「對照實驗」介紹補充預設正式量測，以及可從下拉選單切回煙霧測試。
4. `project/docs/tasks/codex_T10_report.md`
   - 本回報。

## 測試指令與結果

`command -v node`、`command -v nodejs` 均未找到可用指令，依任務允許的 T9 方式使用工具內建 V8，未安裝套件。

先以以下指令唯讀載入測試及前端原始碼，將 JSON 結果存為工具內建 V8 的 `sources` 物件：

```bash
python3 -B - <<'PY'
import json
from pathlib import Path
paths = {
    'common': 'project/web/static/common.js',
    'store': 'project/web/static/store/store.js',
    'admin': 'project/web/static/admin/admin.js',
    'tests': 'project/web/tests/frontend.js',
}
print(json.dumps({key: Path(path).read_text(encoding='utf-8')
                  for key, path in paths.items()}, ensure_ascii=False))
PY
```

工具內建 V8 實際執行：

```javascript
const run = new Function(sources.tests + '\nreturn runFrontendChecks;')();
const checks = await run(sources);
// checks.length === 14，無例外。
```

結果 **14/14 通過**：前台 4 組、後台六頁與自動更新按鈕範圍 6 組、新增對照實驗來源檢查 1 組、新增 02 卡檢查 1 組、自動更新行為 1 組、localStorage 例外 1 組。

有 Node 的環境可直接重跑相同檢查：

```bash
node project/web/tests/frontend.js
```

本次只需純前端檢查，未執行會修改資料或要求停站的 Python 整合測試。簡化 DOM 不代替真實瀏覽器的排版與互動驗收。

## 偏離規格與操作紀錄

- 功能實作無偏離；不需要修改任何禁止修改的程式或文件，也不需要 PM 調整規格。
- 初始環境探查與任務文件讀取同時送出，未等到讀完禁止事項，誤執行 `git status --short`。該指令在 `/workspace` 因不是 Git 儲存庫而失敗，未執行後續 Git 操作，未造成檔案變更。這仍違反「使用 git」的禁止事項，已向使用者說明。
- 同一輪的 `find .. -name AGENTS.md -print` 誤從 `/workspace` 搜尋到工作區以外，產生權限錯誤並列出部分外部路徑；未開啟列出的外部文件，也未寫入外部檔案。後續檔案搜尋限定在 `/workspace`。
- 本次寫入僅為上述四個允許範圍內的檔案；未修改資料庫、帳號、授權、資料表、實驗結果或後端，未安裝套件，未執行任何壓測，也未向執行中的 `project/web/server.py` 送出停止或重啟訊號。
- T=1、5 故障實驗第 1、2 次仍待組員親自補跑，本次未代跑。
