<!-- 由 tx/summarize.py 產生，來源 tx/out/_smoke_20261220 -->

<!-- section: meta -->
- 量測開始 2026-12-20T05:58:38+00:00，程式版本 commit c9b604d（tx/ 有未提交修改），CPU 12 核
- PostgreSQL 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1)：max_connections 500、shared_buffers 16384（8 kB 頁）、max_pred_locks_per_transaction 64、synchronous_commit on
- 代價量測：hot80:50、uniform:200；每格四種寫法 × 1 輪 × 5 秒，暖機 2 秒；重試上限 10 次；量測端 python（4 個行程）；庫存 100,000,000

<!-- section: timeline_A -->
<!-- cols: 0.14 0.43 0.43 -->
| 時間（相對） | S1 | S2 |
|---|---|---|
| +0 ms | `BEGIN;` |  |
| +0 ms | `SELECT stock FROM products WHERE product_id = 2;` |  |
| +1 ms | → 讀到 stock = 1 |  |
| +1 ms |  | `BEGIN;` |
| +1 ms |  | `SELECT stock FROM products WHERE product_id = 2;` |
| +2 ms |  | → 讀到 stock = 1 |
| +2 ms | 寫訂單（INSERT orders、order_items） |  |
| +3 ms | `UPDATE products SET stock = stock - 1 WHERE product_id = 2;` |  |
| +4 ms | → UPDATE 1 |  |
| +4 ms |  | 寫訂單（INSERT orders、order_items） |
| +5 ms |  | `UPDATE products SET stock = stock - 1 WHERE product_id = 2;` |
| +1,005 ms |  | （1 秒沒有回應：被擋住） |
| +1,037 ms |  | 〔第三條連線查 pg_stat_activity〕S2 在等 Lock:transactionid，blocked_by = {58222}（S1 的 pid） |
| +1,037 ms | `COMMIT;` |  |
| +1,040 ms | → COMMIT |  |
| +1,041 ms |  | → UPDATE 1 |
| +1,041 ms |  | （這句等了 1,036 ms） |
| +1,041 ms |  | `COMMIT;` |
| +1,043 ms |  | → COMMIT |
| +1,097 ms | 〔結果〕庫存 -1、成立 2 張訂單（賣出 2 件） | |

<!-- section: timeline_B -->
<!-- cols: 0.14 0.43 0.43 -->
| 時間（相對） | S1 | S2 |
|---|---|---|
| +0 ms | `BEGIN;` |  |
| +1 ms | `SELECT stock FROM products WHERE product_id = 2 FOR UPDATE;` |  |
| +2 ms | → 讀到 stock = 1 |  |
| +2 ms |  | `BEGIN;` |
| +2 ms |  | `SELECT stock FROM products WHERE product_id = 2 FOR UPDATE;` |
| +1,002 ms |  | （1 秒沒有回應：被擋住） |
| +1,034 ms |  | 〔第三條連線查 pg_stat_activity〕S2 在等 Lock:transactionid，blocked_by = {58247}（S1 的 pid） |
| +1,034 ms | 寫訂單（INSERT orders、order_items） |  |
| +1,035 ms | `UPDATE products SET stock = stock - 1 WHERE product_id = 2;` |  |
| +1,036 ms | → UPDATE 1 |  |
| +1,036 ms | `COMMIT;` |  |
| +1,038 ms | → COMMIT |  |
| +1,038 ms |  | → 讀到 stock = 0 |
| +1,038 ms |  | （這句等了 1,036 ms） |
| +1,038 ms |  | `ROLLBACK;` |
| +1,091 ms | 〔結果〕庫存 0、成立 1 張訂單（賣出 1 件） | |

<!-- section: timeline_C -->
<!-- cols: 0.14 0.43 0.43 -->
| 時間（相對） | S1 | S2 |
|---|---|---|
| +0 ms | `BEGIN;` |  |
| +0 ms | `UPDATE products SET stock = stock - 1 WHERE product_id = 2 AND stock >= 1;` |  |
| +1 ms | → UPDATE 1 |  |
| +1 ms |  | `BEGIN;` |
| +2 ms |  | `UPDATE products SET stock = stock - 1 WHERE product_id = 2 AND stock >= 1;` |
| +1,002 ms |  | （1 秒沒有回應：被擋住） |
| +1,034 ms |  | 〔第三條連線查 pg_stat_activity〕S2 在等 Lock:transactionid，blocked_by = {58266}（S1 的 pid） |
| +1,034 ms | 寫訂單（INSERT orders、order_items） |  |
| +1,036 ms | `COMMIT;` |  |
| +1,039 ms | → COMMIT |  |
| +1,039 ms |  | → UPDATE 0 |
| +1,039 ms |  | （這句等了 1,037 ms） |
| +1,039 ms |  | `ROLLBACK;` |
| +1,094 ms | 〔結果〕庫存 0、成立 1 張訂單（賣出 1 件） | |

