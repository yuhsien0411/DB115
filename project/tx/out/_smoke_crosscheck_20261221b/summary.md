# pgbench 對照交錯重跑：tx/out/_smoke_crosscheck_20261221b

量測時段（台灣時間）：2026-12-21 00:41–00:42:33；1 輪，每輪兩種工具各跑一次（奇數輪 python 先、偶數輪 pgbench 先）。對照組：hot80 c50 FOR UPDATE（正式批次兩邊只差 0.4%）。

## 1. 吞吐（tps）並排

| 情境／寫法 | python r1 | pgbench r1 | python 中位數 | pgbench 中位數 | 差異 | 正式批次 python 中位數 | 正式批次 pgbench | 當初差異 |
|---|---|---|---|---|---|---|---|---|
| hot80 c50 FOR UPDATE（對照組） | 1,718 | 1,687 | 1,718 | 1,687 | -2% | 1,712 | 1,706 | -0% |
| hot80 c50 原子 UPDATE | 1,559 | 1,540 | 1,559 | 1,540 | -1% | 1,561 | 866 | -45% |
| hot80 c200 FOR UPDATE | 1,347 | 1,292 | 1,347 | 1,292 | -4% | 1,346 | 531 | -61% |
| hot80 c200 原子 UPDATE | 1,078 | 1,032 | 1,078 | 1,032 | -4% | 1,022 | 471 | -54% |

## 2. 逐次量測（時間順序）

整機 CPU：量測期間 /proc/stat 的使用率（12 核合計，非 idle／iowait）、steal 與平均可執行行程數（tx/crosscheck.sh 每秒取樣）。

| 開始（台灣） | 輪 | 工具 | 情境／寫法 | tps | 平均延遲 ms | p95 ms | 失敗 | 鎖等待占比 | 整機 CPU % | steal % | 可執行行程 | 前三名等待 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 00:41:30 | 1 | python | hot80 c50 FOR UPDATE | 1,718 | 28.6 | 169 | 0 | 0.9109 | 17 | 0.0 | 2.7 | Lock:tuple 82%；Lock:transactionid 9%；LWLock:LockManager 3% |
| 00:41:38 | 1 | python | hot80 c50 原子 UPDATE | 1,559 | 31.4 | 169 | 0 | 0.6551 | 17 | 0.0 | 2.7 | Lock:transactionid 61%；LWLock:LockManager 29%；Lock:tuple 4% |
| 00:41:45 | 1 | python | hot80 c200 FOR UPDATE | 1,347 | 132.3 | 781 | 0 | 0.9008 | 17 | 0.0 | 1.9 | Lock:tuple 84%；LWLock:LockManager 7%；Lock:transactionid 6% |
| 00:41:55 | 1 | python | hot80 c200 原子 UPDATE | 1,078 | 162.1 | 935 | 0 | 0.5599 | 18 | 0.0 | 2.1 | Lock:transactionid 51%；LWLock:LockManager 41%；Lock:tuple 5% |
| 00:42:14 | 1 | pgbench | hot80 c50 FOR UPDATE | 1,687 | 29.6 | 173 | 0 | 0.9057 | 19 | 0.0 | 4.6 | Lock:tuple 80%；Lock:transactionid 10%；LWLock:LockManager 4% |
| 00:42:20 | 1 | pgbench | hot80 c50 原子 UPDATE | 1,540 | 32.5 | 184 | 0 | 0.6977 | 19 | 0.0 | 2.6 | Lock:transactionid 66%；LWLock:LockManager 25%；Lock:tuple 4% |
| 00:42:26 | 1 | pgbench | hot80 c200 FOR UPDATE | 1,292 | 154.8 | 856 | 0 | 0.9301 | 27 | 0.0 | 3.1 | Lock:tuple 86%；Lock:transactionid 7%；LWLock:LockManager 5% |
| 00:42:33 | 1 | pgbench | hot80 c200 原子 UPDATE | 1,032 | 193.8 | 1033 | 0 | 0.564 | 29 | 0.0 | 5.3 | Lock:transactionid 52%；LWLock:LockManager 42%；Lock:tuple 5% |

## 3. pgbench 每秒成功筆數（逐筆紀錄，去掉頭尾不完整的秒）

看 30 秒內是一直偏低，還是某一段掉下去。

| 輪 | 情境／寫法 | 秒數 | 最低 | 中位數 | 最高 | 前 5 秒平均 | 後 5 秒平均 |
|---|---|---|---|---|---|---|---|
| 1 | hot80 c50 FOR UPDATE | 4 | 1,636 | 1,714 | 1,779 | 1,711 | 1,711 |
| 1 | hot80 c50 原子 UPDATE | 4 | 1,528 | 1,570 | 1,594 | 1,566 | 1,566 |
| 1 | hot80 c200 FOR UPDATE | 4 | 1,245 | 1,394 | 1,434 | 1,367 | 1,367 |
| 1 | hot80 c200 原子 UPDATE | 4 | 1,046 | 1,100 | 1,198 | 1,111 | 1,111 |
