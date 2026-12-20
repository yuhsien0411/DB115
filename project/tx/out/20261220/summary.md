<!-- 由 tx/summarize.py 產生，來源 tx/out/20261220 -->

<!-- section: meta -->
- 量測開始 2026-12-20T06:26:41+00:00，程式版本 commit c9b604d（tx/ 有未提交修改），CPU 12 核
- PostgreSQL 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1)：max_connections 500、shared_buffers 16384（8 kB 頁）、max_pred_locks_per_transaction 64、synchronous_commit on
- 代價量測：hot80:50、hot80:200、uniform:200；每格四種寫法 × 3 輪 × 30 秒，暖機 10 秒；重試上限 10 次；量測端 python（4 個行程）；庫存 100,000,000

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
| +4 ms | `UPDATE products SET stock = stock - 1 WHERE product_id = 2;` |  |
| +4 ms | → UPDATE 1 |  |
| +4 ms |  | 寫訂單（INSERT orders、order_items） |
| +6 ms |  | `UPDATE products SET stock = stock - 1 WHERE product_id = 2;` |
| +1,006 ms |  | （1 秒沒有回應：被擋住） |
| +1,039 ms |  | 〔第三條連線查 pg_stat_activity〕S2 在等 Lock:transactionid，blocked_by = {68826}（S1 的 pid） |
| +1,039 ms | `COMMIT;` |  |
| +1,043 ms | → COMMIT |  |
| +1,043 ms |  | → UPDATE 1 |
| +1,043 ms |  | （這句等了 1,037 ms） |
| +1,043 ms |  | `COMMIT;` |
| +1,045 ms |  | → COMMIT |
| +1,101 ms | 〔結果〕庫存 -1、成立 2 張訂單（賣出 2 件） | |

<!-- section: timeline_B -->
<!-- cols: 0.14 0.43 0.43 -->
| 時間（相對） | S1 | S2 |
|---|---|---|
| +0 ms | `BEGIN;` |  |
| +0 ms | `SELECT stock FROM products WHERE product_id = 2 FOR UPDATE;` |  |
| +2 ms | → 讀到 stock = 1 |  |
| +2 ms |  | `BEGIN;` |
| +2 ms |  | `SELECT stock FROM products WHERE product_id = 2 FOR UPDATE;` |
| +1,003 ms |  | （1 秒沒有回應：被擋住） |
| +1,035 ms |  | 〔第三條連線查 pg_stat_activity〕S2 在等 Lock:transactionid，blocked_by = {68849}（S1 的 pid） |
| +1,035 ms | 寫訂單（INSERT orders、order_items） |  |
| +1,037 ms | `UPDATE products SET stock = stock - 1 WHERE product_id = 2;` |  |
| +1,037 ms | → UPDATE 1 |  |
| +1,037 ms | `COMMIT;` |  |
| +1,042 ms | → COMMIT |  |
| +1,042 ms |  | → 讀到 stock = 0 |
| +1,042 ms |  | （這句等了 1,039 ms） |
| +1,042 ms |  | `ROLLBACK;` |
| +1,097 ms | 〔結果〕庫存 0、成立 1 張訂單（賣出 1 件） | |

<!-- section: timeline_C -->
<!-- cols: 0.14 0.43 0.43 -->
| 時間（相對） | S1 | S2 |
|---|---|---|
| +0 ms | `BEGIN;` |  |
| +1 ms | `UPDATE products SET stock = stock - 1 WHERE product_id = 2 AND stock >= 1;` |  |
| +2 ms | → UPDATE 1 |  |
| +2 ms |  | `BEGIN;` |
| +2 ms |  | `UPDATE products SET stock = stock - 1 WHERE product_id = 2 AND stock >= 1;` |
| +1,002 ms |  | （1 秒沒有回應：被擋住） |
| +1,033 ms |  | 〔第三條連線查 pg_stat_activity〕S2 在等 Lock:transactionid，blocked_by = {68876}（S1 的 pid） |
| +1,033 ms | 寫訂單（INSERT orders、order_items） |  |
| +1,035 ms | `COMMIT;` |  |
| +1,037 ms | → COMMIT |  |
| +1,037 ms |  | → UPDATE 0 |
| +1,037 ms |  | （這句等了 1,035 ms） |
| +1,037 ms |  | `ROLLBACK;` |
| +1,091 ms | 〔結果〕庫存 0、成立 1 張訂單（賣出 1 件） | |