<!-- section: timeline_D -->
<!-- cols: 0.14 0.43 0.43 -->
| 時間（相對） | S1 | S2 |
|---|---|---|
| +0 ms | `BEGIN ISOLATION LEVEL SERIALIZABLE;` |  |
| +0 ms | `SELECT stock FROM products WHERE product_id = 2;` |  |
| +1 ms | → 讀到 stock = 1 |  |
| +1 ms |  | `BEGIN ISOLATION LEVEL SERIALIZABLE;` |
| +1 ms |  | `SELECT stock FROM products WHERE product_id = 2;` |
| +2 ms |  | → 讀到 stock = 1 |
| +2 ms | 寫訂單（INSERT orders、order_items） |  |
| +3 ms | `UPDATE products SET stock = stock - 1 WHERE product_id = 2;` |  |
| +3 ms | → UPDATE 1 |  |
| +4 ms |  | 寫訂單（INSERT orders、order_items） |
| +5 ms |  | `UPDATE products SET stock = stock - 1 WHERE product_id = 2;` |
| +1,005 ms |  | （1 秒沒有回應：被擋住） |
| +1,036 ms |  | 〔第三條連線查 pg_stat_activity〕S2 在等 Lock:transactionid，blocked_by = {58292}（S1 的 pid） |
| +1,036 ms | `COMMIT;` |  |
| +1,039 ms | → COMMIT |  |
| +1,039 ms |  | → ERROR:  could not serialize access due to concurrent update |
| +1,039 ms |  | （這句等了 1,034 ms） |
| +1,039 ms |  | `ROLLBACK;` |
| +1,040 ms |  | `BEGIN ISOLATION LEVEL SERIALIZABLE;` |
| +1,040 ms |  | `SELECT stock FROM products WHERE product_id = 2;` |
| +1,040 ms |  | → 讀到 stock = 0 |
| +1,040 ms |  | `ROLLBACK;` |
| +1,094 ms | 〔結果〕庫存 0、成立 1 張訂單（賣出 1 件） | |

<!-- section: oversell -->
<!-- cols: 0.2 0.16 0.16 0.12 0.18 0.18 -->
| 寫法 | 每回合成立訂單 | 每回合最後庫存 | 正確回合 | 序列化失敗／回合（重試） | 全部完成 ms，中位數（範圍） |
|---|---|---|---|---|---|
| nolock（拿掉 FOR UPDATE）（500 人搶 100 件） | 500 | -400 | 0/1 | 0 | 6,161 |
| 修法一 FOR UPDATE（500 人搶 100 件） | 100 | 0 | 1/1 | 0 | 1,298 |
| 修法二 原子 UPDATE（500 人搶 100 件） | 100 | 0 | 1/1 | 0 | 379 |
| 修法三 SERIALIZABLE（500 人搶 100 件） | 100 | 0 | 1/1 | 10,539；其他錯誤共 98 人 | 9,328 |

修法三 SERIALIZABLE 的其他錯誤（不重試，全部回合合計 98 人）：`53200 not enough elements in RWConflictPool to record a read/write conflict（HINT: You might need to run fewer transactions at a time or increase max_connections.）`

