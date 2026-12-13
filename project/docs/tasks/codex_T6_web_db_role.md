# 任務 T6（Codex）：網站改用低權限帳號 q01_web 連線

依 [decisions.md](../decisions.md) D18，網站執行期改用 `q01_web`。帳號、授權和驗證腳本 PM 已完成並驗證（22/22），設計見 [design/least_privilege.md](../design/least_privilege.md)。這個任務只需要改 `web/`。

## 要做

1. `web/server.py`：
   - 執行期的連線池和 advisory lock 連線，改用 `host=127.0.0.1 user=q01_web database=q01`。密碼由 asyncpg 自動讀 `~/.pgpass`，**不要**把密碼寫進程式或設定檔。
   - 新增 `--db-user`（預設 `q01_web`）和 `--db-host`（預設 `127.0.0.1`）參數。
   - `--init-demo` 那段仍用 `student`（unix socket）建 schema 和複製 seed，完成後提示要執行 `bash project/security/setup_web_role.sh`。
   - 連線失敗（例如還沒建帳號、密碼錯）時，印出清楚的提示，告訴使用者先跑 `setup_web_role.sh`。
2. 確認網站執行期**不需要**任何超出 [權限表](../design/least_privilege.md#權限表) 的權限。若某功能確實需要更多權限，先回報 PM，不要自己去改授權。
3. `web/tests`：測試改用 `q01_web` 跑，並新增一項測試：以 `q01_web` 修改商品價格必須被拒。
4. 更新 `web/README.md` 的啟動步驟（init → setup_web_role → 啟動），以及 `docs/interfaces.md` §7。

## 順序

T4（金額改整數）→ T5（前後台分離）→ T6，也可以三個一起做。T4 如果是用重建表的方式改型別，改完要重跑 `setup_web_role.sh`，否則授權會消失。

## 回報

寫在 `docs/tasks/codex_T6_report.md`：改了哪些檔案、測試結果、有沒有遇到權限不足的地方。
