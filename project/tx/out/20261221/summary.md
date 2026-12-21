<!-- 由 tx/summarize.py 產生，來源 tx/out/20261221 -->

<!-- section: meta -->
- 量測開始 2026-12-21T09:58:43+00:00，程式版本 commit cc46ce0（tx/ 有未提交修改），CPU 12 核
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
| +3 ms | `UPDATE products SET stock = stock - 1 WHERE product_id = 2;` |  |
| +4 ms | → UPDATE 1 |  |
| +4 ms |  | 寫訂單（INSERT orders、order_items） |
| +5 ms |  | `UPDATE products SET stock = stock - 1 WHERE product_id = 2;` |
| +1,005 ms |  | （1 秒沒有回應：被擋住） |
| +1,039 ms |  | 〔第三條連線查 pg_stat_activity〕S2 在等 Lock:transactionid，blocked_by = {759841}（S1 的 pid） |
| +1,039 ms | `COMMIT;` |  |
| +1,043 ms | → COMMIT |  |
| +1,043 ms |  | → UPDATE 1 |
| +1,043 ms |  | （這句等了 1,038 ms） |
| +1,043 ms |  | `COMMIT;` |
| +1,045 ms |  | → COMMIT |
| +1,107 ms | 〔結果〕庫存 -1、成立 2 張訂單（賣出 2 件） | |

<!-- section: timeline_B -->
<!-- cols: 0.14 0.43 0.43 -->
| 時間（相對） | S1 | S2 |
|---|---|---|
| +0 ms | `BEGIN;` |  |
| +0 ms | `SELECT stock FROM products WHERE product_id = 2 FOR UPDATE;` |  |
| +1 ms | → 讀到 stock = 1 |  |
| +1 ms |  | `BEGIN;` |
| +1 ms |  | `SELECT stock FROM products WHERE product_id = 2 FOR UPDATE;` |
| +1,002 ms |  | （1 秒沒有回應：被擋住） |
| +1,034 ms |  | 〔第三條連線查 pg_stat_activity〕S2 在等 Lock:transactionid，blocked_by = {759881}（S1 的 pid） |
| +1,034 ms | 寫訂單（INSERT orders、order_items） |  |
| +1,035 ms | `UPDATE products SET stock = stock - 1 WHERE product_id = 2;` |  |
| +1,036 ms | → UPDATE 1 |  |
| +1,036 ms | `COMMIT;` |  |
| +1,038 ms | → COMMIT |  |
| +1,038 ms |  | → 讀到 stock = 0 |
| +1,038 ms |  | （這句等了 1,037 ms） |
| +1,038 ms |  | `ROLLBACK;` |
| +1,093 ms | 〔結果〕庫存 0、成立 1 張訂單（賣出 1 件） | |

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
| +1,034 ms |  | 〔第三條連線查 pg_stat_activity〕S2 在等 Lock:transactionid，blocked_by = {759924}（S1 的 pid） |
| +1,034 ms | 寫訂單（INSERT orders、order_items） |  |
| +1,035 ms | `COMMIT;` |  |
| +1,038 ms | → COMMIT |  |
| +1,038 ms |  | → UPDATE 0 |
| +1,038 ms |  | （這句等了 1,036 ms） |
| +1,038 ms |  | `ROLLBACK;` |
| +1,094 ms | 〔結果〕庫存 0、成立 1 張訂單（賣出 1 件） | |

