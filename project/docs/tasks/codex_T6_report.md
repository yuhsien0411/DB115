# T6 回報：執行期改用 q01_web

2026-10-24；在 T4 整數遷移、T5 前後台分離後完成。

## 修改檔案

- `web/server.py`：Store 的連線池及 advisory lock 連線皆明確使用 user=q01_web、host=127.0.0.1、database=q01；新增 --db-user／--db-host，可與原 --db 搭配。程式沒有密碼或自行讀寫密碼檔，交由 asyncpg 自動取得。
- `--init-demo` 固定 student／unix socket，在交易內建表／遷移並複製 seed，完成後提示 setup_web_role.sh 並結束，讓管理者依序 init → setup → 啟動。連線／權限失敗提供 setup_web_role.sh 提示與結束碼 1；初始化失敗、連接埠衝突也會釋放資源。
- `web/tests/test_store.py`：網站功能皆走預設低權限 Store，確認 pool 與 owner current_user 均 q01_web，新增修改價格必須得到 InsufficientPrivilegeError。原測試的隨機 schema 改為現有 q01_web_demo 的獨立 fixture；student 只負責準備／清理及觀察 public 指紋。
- `web/tests/check_cli.py`：驗證 PG／Redis 真實程序、角色、SIGTERM、錯誤帳號提示與釋鎖。
- `web/README.md`、`docs/interfaces.md` §7／§8、`docs/audit.md` 與本回報。測試證據位於 `web/tests/integration.log`、`cli.log`、`role-verification.log`、`db-state.log`。

## 指令與結果

| 指令／驗證 | 結果 |
|---|---|
| `python3 project/web/server.py --init-demo` | student 初始化成功，印出授權提示後結束 |
| `python3 -m unittest discover -s project/web/tests -v` | 12/12；功能與 HTTP 以 q01_web 執行，含價格更新拒絕 |
| `python3 project/web/tests/check_cli.py` | PG／Redis 啟動、隨機權杖、HTTP、q01_web 鎖連線、SIGTERM 正常停止通過；錯誤帳號提示／結束碼通過 |
| `bash project/security/verify_web_role.sh` | **22/22，0 項不符** |
| public.products 指紋前後比對 | 均 f1496a1de96b3d6a68bbf34271d96af1 |
| q01_web 角色、展示表授權 | 與事前紀錄一致，未執行授權變更；完整最終 ACL／型別快照供 PM 與其事前快照核對 |

未遇到超出既有權限表的需求；SELECT FOR UPDATE、列鎖、扣庫存、計數、序列、訂單／明細 INSERT、回寫 log 與 advisory lock 均正常。不需修改任何角色或授權。T4 原地改型別保留表與授權，故沒有執行 setup_web_role.sh，也沒有讀取或修改 ~/.pgpass。

測試結束已移除 fixture 與測試 Redis run keys。原有展示資料維持 1,000 商品、10 顧客、3 訂單、4 明細；展示序列因測試 INSERT／驗權交易而前進，未重設序列。正式實驗與課程資料未修改。

## 偏離規格與 PM 待處理

- 為符合派工單只允許 q01_web_demo 的限制，測試不再建立隨機 schema；不向 q01_web 增加任何授權。測試管理操作仍需 student，所有待驗證網站行為使用 q01_web。
- **建議決策 D?**：把 `--init-demo` 定為初始化後結束，對齊 init → setup_web_role → 啟動流程，避免尚未授權就啟動。已同步允許範圍的文件；主 README 與設計書不在可修改範圍，請 PM 同步其仍表示 init 直接開網站的範例。
- 請 PM 處理 T4 既有兩張展示訂單的四捨五入差額；唯讀稽核為六項 PASS／一項 FAIL（2 筆），未掩蓋結果。
- 既有 Redis 沒有 ACL 隔離，仍遵守只操作 q01:web_*；正式課程資料庫與 Redis 設定未動。
- 無真實瀏覽器人工驗收；JavaScript 以既有 V8 通過 9 組檢查，未安裝套件。

## 啟動方式與最終狀態

從 `/workspace`：

```bash
python3 project/web/server.py --init-demo
bash project/security/setup_web_role.sh   # 首次建立／重建表後，由管理者執行
python3 project/web/server.py             # 預設 q01_web／TCP
# 或先正常停止舊程序，再切換
python3 project/web/server.py --counter redis --interval 5
```

前台 `http://127.0.0.1:8000/`；後台使用啟動時印出的 `http://127.0.0.1:8000/admin/?token=...`，成功後轉址 `/admin/`。兩者由同一程序提供；Ctrl+C／SIGTERM 正常停止並做最後回寫。

範圍核對：允許路徑外 100 個非 log 專案檔案 SHA-256 前後一致（`web/tests/scope-verification.log`）；持續產生的任務 log 未納入此子集，完整 /workspace 快照仍由 PM 依派工單比對。

**交付時網站保持停止**；沒有殘留測試程序或展示 advisory lock，q01_web 連線 0、fixture 0。