<!-- section: timeline_D -->
<!-- cols: 0.14 0.43 0.43 -->
| 時間（相對） | S1 | S2 |
|---|---|---|
| +0 ms | `BEGIN ISOLATION LEVEL SERIALIZABLE;` |  |
| +0 ms | `SELECT stock FROM products WHERE product_id = 2;` |  |
| +1 ms | → 讀到 stock = 1 |  |
| +1 ms |  | `BEGIN ISOLATION LEVEL SERIALIZABLE;` |
| +2 ms |  | `SELECT stock FROM products WHERE product_id = 2;` |
| +2 ms |  | → 讀到 stock = 1 |
| +3 ms | 寫訂單（INSERT orders、order_items） |  |
| +4 ms | `UPDATE products SET stock = stock - 1 WHERE product_id = 2;` |  |
| +4 ms | → UPDATE 1 |  |
| +4 ms |  | 寫訂單（INSERT orders、order_items） |
| +6 ms |  | `UPDATE products SET stock = stock - 1 WHERE product_id = 2;` |
| +1,006 ms |  | （1 秒沒有回應：被擋住） |
| +1,038 ms |  | 〔第三條連線查 pg_stat_activity〕S2 在等 Lock:transactionid，blocked_by = {68901}（S1 的 pid） |
| +1,038 ms | `COMMIT;` |  |
| +1,041 ms | → COMMIT |  |
| +1,041 ms |  | → ERROR:  could not serialize access due to concurrent update |
| +1,041 ms |  | （這句等了 1,035 ms） |
| +1,041 ms |  | `ROLLBACK;` |
| +1,042 ms |  | `BEGIN ISOLATION LEVEL SERIALIZABLE;` |
| +1,042 ms |  | `SELECT stock FROM products WHERE product_id = 2;` |
| +1,042 ms |  | → 讀到 stock = 0 |
| +1,042 ms |  | `ROLLBACK;` |
| +1,095 ms | 〔結果〕庫存 0、成立 1 張訂單（賣出 1 件） | |

<!-- section: oversell -->
<!-- cols: 0.2 0.16 0.16 0.12 0.18 0.18 -->
| 寫法 | 每回合成立訂單 | 每回合最後庫存 | 正確回合 | 序列化失敗／回合（重試） | 全部完成 ms，中位數（範圍） |
|---|---|---|---|---|---|
| nolock（拿掉 FOR UPDATE）（500 人搶 100 件） | 500、500、500、500、500 | -400、-400、-400、-400、-400 | 0/5 | 0（0–0） | 4,384（4,026–5,172） |
| 修法一 FOR UPDATE（500 人搶 100 件） | 100、100、100、100、100 | 0、0、0、0、0 | 5/5 | 0（0–0） | 518（482–1,623） |
| 修法二 原子 UPDATE（500 人搶 100 件） | 100、100、100、100、100 | 0、0、0、0、0 | 5/5 | 0（0–0） | 222（192–398） |
| 修法三 SERIALIZABLE（500 人搶 100 件） | 100、100、100、100、100 | 0、0、0、0、0 | 5/5 | 11,271（10,367–14,173）；其他錯誤共 215 人 | 9,609（7,025–10,800） |

修法三 SERIALIZABLE 的其他錯誤（不重試，全部回合合計 215 人）：`53200 not enough elements in RWConflictPool to record a read/write conflict（HINT: You might need to run fewer transactions at a time or increase max_connections.）`