<!-- section: timeline_D -->
<!-- cols: 0.14 0.43 0.43 -->
| 時間（相對） | S1 | S2 |
|---|---|---|
| +0 ms | `BEGIN ISOLATION LEVEL SERIALIZABLE;` |  |
| +1 ms | `SELECT stock FROM products WHERE product_id = 2;` |  |
| +2 ms | → 讀到 stock = 1 |  |
| +2 ms |  | `BEGIN ISOLATION LEVEL SERIALIZABLE;` |
| +2 ms |  | `SELECT stock FROM products WHERE product_id = 2;` |
| +3 ms |  | → 讀到 stock = 1 |
| +3 ms | 寫訂單（INSERT orders、order_items） |  |
| +5 ms | `UPDATE products SET stock = stock - 1 WHERE product_id = 2;` |  |
| +6 ms | → UPDATE 1 |  |
| +6 ms |  | 寫訂單（INSERT orders、order_items） |
| +8 ms |  | `UPDATE products SET stock = stock - 1 WHERE product_id = 2;` |
| +1,008 ms |  | （1 秒沒有回應：被擋住） |
| +1,042 ms |  | 〔第三條連線查 pg_stat_activity〕S2 在等 Lock:transactionid，blocked_by = {759949}（S1 的 pid） |
| +1,042 ms | `COMMIT;` |  |
| +1,045 ms | → COMMIT |  |
| +1,045 ms |  | → ERROR:  could not serialize access due to concurrent update |
| +1,045 ms |  | （這句等了 1,037 ms） |
| +1,045 ms |  | `ROLLBACK;` |
| +1,046 ms |  | `BEGIN ISOLATION LEVEL SERIALIZABLE;` |
| +1,046 ms |  | `SELECT stock FROM products WHERE product_id = 2;` |
| +1,046 ms |  | → 讀到 stock = 0 |
| +1,046 ms |  | `ROLLBACK;` |
| +1,102 ms | 〔結果〕庫存 0、成立 1 張訂單（賣出 1 件） | |

<!-- section: oversell -->
<!-- cols: 0.2 0.16 0.16 0.12 0.18 0.18 -->
| 寫法 | 每回合成立訂單 | 每回合最後庫存 | 正確回合 | 序列化失敗／回合（重試） | 全部完成 ms，中位數（範圍） |
|---|---|---|---|---|---|
| nolock（拿掉 FOR UPDATE）（500 人搶 100 件） | 500、500、500、500、500 | -400、-400、-400、-400、-400 | 0/5 | 0（0–0） | 4,065（3,650–6,130） |
| 修法一 FOR UPDATE（500 人搶 100 件） | 100、100、100、100、100 | 0、0、0、0、0 | 5/5 | 0（0–0） | 497（470–1,321） |
| 修法二 原子 UPDATE（500 人搶 100 件） | 100、100、100、100、100 | 0、0、0、0、0 | 5/5 | 0（0–0） | 232（193–393） |
| 修法三 SERIALIZABLE（500 人搶 100 件） | 100、100、100、100、100 | 0、0、0、0、0 | 5/5 | 12,761（9,078–13,751）；其他錯誤共 182 人 | 9,477（7,917–10,492） |

修法三 SERIALIZABLE 的其他錯誤（不重試，全部回合合計 182 人）：`53200 not enough elements in RWConflictPool to record a read/write conflict（HINT: You might need to run fewer transactions at a time or increase max_connections.）`

