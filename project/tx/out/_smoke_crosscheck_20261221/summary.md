# pgbench 對照交錯重跑：tx/out/_smoke_crosscheck_20261221

量測時段（台灣時間）：2026-12-21 00:15–00:16:05；1 輪，每輪兩種工具各跑一次（奇數輪 python 先、偶數輪 pgbench 先）。對照組：hot80 c50 FOR UPDATE（正式批次兩邊只差 0.4%）。

## 1. 吞吐（tps）並排

| 情境／寫法 | python r1 | pgbench r1 | python 中位數 | pgbench 中位數 | 差異 | 正式批次 python 中位數 | 正式批次 pgbench | 當初差異 |
|---|---|---|---|---|---|---|---|---|
| hot80 c50 FOR UPDATE（對照組） | 1,692 | 1,694 | 1,692 | 1,694 | +0% | 1,712 | 1,706 | -0% |
| hot80 c50 原子 UPDATE | 1,524 | 1,530 | 1,524 | 1,530 | +0% | 1,561 | 866 | -45% |
| hot80 c200 FOR UPDATE | 1,325 | 1,264 | 1,325 | 1,264 | -5% | 1,346 | 531 | -61% |
| hot80 c200 原子 UPDATE | 1,073 | 976 | 1,073 | 976 | -9% | 1,022 | 471 | -54% |

## 2. 逐次量測（時間順序）

| 開始（台灣） | 輪 | 工具 | 情境／寫法 | tps | 平均延遲 ms | p95 ms | 失敗 | 鎖等待占比 | 前三名等待 |
|---|---|---|---|---|---|---|---|---|---|
| 00:15:03 | 1 | python | hot80 c50 FOR UPDATE | 1,692 | 28.9 | 171 | 0 | 0.8966 | Lock:tuple 79%；Lock:transactionid 10%；LWLock:LockManager 5% |
| 00:15:10 | 1 | python | hot80 c50 原子 UPDATE | 1,524 | 32.2 | 179 | 0 | 0.6559 | Lock:transactionid 62%；LWLock:LockManager 29%；Lock:tuple 4% |
| 00:15:18 | 1 | python | hot80 c200 FOR UPDATE | 1,325 | 136.0 | 795 | 0 | 0.8565 | Lock:tuple 80%；LWLock:LockManager 11%；Lock:transactionid 6% |
| 00:15:27 | 1 | python | hot80 c200 原子 UPDATE | 1,073 | 165.1 | 941 | 0 | 0.5188 | Lock:transactionid 48%；LWLock:LockManager 44%；Lock:tuple 4% |
| 00:15:47 | 1 | pgbench | hot80 c50 FOR UPDATE | 1,694 | 29.5 | 171 | 0 | 0.8993 | Lock:tuple 74%；Lock:transactionid 16%；LWLock:LockManager 5% |
| 00:15:53 | 1 | pgbench | hot80 c50 原子 UPDATE | 1,530 | 32.7 | 179 | 0 | 0.6988 | Lock:transactionid 66%；LWLock:LockManager 25%；Lock:tuple 4% |
| 00:15:59 | 1 | pgbench | hot80 c200 FOR UPDATE | 1,264 | 158.3 | 860 | 0 | 0.9165 | Lock:tuple 84%；Lock:transactionid 8%；LWLock:LockManager 7% |
| 00:16:05 | 1 | pgbench | hot80 c200 原子 UPDATE | 976 | 204.9 | 1039 | 0 | 0.4784 | LWLock:LockManager 51%；Lock:transactionid 44%；Lock:tuple 4% |

## 3. pgbench 每秒成功筆數（逐筆紀錄，去掉頭尾不完整的秒）

看 30 秒內是一直偏低，還是某一段掉下去。

| 輪 | 情境／寫法 | 秒數 | 最低 | 中位數 | 最高 | 前 5 秒平均 | 後 5 秒平均 |
|---|---|---|---|---|---|---|---|
| 1 | hot80 c50 FOR UPDATE | 4 | 1,720 | 1,726 | 1,730 | 1,726 | 1,726 |
| 1 | hot80 c50 原子 UPDATE | 4 | 1,527 | 1,550 | 1,606 | 1,558 | 1,558 |
| 1 | hot80 c200 FOR UPDATE | 4 | 1,314 | 1,354 | 1,412 | 1,358 | 1,358 |
| 1 | hot80 c200 原子 UPDATE | 4 | 943 | 1,048 | 1,068 | 1,026 | 1,026 |