<!-- section: cost -->
<!-- cols: 0.17 0.17 0.11 0.11 0.11 0.11 0.11 0.11 -->
| 情境／寫法 | 吞吐 tps，中位數（範圍） | 相對 nolock | 相對 FOR UPDATE | 失敗率 | 重試過的交易 | p95 ms | 鎖等待占比 |
|---|---|---|---|---|---|---|---|
| hot80 c50：nolock | 223（223–237） | 100% | 13% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 960（941–994） | 50%（47%–51%） |
| hot80 c50：FOR UPDATE | 1,712（1,706–1,728） | 767% | 100% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 172（169–172） | 91%（90%–91%） |
| hot80 c50：原子 UPDATE | 1,561（1,548–1,573） | 699% | 91% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 177（176–177） | 63%（61%–66%） |
| hot80 c50：SERIALIZABLE | 701（632–744） | 314% | 41% | 45.6%（44.4%–46.5%） | 86.0%（85.2%–86.4%） | 56（56–57） | 1%（0%–1%） |
| hot80 c200：nolock | 102（100–104） | 100% | 8% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 8,608（8,483–9,028） | 57%（55%–58%） |
| hot80 c200：FOR UPDATE | 1,346（1,344–1,346） | 1318% | 100% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 872（872–879） | 91%（91%–91%） |
| hot80 c200：原子 UPDATE | 1,022（1,002–1,040） | 1001% | 76% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 1,128（1,119–1,144） | 54%（50%–54%） |
| hot80 c200：SERIALIZABLE | 129（120–134） | 127% | 10% | 63.9%（63.4%–64.8%） | 87.4%（87.1%–88.0%） | 425（425–483） | 0%（0%–1%） |
| uniform c200：nolock | 4,912（4,905–5,122） | 100% | 49% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 128（124–129） | 3%（3%–3%） |
| uniform c200：FOR UPDATE | 10,116（9,929–10,340） | 206% | 100% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 50（49–51） | 38%（37%–38%） |
| uniform c200：原子 UPDATE | 11,676（11,389–11,694） | 238% | 115% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 41（41–43） | 35%（35%–36%） |
| uniform c200：SERIALIZABLE | 1,513（1,510–1,620） | 31% | 15% | 18.7%（11.5%–19.5%） | 35.0%（34.8%–38.0%） | 340（330–344） | 0%（0%–0%） |

