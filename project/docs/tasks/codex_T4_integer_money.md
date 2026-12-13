# 任務 T4（Codex）：前端金額改用整數

依 [decisions.md](../decisions.md) D16，甲方要求金額不用小數點。核心資料庫 `q01` 的 `public.products.price`、`orders.amount`、`order_items.unit_price` 已改為 `integer`（元），seed 值已四捨五入。`web/` 歸 Codex 負責（D15），PM 不直接修改，請 Codex 處理。

## 現況（PM 2026-10-24 06:38 查核）

- `web/schema.sql`：`q01_web_demo` 的 `price numeric(12,2)`、`amount numeric(14,2)`、`unit_price numeric(12,2)`。
- `q01_web_demo.products` 是在改型別前複製的，1,000 件裡有 990 件價格帶小數。
- `web/static/app.js:6` 的 `money()` 固定顯示兩位小數。
- `web/server.py` 用 `Decimal` 序列化。
- `web/tests/frontend.js` 的測試資料用 `'12.50'`。

## 要做

1. `web/schema.sql`：三個金額欄位改為 `integer`。已存在的 `q01_web_demo` 要能遷移（`ALTER ... TYPE integer USING round(...)`），只在仍是 numeric 時才轉。
2. `money()` 改為不顯示小數，例如 `NT$ 1,234`。
3. 移除不再需要的 `Decimal` 處理，或確認整數路徑正確。
4. 更新測試資料與斷言，改用整數價格，然後跑 `web/tests`。
5. 同步更新 `web/README.md` 和 `docs/interfaces.md` §7。

## 回報

寫在 `docs/tasks/codex_T4_report.md`：改了哪些檔案、測試結果、遷移是否已在 `q01_web_demo` 執行。
