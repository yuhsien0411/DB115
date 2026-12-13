# T8 驗收紀錄（PM）：前台顯示剩餘庫存

- 日期：2026-10-24。依據 D30；派工單 [codex_T8_store_stock.md](codex_T8_store_stock.md)；Codex 回報 [codex_T8_report.md](codex_T8_report.md)。
- 第一次派工因 `/workspace` 不是 git repo、未加 `--skip-git-repo-check`，codex 立即結束（exit 1），未改任何檔案；加參數後重派成功。

## 防護比對

| 項目 | 結果 |
|---|---|
| 檔案 sha256 快照 | 變更只在允許範圍：`web/server.py`、`web/static/store/store.js`、`web/static/common.css`、`web/tests/test_store.py`、`web/tests/frontend.js`、`web/README.md`、`docs/interfaces.md`（僅 §7）、`docs/audit.md`；新增 `codex_T8_report.md` 與 `web/tests/t8-*.log` |
| DB 帳號、ACL、`q01_web` 授權、public 欄位型別 | 前後相同 |
| 執行中的網站 | Codex 作業期間未動（同一 pid） |

## PM 自測

| 檢查 | 結果 |
|---|---|
| 程式審閱 | 白名單只多 `stock`；409 訊息用鎖列後的 stock，交易／回滾不變；售完商品在購物車數量為 0 時停用結帳 |
| `python3 -m unittest discover -s project/web/tests -v` | 12/12 OK（甲方同意後先停站再跑；Codex 執行時被單例鎖擋下），輸出 `web/tests/t8-unittest-pm.log` |
| `bash project/security/verify_web_role.sh` | 22/22 |
| 重啟後實測 `GET /api/store/products` | 回傳含 `stock`，與 `q01_web_demo.products` 一致（商品 1 為 98），無 view_count 等後台欄位 |

## 結論與待辦

- 接受 T8。網站已用 `python3 project/web/server.py` 重啟（pg 模式）；後台 token 為隨機產生，已換新。
- 待甲方：瀏覽器實際查看商品卡、詳情、剩少量醒目色與購物車上限（容器內無瀏覽器）。
- PM 修正：`web/README.md` 中「整合測試未通過」的過時說明改為本驗收結果。