<!-- section: cost_rounds -->
<!-- cols: 0.06 0.16 0.09 0.09 0.09 0.09 0.42 -->
| 輪 | 情境／寫法 | tps | 失敗率 | p95 ms | 量測端 CPU | 前三名等待事件（取樣占比） |
|---|---|---|---|---|---|---|
| 1 | hot80 c50 nolock | 223 | 0.0% | 959.72 | 0.02 | Lock:transactionid 51%；LWLock:MultiXactMemberSLRU 28%；LWLock:BufferContent 10% |
| 2 | hot80 c50 nolock | 237 | 0.0% | 941.14 | 0.01 | Lock:transactionid 47%；LWLock:MultiXactMemberSLRU 28%；LWLock:BufferContent 13% |
| 3 | hot80 c50 nolock | 223 | 0.0% | 994.44 | 0.01 | Lock:transactionid 50%；LWLock:MultiXactMemberSLRU 27%；LWLock:BufferContent 11% |
| 1 | hot80 c50 FOR UPDATE | 1,728 | 0.0% | 168.77 | 0.07 | Lock:tuple 76%；Lock:transactionid 15%；LWLock:LockManager 3% |
| 2 | hot80 c50 FOR UPDATE | 1,712 | 0.0% | 172.27 | 0.07 | Lock:tuple 78%；Lock:transactionid 12%；LWLock:LockManager 4% |
| 3 | hot80 c50 FOR UPDATE | 1,706 | 0.0% | 172.41 | 0.07 | Lock:tuple 78%；Lock:transactionid 13%；LWLock:LockManager 4% |
| 1 | hot80 c50 原子 UPDATE | 1,573 | 0.0% | 177.04 | 0.07 | Lock:transactionid 57%；LWLock:LockManager 34%；Lock:tuple 3% |
| 2 | hot80 c50 原子 UPDATE | 1,561 | 0.0% | 175.84 | 0.06 | Lock:transactionid 59%；LWLock:LockManager 32%；Lock:tuple 3% |
| 3 | hot80 c50 原子 UPDATE | 1,548 | 0.0% | 176.89 | 0.07 | Lock:transactionid 63%；LWLock:LockManager 29%；Lock:tuple 3% |
| 1 | hot80 c50 SERIALIZABLE | 744 | 44.4% | 56.04 | 0.46 | LWLock:BufferContent 54%；LWLock:SerializableFinishedList 16%；LWLock:SerializableXactHash 3% |
| 2 | hot80 c50 SERIALIZABLE | 632 | 46.5% | 57.09 | 0.4 | LWLock:BufferContent 52%；LWLock:SerializableFinishedList 13%；LWLock:MultiXactMemberSLRU 8% |
| 3 | hot80 c50 SERIALIZABLE | 701 | 45.6% | 55.64 | 0.44 | LWLock:BufferContent 53%；LWLock:SerializableFinishedList 16%；LWLock:MultiXactMemberSLRU 5% |
| 1 | hot80 c200 nolock | 104 | 0.0% | 8483.35 | 0.01 | Lock:transactionid 57%；LWLock:BufferContent 30%；LWLock:MultiXactMemberSLRU 5% |
| 2 | hot80 c200 nolock | 100 | 0.0% | 8608.01 | 0.01 | Lock:transactionid 58%；LWLock:BufferContent 28%；LWLock:LockManager 6% |
| 3 | hot80 c200 nolock | 102 | 0.0% | 9027.92 | 0.01 | Lock:transactionid 55%；LWLock:BufferContent 30%；LWLock:LockManager 7% |
| 1 | hot80 c200 FOR UPDATE | 1,346 | 0.0% | 871.84 | 0.06 | Lock:tuple 85%；LWLock:LockManager 7%；Lock:transactionid 6% |
| 2 | hot80 c200 FOR UPDATE | 1,346 | 0.0% | 879.21 | 0.06 | Lock:tuple 84%；LWLock:LockManager 7%；Lock:transactionid 6% |
| 3 | hot80 c200 FOR UPDATE | 1,344 | 0.0% | 871.7 | 0.07 | Lock:tuple 85%；LWLock:LockManager 7%；Lock:transactionid 7% |
| 1 | hot80 c200 原子 UPDATE | 1,022 | 0.0% | 1118.85 | 0.05 | Lock:transactionid 52%；LWLock:LockManager 44%；Lock:tuple 2% |
| 2 | hot80 c200 原子 UPDATE | 1,002 | 0.0% | 1144.2 | 0.05 | Lock:transactionid 48%；LWLock:LockManager 48%；Lock:tuple 2% |
| 3 | hot80 c200 原子 UPDATE | 1,040 | 0.0% | 1127.71 | 0.05 | Lock:transactionid 52%；LWLock:LockManager 44%；Lock:tuple 2% |
| 1 | hot80 c200 SERIALIZABLE | 120 | 64.8% | 482.97 | 0.16 | LWLock:BufferContent 78%；LWLock:MultiXactMemberSLRU 11%；LWLock:SerializableFinishedList 4% |
| 2 | hot80 c200 SERIALIZABLE | 134 | 63.9% | 425.2 | 0.17 | LWLock:BufferContent 76%；LWLock:MultiXactMemberSLRU 11%；LWLock:SerializableFinishedList 6% |
| 3 | hot80 c200 SERIALIZABLE | 129 | 63.4% | 425.12 | 0.17 | LWLock:BufferContent 78%；LWLock:MultiXactMemberSLRU 9%；LWLock:SerializableFinishedList 5% |
| 1 | uniform c200 nolock | 4,905 | 0.0% | 128.35 | 0.21 | LWLock:MultiXactOffsetSLRU 31%；LWLock:BufferContent 28%；LWLock:MultiXactOffsetBuffer 13% |
| 2 | uniform c200 nolock | 4,912 | 0.0% | 129.48 | 0.21 | LWLock:MultiXactOffsetSLRU 30%；LWLock:BufferContent 29%；LWLock:MultiXactOffsetBuffer 13% |
| 3 | uniform c200 nolock | 5,122 | 0.0% | 123.62 | 0.22 | LWLock:BufferContent 29%；LWLock:MultiXactOffsetSLRU 27%；LWLock:MultiXactMemberSLRU 13% |
| 1 | uniform c200 FOR UPDATE | 10,340 | 0.0% | 49.48 | 0.35 | LWLock:WALWrite 35%；Lock:transactionid 30%；LWLock:BufferContent 15% |
| 2 | uniform c200 FOR UPDATE | 10,116 | 0.0% | 50.46 | 0.35 | LWLock:WALWrite 35%；Lock:transactionid 31%；LWLock:BufferContent 14% |
| 3 | uniform c200 FOR UPDATE | 9,929 | 0.0% | 50.81 | 0.34 | LWLock:WALWrite 37%；Lock:transactionid 30%；LWLock:BufferContent 13% |
| 1 | uniform c200 原子 UPDATE | 11,676 | 0.0% | 41.3 | 0.4 | LWLock:WALWrite 36%；Lock:transactionid 30%；LWLock:BufferContent 14% |
| 2 | uniform c200 原子 UPDATE | 11,694 | 0.0% | 40.59 | 0.39 | LWLock:WALWrite 37%；Lock:transactionid 30%；LWLock:BufferContent 13% |
| 3 | uniform c200 原子 UPDATE | 11,389 | 0.0% | 42.77 | 0.38 | LWLock:WALWrite 34%；Lock:transactionid 30%；LWLock:BufferContent 15% |
| 1 | uniform c200 SERIALIZABLE | 1,620 | 11.5% | 329.74 | 0.18 | LWLock:BufferContent 75%；LWLock:SerializableFinishedList 18%；LWLock:PredicateLockManager 2% |
| 2 | uniform c200 SERIALIZABLE | 1,513 | 18.7% | 344.23 | 0.17 | LWLock:BufferContent 78%；LWLock:SerializableFinishedList 15%；LWLock:PredicateLockManager 2% |
| 3 | uniform c200 SERIALIZABLE | 1,510 | 19.5% | 339.94 | 0.18 | LWLock:BufferContent 79%；LWLock:SerializableFinishedList 15%；LWLock:PredicateLockManager 2% |

