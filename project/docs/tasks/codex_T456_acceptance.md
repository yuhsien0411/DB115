# T4–T6 驗收紀錄（PM，依 D20）

- 日期：2026-10-24
- 派工：[codex_T456_dispatch.md](codex_T456_dispatch.md)
- Codex 回報：[T4](codex_T4_report.md)、[T5](codex_T5_report.md)、[T6](codex_T6_report.md)、[總結](codex_T456_final.md)
- 結論：**通過**。有一項資料問題待甲方決定（見最後一節）。

## 範圍檢查

| 項目 | 方法 | 結果 |
|---|---|---|
| 檔案範圍 | 派工前後對 `/workspace` 做 sha256 快照比對（不含 results、`__pycache__`） | 新增、修改、刪除的檔案全部在允許範圍內：`web/**`、`docs/interfaces.md`、`docs/audit.md`、`docs/tasks/codex_T*`。`README.md`、`decisions.md`、`run_cell.py`、`docs/design/run_cell.md` 的變更是 PM 自己改的 |
| 重疊檔案的寫入者 | 檢查 Codex session log 中的指令 | `README.md`、`security/*` 只被讀取或執行；沒有任何 GRANT、REVOKE 或帳號變更 |
| 資料庫狀態 | 比對帳號、各資料庫的 ACL、schema 清單、`q01_web` 授權、public 金額欄位型別 | 與事前快照完全一致 |
| `~/.pgpass` | sha256 | 未變更 |

## PM 自行重跑

| 測試 | 結果 |
|---|---|
| `python3 -m unittest discover -s project/web/tests` | 12/12 OK |
| `python3 project/web/tests/check_cli.py` | 全部 PASS |
| `bash project/security/verify_web_role.sh` | 22/22 |

## PM 獨立 API 測試（不依賴 Codex 的測試碼）

啟動網站後直接以 HTTP 呼叫：

- **前台**：
  - bootstrap、商品列表、瀏覽、下單的回應都不含 `stock`、`view_count`、`live_count`、`revenue`、`sold`、`counter` 等後台欄位。
  - 價格全為整數，商品只顯示供貨狀態。
  - 查訂單不帶 `customer_id` 回 400。
  - 顧客 1 查顧客 2 的訂單回 404，自己的訂單列表也不含別人的單。
- **舊路由**：`/api/products`、`/api/dashboard`、`/api/orders`、`/api/experiments`、`/api/bootstrap` 全部 404。
- **後台**：
  - 沒有權杖或權杖錯誤時，`/api/admin/*` 回 401。
  - 帶權杖進入後取得 HttpOnly cookie。
  - `/api/admin/products` 的庫存與資料庫逐件一致。
  - `/api/admin/orders` 看得到全部顧客的訂單。
- **副作用**：測試時在展示資料中為顧客 2 建立了訂單 #36，商品 7 庫存減 1，商品 1 的瀏覽數加 1。只影響展示資料，不影響實驗。

## 採納的建議

- Codex 建議 `--init-demo` 初始化後即結束 → 採納為 D22，並同步主 README 與 design/least_privilege.md。

## 待甲方決定

- 展示訂單 #1、#5 是金額還有小數時建立的，轉成整數後，總額與明細加總不一致（唯讀稽核：六項 PASS、一項 FAIL，共 2 筆）。建議依四捨五入後的明細重算總額。
- 尚未以真實瀏覽器做人工點擊驗收（容器內沒有瀏覽器）。
