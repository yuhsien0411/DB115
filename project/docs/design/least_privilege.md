# 網站低權限帳號 `q01_web`（最小權限原則）

決策：[decisions.md](../decisions.md) D18；D37 起網站改用 public 表，權限表已更新。對應防禦題庫 **防 06「你的連線帳號有多大權力」**，以及講授 W7「應用開發與資料庫安全」。

## 為什麼做

課程給的 `student` 是 superuser。網站如果用它連線，被 SQL Injection 打穿時，攻擊者的上限是 **全部資料庫可讀、可寫、可 DROP**，還能讀伺服器上的檔案。題庫明說用 `student` 不扣分，但「真的建過一個權限比較小的應用帳號」可以加分。

## 誰用哪個帳號

| 程式 | 帳號 | 原因 |
|---|---|---|
| 網站執行期（`web/server.py`） | **`q01_web`** | 面對使用者輸入，是最可能被打穿的地方 |
| 核心實驗（run_cell、loader、flush_worker、sample_waits） | `student` | 不接受外部輸入。壓測要開數百條連線，`sample_waits` 也要讀其他連線的 `pg_stat_activity`，一般帳號只看得到自己的連線 |
| `schema.sql`、`security/*.sh` | `student` | 管理用途 |

## 權限表

| 物件 | q01_web 的權限 | 刻意不給 |
|---|---|---|
| 帳號屬性 | LOGIN，`CONNECTION LIMIT 20` | SUPERUSER、CREATEDB、CREATEROLE、REPLICATION、BYPASSRLS |
| 資料庫 `q01` | CONNECT | TEMP（已從 PUBLIC 收回） |
| schema `public` | USAGE | CREATE |
| `customers` | **只能 SELECT `customer_id`、`name` 兩欄** | 讀 email、城市、註冊日；新增、修改、刪除 |
| `products` | SELECT、**只能 UPDATE `stock` 與 `view_count` 兩欄** | 改價格、名稱；新增、刪除 |
| `orders`、`order_items` | SELECT、INSERT | UPDATE、DELETE：成交紀錄寫入後就固定 |
| `order_requests`（冪等紀錄） | SELECT、INSERT | UPDATE、DELETE |
| `cart_items`（購物車，D38） | SELECT、INSERT、DELETE、**只能 UPDATE `quantity`** | 改 `added_price`（加入時價格）、`customer_id`、`product_id`；TRUNCATE |
| `view_flush_log` | SELECT、INSERT | UPDATE、DELETE |
| 序列 `q01_order_id_seq`、`view_flush_log_flush_id_seq` | USAGE | — |
| 函數 `place_order(int, int[], int[])` | EXECUTE（SECURITY INVOKER，以 q01_web 自己的權限執行） | 修改、取代函數 |
| `shop`、`graph`、`norm` | 可連線（PUBLIC 預設，課程資料庫不動），但沒有任何表的權限 | 全部 |

**被打穿時的上限**：能讀商品、訂單與顧客的編號和姓名；能亂改庫存和瀏覽數、塞假訂單。不能讀顧客 email 等個資、不能改價格、不能刪改既有訂單、不能 DROP、不能改 `place_order()`，碰不到課程資料庫，也讀不到伺服器檔案。

D37 之後網站和核心實驗共用 public，所以被打穿時**能動到實驗用的 `view_count` 和庫存**。這是共用資料的代價；正式數據不受影響，因為壓測前網站一定停止，`run_cell.py` 也只看每一輪的增量。

## 驗證方式

- **登入**：本機 socket 是 peer 驗證，作業系統帳號必須和資料庫帳號同名，所以 `q01_web` 走 TCP `127.0.0.1` 加 scram-sha-256 密碼。
- **密碼**：`setup_web_role.sh` 隨機產生，存在 `~/.pgpass`（權限 600），**不進專案、不進 git**。psql 和 asyncpg 都會自動讀這個檔。
- **傳遞**：密碼經 stdin 交給 psql，不出現在指令列參數，`ps` 看不到。

## 操作

```bash
bash project/security/setup_web_role.sh       # 建立或更新 q01_web 與授權（可重跑）
bash project/security/verify_web_role.sh      # 31 項驗證：該能做的 11 項、該被拒的 20 項
```

重跑 `project/schema.sql` 後要重跑 `setup_web_role.sh`，因為 `order_requests`、`cart_items`、`view_flush_log` 重建後授權就不見了。

## 驗證結果（2026-11-05，D37 後）

31 項全部符合預期（2026-11-06，D38 加入購物車 6 項；2026-10-24 舊版為 22 項）。驗證腳本每一項都包在 `BEGIN … ROLLBACK` 裡，不會改到資料。

## 限制

- Redis 沒有做權限區隔。課程 Redis 的 default 使用者沒有密碼，只有在停用它時，ACL 才有實際效果，但那會影響課程環境，所以不做。報告中說明。
- 網站的「後台權杖」（D17）是應用層的區隔，和這裡的資料庫權限是兩回事。
