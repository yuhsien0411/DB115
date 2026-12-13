# T4 回報：金額改為整數元

2026-10-24。依 T456 派工單先讀完三張任務及設計，依 T4 → T5 → T6 順序實作；未使用 git、未安裝套件。

## 修改檔案

- `web/schema.sql`：price、amount、unit_price 新表皆為 integer；DO 區塊只對仍為 numeric 的三欄執行 `ALTER ... TYPE integer USING round(...)::integer`，保留既有表、資料與授權。
- `web/server.py`：移除 Decimal 序列化，成交金額走整數；PG 總瀏覽數 `sum(bigint)` 顯式轉 bigint，確保儀表板也回傳 JSON 整數。總額超出 integer 上限回 400。
- `web/static/common.js`：原 app.js 的 money() 搬入共用工具，顯示 `NT$ 1,234`，不顯示小數。
- `web/tests/test_store.py`、`web/tests/frontend.js`：整數 fixture／型別斷言，保留成交快照、忽略前端價格、扣庫存及冪等測試。
- `web/README.md`、`docs/interfaces.md` §7／§8、`docs/audit.md`：整數契約與既有歷史差額說明。
- 本回報；驗證證據位於 `web/tests/integration.log`、`frontend-v8.log`、`audit.log`、`db-state.log`。

## 遷移與驗證

已在 q01 的 **q01_web_demo** 執行原地遷移，三欄確認全為 integer。未改 public 表與型別，未重建表或重設庫存／訂單；初始 1,000 件商品、3 張訂單、4 筆明細仍保留。

| 指令／檢查 | 結果 |
|---|---|
| `psql -X -v ON_ERROR_STOP=1 -1 -d q01 -f project/web/schema.sql`，執行兩次 | 均成功，第二次無重複 seed 或型別遷移 |
| `python3 project/web/server.py --init-demo` | student／unix socket 成功，提示 setup_web_role.sh 後結束 |
| `python3 -m unittest discover -s project/web/tests -v` | 12/12 通過；網站功能以 q01_web 執行，管理連線只準備／清理 fixture |
| `web/tests/frontend.js` 的 runFrontendChecks，工具既有 V8 執行 | 9 組通過，含整數格式、購物車與原請求重試 |
| `bash project/security/verify_web_role.sh` | 22/22，原授權保留 |
| `psql -X -v ON_ERROR_STOP=1 -d q01 -f project/web/audit.sql` | exit 0；六項 PASS，第 02 項歷史資料 FAIL（2 筆），詳下 |

## 規格衝突與 PM 待處理

舊價格含小數，訂單金額與每行成交單價分別 `round` 後，不保證加總相等。依任務指定保留逐欄四捨五入，未自行重算歷史訂單或刪除展示資料：

| 舊訂單 | 取整後 amount | 取整後明細加總 | 差額 amount − 明細 |
|---|---:|---:|---:|
| #1 | 3404 | 3403 | +1 |
| #2 | 1884 | 1884 | 0 |
| #5 | 12354 | 12355 | −1 |

新成立整數訂單測試全部對帳一致。**建議決策 D?**：由 PM／甲方決定歷史展示訂單要以逐行整數成交單價重算總額，或重建展示資料；核定前保持本次保守遷移結果。未修改 docs/decisions.md、docs/design/* 或主專案 schema.sql。

容器未提供 Node／瀏覽器，亦未安裝套件；JavaScript 已由既有 V8 執行同一測試函式，視覺與人工點擊交 PM 驗收。

## 啟動方式與交付狀態

初始化：`python3 project/web/server.py --init-demo`；首次建立／重建後由管理者執行 `bash project/security/setup_web_role.sh`，再啟動 `python3 project/web/server.py`。前台 `http://127.0.0.1:8000/`，後台使用啟動終端機印出的 `http://127.0.0.1:8000/admin/?token=...`，驗證後轉址 `/admin/`。Redis 模式：`python3 project/web/server.py --counter redis --interval 5`，切換前先 Ctrl+C 正常停止。

交付時網站保持**停止**，測試程序與展示 advisory lock 均已釋放。