<!-- section: cost -->
<!-- cols: 0.17 0.17 0.11 0.11 0.11 0.11 0.11 0.11 -->
| 情境／寫法 | 吞吐 tps，中位數（範圍） | 相對 nolock | 相對 FOR UPDATE | 失敗率 | 重試過的交易 | p95 ms | 鎖等待占比 |
|---|---|---|---|---|---|---|---|
| hot80 c50：nolock | 218（211–237） | 100% | 13% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 1,000（999–1,020） | 49%（45%–56%） |
| hot80 c50：FOR UPDATE | 1,704（1,695–1,719） | 783% | 100% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 172（170–172） | 90%（89%–91%） |
| hot80 c50：原子 UPDATE | 1,548（566–1,571） | 711% | 91% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 175（175–490） | 66%（65%–80%） |
| hot80 c50：SERIALIZABLE | 711（417–729） | 327% | 42% | 45.5%（45.2%–60.7%） | 86.4%（86.2%–91.9%） | 56（56–59） | 1%（1%–2%） |
| hot80 c200：nolock | 102（98–106） | 100% | 8% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 8,487（8,404–8,561） | 59%（58%–59%） |
| hot80 c200：FOR UPDATE | 1,333（534–1,344） | 1308% | 100% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 873（866–2,183） | 91%（82%–91%） |
| hot80 c200：原子 UPDATE | 1,026（464–1,037） | 1007% | 77% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 1,116（1,110–2,428） | 52%（50%–65%） |
| hot80 c200：SERIALIZABLE | 126（120–130） | 124% | 9% | 64.1%（64.0%–68.6%） | 86.6%（86.5%–89.1%） | 430（419–451） | 0%（0%–0%） |
| uniform c200：nolock | 4,926（4,862–4,997） | 100% | 49% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 128（127–129） | 3%（3%–4%） |
| uniform c200：FOR UPDATE | 10,085（9,968–10,265） | 205% | 100% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 51（50–51） | 38%（38%–38%） |
| uniform c200：原子 UPDATE | 11,834（11,400–11,864） | 240% | 117% | 0.0%（0.0%–0.0%） | 0.0%（0.0%–0.0%） | 42（42–43） | 37%（35%–37%） |
| uniform c200：SERIALIZABLE | 1,566（1,538–1,580） | 32% | 16% | 14.8%（13.6%–17.2%） | 36.4%（35.7%–36.6%） | 336（330–337） | 0%（0%–0%） |

