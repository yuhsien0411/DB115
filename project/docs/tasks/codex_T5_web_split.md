# 任務 T5（Codex）：網站拆成前台與後台

依 [decisions.md](../decisions.md) D17，甲方要求電商網站的前台和後台分開：顧客用前台，我們在後台看庫存與營運數據。

**完整規格見 [design/web_split.md](../design/web_split.md)**，請照著實作。

## 順序

先做 [T4（金額改整數）](codex_T4_integer_money.md)，再做 T5。兩者都動到 `web/`，一起做也可以，但要分開回報。

## 範圍

- 只改 `web/`，以及 `docs/interfaces.md` §7。
- `web/README.md` 改寫成前台、後台兩段，各自說明啟動方式和網址。
- 不改 `q01` 的 public 表，也不改核心實驗程式。

## 重點檢查

- 前台 API 不能洩漏 `stock`、`view_count`、`live_count`、`revenue`，也不能洩漏其他顧客的訂單。
- 舊的 `/api/*` 路由要移除。
- `/api/admin/*` 沒有權杖時一律回 401。
- 規格中任何你認為不合理或做不到的地方，先在回報中提出，不要自行改規格。

## 回報

寫在 `docs/tasks/codex_T5_report.md`：改了哪些檔案、新的 API 清單、測試結果，以及偏離規格之處。