<!-- section: errors -->
<!-- cols: 0.2 0.14 0.14 0.14 0.38 -->
| 情境／寫法 | 重試 10 次仍序列化失敗 | 重試 10 次仍死結 | 其他錯誤（不重試） | 其他錯誤的訊息（全部輪次合計） |
|---|---|---|---|---|
| hot80 c50 SERIALIZABLE | 51,894 | 0 | 50 | XX000 new multixact has more than one updating member（50） |
| hot80 c200 SERIALIZABLE | 20,483 | 0 | 9 | XX000 new multixact has more than one updating member（9） |
| uniform c200 SERIALIZABLE | 316 | 0 | 27,386 | 53200 not enough elements in RWConflictPool to record a read/write conflict（27386） |

<!-- section: crosscheck -->
<!-- cols: 0.24 0.2 0.2 0.12 0.24 -->
| 情境／寫法 | python 量測端 tps（中位數） | pgbench tps | 差異 | pgbench 是否跑完 |
|---|---|---|---|---|
| hot80 c50 nolock（第 1 輪） | 223 | 232 | +4% | 跑完 |
| hot80 c50 FOR UPDATE（第 1 輪） | 1,712 | 1,706 | -0% | 跑完 |
| hot80 c50 原子 UPDATE（第 1 輪） | 1,561 | 866 | -45% | 跑完 |
| hot80 c50 SERIALIZABLE（第 1 輪） | 701 | 560 | — | 中止：new multixact has more than one updating member |
| hot80 c200 nolock（第 1 輪） | 102 | 102 | -0% | 跑完 |
| hot80 c200 FOR UPDATE（第 1 輪） | 1,346 | 531 | -61% | 跑完 |
| hot80 c200 原子 UPDATE（第 1 輪） | 1,022 | 471 | -54% | 跑完 |
| hot80 c200 SERIALIZABLE（第 1 輪） | 129 | 132 | — | 中止：new multixact has more than one updating member |
| uniform c200 nolock（第 1 輪） | 4,912 | 4,471 | -9% | 跑完 |
| uniform c200 FOR UPDATE（第 1 輪） | 10,116 | 10,089 | -0% | 跑完 |
| uniform c200 原子 UPDATE（第 1 輪） | 11,676 | 11,555 | -1% | 跑完 |
| uniform c200 SERIALIZABLE（第 1 輪） | 1,513 | 2,372 | — | 中止：not enough elements in RWConflictPool to record a read/write |
