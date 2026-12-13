# 派工單：T4 → T5 → T6（PM 透過 CLI 派給 Codex）

- 日期：2026-10-24
- 權限：`codex exec --sandbox danger-full-access`（甲方同意，D20）。沙箱在此容器無法運作（見 D7），所以改用以下防護。

## 防護（PM 執行）

1. **事前**：備份 `web/`；對 `/workspace` 全部檔案做 sha256 快照；記錄 DB 帳號、資料庫 ACL、schema、`q01_web` 的授權與 public 金額欄位型別。
2. **事中**：在指示中限定可修改的路徑與資料庫物件（見下）。
3. **事後**：比對檔案快照，範圍外的變更一律回報甲方；比對 DB 狀態；PM 自己跑 `web/tests`、`security/verify_web_role.sh`，並實測前台 API 有沒有洩漏後台資料。

## 給 Codex 的指示

你是本專題的實作者，PM 是 Claude。請依序完成以下三張任務單，三張都要先讀完再動手：

1. `project/docs/tasks/codex_T4_integer_money.md`（前端金額改整數）
2. `project/docs/tasks/codex_T5_web_split.md`（前台、後台分離；規格在 `project/docs/design/web_split.md`）
3. `project/docs/tasks/codex_T6_web_db_role.md`（網站執行期改用 `q01_web`；設計在 `project/docs/design/least_privilege.md`）

另外先讀 `project/README.md` 和 `project/docs/interfaces.md`。

### 你可以修改的範圍（其他一律不准動）

- 檔案：`project/web/**`、`project/docs/interfaces.md` 的 §7（本機電商網站）與 §8（唯讀稽核 SQL）、`project/docs/audit.md`、`project/docs/tasks/codex_T4_report.md`、`codex_T5_report.md`、`codex_T6_report.md`。
- 資料庫：只能動 `q01` 資料庫裡的 `q01_web_demo` schema，例如改欄位型別、重建展示資料。
- 可以執行：`bash project/security/setup_web_role.sh`（可重跑）、`bash project/security/verify_web_role.sh`、`web/tests`，以及啟動或停止 `project/web/server.py`。

### 明確禁止

- 修改 `project/` 下 web 以外的任何程式或文件，包括 `schema.sql`、`security/`、`run_cell.py`、`loader/`、`redis/`、`pg/`、`docs/decisions.md`、`docs/design/*`、`README.md`。若需要改，寫在回報裡由 PM 處理。若有新決策，在回報中寫成「建議決策 D?」。
- 修改 `q01` 的 public 表、`shop`、`graph`、`norm`、`postgres` 資料庫，或修改任何帳號與授權。`q01_web` 的權限不夠時要回報，不准自己加權限。
- 動 `~/.pgpass`、`~/.codex`、`~/.claude`、`/workspace` 以外的檔案，或安裝套件。
- 執行正式壓測（`run_cell.py`、`crash_test.py`）、刪除 `results/`、操作課程 Redis 中非 `q01:web_*` 的 key。
- 使用 git 指令。

### 完成條件

- `web/tests` 全部通過，而且是以 `q01_web` 執行（T6）。
- `bash project/security/verify_web_role.sh` 結果仍是 22/22。
- 三份回報都寫好，各自列出：改了哪些檔案、測試指令與結果、偏離規格之處、需要 PM 處理的事項。
- 最後讓網站保持**停止**狀態，並在回報中寫明前台與後台的啟動方式和網址。

遇到規格矛盾或做不到的地方，不要自行改規格，在回報中說明，並選擇最保守的做法。