<!-- section: cost_rounds -->
<!-- cols: 0.06 0.16 0.09 0.09 0.09 0.09 0.42 -->
| 輪 | 情境／寫法 | tps | 失敗率 | p95 ms | 量測端 CPU | 前三名等待事件（取樣占比） |
|---|---|---|---|---|---|---|
| 1 | hot80 c50 nolock | 211 | 0.0% | 999.99 | 0.01 | Lock:transactionid 45%；LWLock:MultiXactMemberSLRU 30%；LWLock:BufferContent 11% |
| 2 | hot80 c50 nolock | 237 | 0.0% | 999.36 | 0.01 | Lock:transactionid 56%；LWLock:MultiXactMemberSLRU 20%；LWLock:BufferContent 9% |
| 3 | hot80 c50 nolock | 218 | 0.0% | 1020.23 | 0.01 | Lock:transactionid 49%；LWLock:MultiXactMemberSLRU 28%；LWLock:BufferContent 11% |
| 1 | hot80 c50 FOR UPDATE | 1,719 | 0.0% | 171.57 | 0.07 | Lock:tuple 74%；Lock:transactionid 15%；LWLock:LockManager 6% |
| 2 | hot80 c50 FOR UPDATE | 1,695 | 0.0% | 172.35 | 0.07 | Lock:tuple 78%；Lock:transactionid 13%；LWLock:LockManager 4% |
| 3 | hot80 c50 FOR UPDATE | 1,704 | 0.0% | 169.92 | 0.07 | Lock:tuple 78%；Lock:transactionid 13%；LWLock:LockManager 4% |
| 1 | hot80 c50 原子 UPDATE | 1,571 | 0.0% | 175.25 | 0.06 | Lock:transactionid 62%；LWLock:LockManager 29%；Lock:tuple 3% |
| 2 | hot80 c50 原子 UPDATE | 566 | 0.0% | 489.79 | 0.03 | Lock:transactionid 77%；LWLock:LockManager 15%；Lock:tuple 3% |
| 3 | hot80 c50 原子 UPDATE | 1,548 | 0.0% | 174.86 | 0.06 | Lock:transactionid 62%；LWLock:LockManager 29%；Lock:tuple 3% |
| 1 | hot80 c50 SERIALIZABLE | 711 | 45.5% | 56.29 | 0.44 | LWLock:BufferContent 50%；LWLock:SerializableFinishedList 19%；LWLock:SerializableXactHash 4% |
| 2 | hot80 c50 SERIALIZABLE | 417 | 60.7% | 59.1 | 0.41 | LWLock:BufferContent 49%；LWLock:SerializableFinishedList 12%；LWLock:MultiXactMemberSLRU 8% |
| 3 | hot80 c50 SERIALIZABLE | 729 | 45.2% | 55.72 | 0.45 | LWLock:BufferContent 53%；LWLock:SerializableFinishedList 16%；LWLock:MultiXactOffsetSLRU 4% |
| 1 | hot80 c200 nolock | 102 | 0.0% | 8403.67 | 0.01 | Lock:transactionid 59%；LWLock:BufferContent 27%；LWLock:LockManager 6% |
| 2 | hot80 c200 nolock | 98 | 0.0% | 8561.06 | 0.01 | Lock:transactionid 59%；LWLock:BufferContent 28%；LWLock:LockManager 5% |
| 3 | hot80 c200 nolock | 106 | 0.0% | 8487.12 | 0.01 | Lock:transactionid 58%；LWLock:BufferContent 29%；LWLock:MultiXactMemberSLRU 5% |
| 1 | hot80 c200 FOR UPDATE | 1,333 | 0.0% | 865.62 | 0.06 | Lock:tuple 84%；LWLock:LockManager 7%；Lock:transactionid 7% |
| 2 | hot80 c200 FOR UPDATE | 534 | 0.0% | 2183.08 | 0.03 | Lock:tuple 66%；Lock:transactionid 17%；LWLock:LockManager 16% |
| 3 | hot80 c200 FOR UPDATE | 1,344 | 0.0% | 872.76 | 0.07 | Lock:tuple 85%；LWLock:LockManager 7%；Lock:transactionid 6% |
| 1 | hot80 c200 原子 UPDATE | 1,026 | 0.0% | 1115.93 | 0.05 | Lock:transactionid 48%；LWLock:LockManager 48%；Lock:tuple 2% |
| 2 | hot80 c200 原子 UPDATE | 464 | 0.0% | 2428.04 | 0.02 | Lock:transactionid 63%；LWLock:LockManager 34%；Lock:tuple 2% |
| 3 | hot80 c200 原子 UPDATE | 1,037 | 0.0% | 1110.08 | 0.05 | Lock:transactionid 50%；LWLock:LockManager 46%；Lock:tuple 2% |
| 1 | hot80 c200 SERIALIZABLE | 120 | 64.1% | 430.32 | 0.16 | LWLock:BufferContent 76%；LWLock:MultiXactMemberSLRU 11%；LWLock:SerializableFinishedList 5% |
| 2 | hot80 c200 SERIALIZABLE | 126 | 68.6% | 451.46 | 0.19 | LWLock:BufferContent 74%；LWLock:MultiXactMemberSLRU 13%；LWLock:SerializableFinishedList 5% |
| 3 | hot80 c200 SERIALIZABLE | 130 | 64.0% | 418.72 | 0.17 | LWLock:BufferContent 77%；LWLock:MultiXactMemberSLRU 10%；LWLock:SerializableFinishedList 5% |
| 1 | uniform c200 nolock | 4,862 | 0.0% | 128.14 | 0.21 | LWLock:BufferContent 28%；LWLock:MultiXactOffsetSLRU 27%；LWLock:MultiXactMemberSLRU 15% |
| 2 | uniform c200 nolock | 4,997 | 0.0% | 126.8 | 0.21 | LWLock:BufferContent 28%；LWLock:MultiXactOffsetSLRU 26%；LWLock:MultiXactMemberSLRU 16% |
| 3 | uniform c200 nolock | 4,926 | 0.0% | 128.57 | 0.21 | LWLock:MultiXactOffsetSLRU 31%；LWLock:BufferContent 29%；LWLock:MultiXactOffsetBuffer 14% |
| 1 | uniform c200 FOR UPDATE | 10,265 | 0.0% | 49.58 | 0.34 | LWLock:WALWrite 35%；Lock:transactionid 30%；LWLock:BufferContent 14% |
| 2 | uniform c200 FOR UPDATE | 9,968 | 0.0% | 50.92 | 0.35 | LWLock:WALWrite 35%；Lock:transactionid 30%；LWLock:BufferContent 14% |
| 3 | uniform c200 FOR UPDATE | 10,085 | 0.0% | 50.74 | 0.32 | LWLock:WALWrite 35%；Lock:transactionid 30%；LWLock:BufferContent 15% |
| 1 | uniform c200 原子 UPDATE | 11,400 | 0.0% | 42.77 | 0.37 | LWLock:WALWrite 35%；Lock:transactionid 30%；LWLock:BufferContent 14% |
| 2 | uniform c200 原子 UPDATE | 11,834 | 0.0% | 42.34 | 0.37 | LWLock:WALWrite 34%；Lock:transactionid 31%；LWLock:BufferContent 15% |
| 3 | uniform c200 原子 UPDATE | 11,864 | 0.0% | 41.98 | 0.36 | LWLock:WALWrite 34%；Lock:transactionid 31%；LWLock:BufferContent 15% |
| 1 | uniform c200 SERIALIZABLE | 1,538 | 17.2% | 336.32 | 0.18 | LWLock:BufferContent 78%；LWLock:SerializableFinishedList 16%；LWLock:PredicateLockManager 2% |
| 2 | uniform c200 SERIALIZABLE | 1,566 | 13.6% | 337.39 | 0.18 | LWLock:BufferContent 78%；LWLock:SerializableFinishedList 16%；LWLock:PredicateLockManager 2% |
| 3 | uniform c200 SERIALIZABLE | 1,580 | 14.8% | 329.73 | 0.18 | LWLock:BufferContent 80%；LWLock:SerializableFinishedList 15%；LWLock:PredicateLockManager 1% |