<!-- section: cost -->
<!-- cols: 0.17 0.17 0.11 0.11 0.11 0.11 0.11 0.11 -->
| 情境／寫法 | 吞吐 tps，中位數（範圍） | 相對 nolock | 相對 FOR UPDATE | 失敗率 | 重試過的交易 | p95 ms | 鎖等待占比 |
|---|---|---|---|---|---|---|---|
| hot80 c50：nolock | 539 | 100% | 32% | 0.0% | 0.0% | 446 | 52% |
| hot80 c50：FOR UPDATE | 1,699 | 315% | 100% | 0.0% | 0.0% | 170 | 93% |
| hot80 c50：原子 UPDATE | 1,510 | 280% | 89% | 0.0% | 0.0% | 179 | 63% |
| hot80 c50：SERIALIZABLE | 808 | 150% | 48% | 43.7% | 86.2% | 53 | 1% |
| uniform c200：nolock | 6,805 | 100% | 80% | 0.0% | 0.0% | 85 | 4% |
| uniform c200：FOR UPDATE | 8,541 | 126% | 100% | 0.0% | 0.0% | 65 | 42% |
| uniform c200：原子 UPDATE | 10,089 | 148% | 118% | 0.0% | 0.0% | 53 | 38% |
| uniform c200：SERIALIZABLE | 1,397 | 21% | 16% | 25.1% | 32.2% | 343 | 0% |

<!-- section: cost_rounds -->
<!-- cols: 0.06 0.16 0.09 0.09 0.09 0.09 0.42 -->
| 輪 | 情境／寫法 | tps | 失敗率 | p95 ms | 量測端 CPU | 前三名等待事件（取樣占比） |
|---|---|---|---|---|---|---|
| 1 | hot80 c50 nolock | 539 | 0.0% | 445.59 | 0.03 | Lock:transactionid 52%；LWLock:BufferContent 17%；LWLock:MultiXactMemberSLRU 16% |
| 1 | hot80 c50 FOR UPDATE | 1,699 | 0.0% | 169.78 | 0.07 | Lock:tuple 79%；Lock:transactionid 14%；LWLock:LockManager 3% |
| 1 | hot80 c50 原子 UPDATE | 1,510 | 0.0% | 179.39 | 0.06 | Lock:transactionid 58%；LWLock:LockManager 32%；Lock:tuple 5% |
| 1 | hot80 c50 SERIALIZABLE | 808 | 43.7% | 53.06 | 0.46 | LWLock:BufferContent 54%；LWLock:SerializableFinishedList 21%；LWLock:SerializableXactHash 4% |
| 1 | uniform c200 nolock | 6,805 | 0.0% | 85.33 | 0.26 | LWLock:BufferContent 36%；LWLock:MultiXactMemberSLRU 28%；LWLock:MultiXactMemberBuffer 13% |
| 1 | uniform c200 FOR UPDATE | 8,541 | 0.0% | 65.32 | 0.32 | Lock:transactionid 31%；LWLock:BufferContent 25%；LWLock:WALWrite 17% |
| 1 | uniform c200 原子 UPDATE | 10,089 | 0.0% | 52.87 | 0.35 | Lock:transactionid 32%；LWLock:BufferContent 25%；LWLock:WALWrite 19% |
| 1 | uniform c200 SERIALIZABLE | 1,397 | 25.1% | 343.0 | 0.17 | LWLock:BufferContent 73%；LWLock:SerializableFinishedList 18%；LWLock:PredicateLockManager 3% |

<!-- section: errors -->
<!-- cols: 0.2 0.14 0.14 0.14 0.38 -->
| 情境／寫法 | 重試 10 次仍序列化失敗 | 重試 10 次仍死結 | 其他錯誤（不重試） | 其他錯誤的訊息（全部輪次合計） |
|---|---|---|---|---|
| hot80 c50 SERIALIZABLE | 3,130 | 0 | 3 | XX000 new multixact has more than one updating member（3） |
| uniform c200 SERIALIZABLE | 12 | 0 | 2,329 | 53200 not enough elements in RWConflictPool to record a read/write conflict（2329） |

<!-- section: crosscheck -->
<!-- cols: 0.24 0.2 0.2 0.12 0.24 -->
| 情境／寫法 | python 量測端 tps（中位數） | pgbench tps | 差異 | pgbench 是否跑完 |
|---|---|---|---|---|
| hot80 c50 nolock（第 1 輪） | 539 | 399 | -26% | 跑完 |
| hot80 c50 FOR UPDATE（第 1 輪） | 1,699 | 1,677 | -1% | 跑完 |
| hot80 c50 原子 UPDATE（第 1 輪） | 1,510 | 1,532 | +1% | 跑完 |
| hot80 c50 SERIALIZABLE（第 1 輪） | 808 | 910 | — | 中止：new multixact has more than one updating member |