<!-- section: errors -->
<!-- cols: 0.2 0.14 0.14 0.14 0.38 -->
| 情境／寫法 | 重試 10 次仍序列化失敗 | 重試 10 次仍死結 | 其他錯誤（不重試） | 其他錯誤的訊息（全部輪次合計） |
|---|---|---|---|---|
| hot80 c50 SERIALIZABLE | 55,176 | 0 | 54 | XX000 new multixact has more than one updating member（54） |
| hot80 c200 SERIALIZABLE | 21,653 | 0 | 4 | XX000 new multixact has more than one updating member（4） |
| uniform c200 SERIALIZABLE | 312 | 0 | 24,922 | 53200 not enough elements in RWConflictPool to record a read/write conflict（24922） |

<!-- section: crosscheck -->
<!-- cols: 0.24 0.2 0.2 0.12 0.24 -->
| 情境／寫法 | python 量測端 tps（中位數） | pgbench tps | 差異 | pgbench 是否跑完 |
|---|---|---|---|---|
| hot80 c50 nolock（第 1 輪） | 218 | 214 | -2% | 跑完 |
| hot80 c50 FOR UPDATE（第 1 輪） | 1,704 | 1,705 | +0% | 跑完 |
| hot80 c50 原子 UPDATE（第 1 輪） | 1,548 | 1,302 | -16% | 跑完 |
| hot80 c50 SERIALIZABLE（第 1 輪） | 711 | 799 | — | 中止：new multixact has more than one updating member |
| hot80 c200 nolock（第 1 輪） | 102 | 105 | +3% | 跑完 |
| hot80 c200 FOR UPDATE（第 1 輪） | 1,333 | 864 | -35% | 跑完 |
| hot80 c200 原子 UPDATE（第 1 輪） | 1,026 | 976 | -5% | 跑完 |
| hot80 c200 SERIALIZABLE（第 1 輪） | 126 | 129 | +3% | 跑完 |
| uniform c200 nolock（第 1 輪） | 4,926 | 4,845 | -2% | 跑完 |
| uniform c200 FOR UPDATE（第 1 輪） | 10,085 | 10,898 | +8% | 跑完 |
| uniform c200 原子 UPDATE（第 1 輪） | 11,834 | 12,175 | +3% | 跑完 |
| uniform c200 SERIALIZABLE（第 1 輪） | 1,566 | 2,394 | — | 中止：new multixact has more than one updating member |
