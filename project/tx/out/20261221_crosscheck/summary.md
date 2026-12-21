# pgbench 對照交錯重跑：tx/out/20261221_crosscheck

量測時段（台灣時間）：2026-12-21 00:43–01:00:08；3 輪，每輪兩種工具各跑一次（奇數輪 python 先、偶數輪 pgbench 先）。對照組：hot80 c50 FOR UPDATE（正式批次兩邊只差 0.4%）。

## 1. 吞吐（tps）並排

| 情境／寫法 | python r1 | python r2 | python r3 | pgbench r1 | pgbench r2 | pgbench r3 | python 中位數 | pgbench 中位數 | 差異 | 正式批次 python 中位數 | 正式批次 pgbench | 當初差異 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hot80 c50 FOR UPDATE（對照組） | 1,705 | 560 | 1,700 | 1,183 | 578 | 1,743 | 1,700 | 1,183 | -30% | 1,712 | 1,706 | -0% |
| hot80 c50 原子 UPDATE | 1,562 | 562 | 1,556 | 504 | 563 | 1,572 | 1,556 | 563 | -64% | 1,561 | 866 | -45% |
| hot80 c200 FOR UPDATE | 1,340 | 1,333 | 1,359 | 516 | 538 | 1,347 | 1,340 | 538 | -60% | 1,346 | 531 | -61% |
| hot80 c200 原子 UPDATE | 1,023 | 969 | 1,030 | 480 | 482 | 1,022 | 1,023 | 482 | -53% | 1,022 | 471 | -54% |

## 2. 逐次量測（時間順序）

整機 CPU：量測期間 /proc/stat 的使用率（12 核合計，非 idle／iowait）、steal 與平均可執行行程數（tx/crosscheck.sh 每秒取樣）。

WALSync／WALWrite：平均每次取樣有幾條連線在等 WAL fsync（IO:WALSync）或等別人寫完 WAL（LWLock:WALWrite）。

| 開始（台灣） | 輪 | 工具 | 情境／寫法 | tps | 平均延遲 ms | p95 ms | 失敗 | 鎖等待占比 | WALSync | WALWrite | 整機 CPU % | iowait % | steal % | 可執行行程 | 前三名等待 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 00:43:38 | 1 | python | hot80 c50 FOR UPDATE | 1,705 | 29.2 | 173 | 0 | 0.8948 | 0.73 | 0.53 | 21 | 4.8 | 0.0 | 3.3 | Lock:tuple 76%；Lock:transactionid 13%；LWLock:LockManager 5% |
| 00:44:11 | 1 | python | hot80 c50 原子 UPDATE | 1,562 | 31.9 | 176 | 0 | 0.6539 | 0.65 | 0.45 | 21 | 4.4 | 0.0 | 3.6 | Lock:transactionid 62%；LWLock:LockManager 29%；Lock:tuple 3% |
| 00:44:44 | 1 | python | hot80 c200 FOR UPDATE | 1,340 | 146.5 | 884 | 0 | 0.9192 | 0.62 | 0.26 | 29 | 3.4 | 0.0 | 4.6 | Lock:tuple 86%；LWLock:LockManager 6%；Lock:transactionid 5% |
| 00:45:19 | 1 | python | hot80 c200 原子 UPDATE | 1,023 | 191.2 | 1124 | 0 | 0.5112 | 0.47 | 0.16 | 29 | 2.8 | 0.0 | 4.2 | Lock:transactionid 48%；LWLock:LockManager 47%；Lock:tuple 3% |
| 00:46:37 | 1 | pgbench | hot80 c50 FOR UPDATE | 1,183 | 42.3 | 223 | 0 | 0.9104 | 0.80 | 0.63 | 15 | 5.9 | 0.0 | 2.5 | Lock:tuple 75%；Lock:transactionid 16%；LWLock:LockManager 4% |
| 00:47:09 | 1 | pgbench | hot80 c50 原子 UPDATE | 504 | 99.2 | 535 | 0 | 0.8166 | 0.90 | 0.88 | 9 | 6.8 | 0.0 | 2.1 | Lock:transactionid 79%；LWLock:LockManager 14%；Lock:tuple 3% |
| 00:47:40 | 1 | pgbench | hot80 c200 FOR UPDATE | 516 | 387.7 | 2369 | 0 | 0.8607 | 0.83 | 0.72 | 17 | 6.0 | 0.0 | 3.2 | Lock:tuple 70%；Lock:transactionid 16%；LWLock:LockManager 13% |
| 00:48:12 | 1 | pgbench | hot80 c200 原子 UPDATE | 480 | 417.0 | 2430 | 0 | 0.6193 | 0.81 | 0.51 | 19 | 5.7 | 0.0 | 3.5 | Lock:transactionid 59%；LWLock:LockManager 37%；Lock:tuple 3% |
| 00:49:28 | 2 | pgbench | hot80 c50 原子 UPDATE | 563 | 88.8 | 490 | 0 | 0.8329 | 0.89 | 0.84 | 10 | 6.7 | 0.0 | 2.1 | Lock:transactionid 80%；LWLock:LockManager 12%；Lock:tuple 3% |
| 00:49:59 | 2 | pgbench | hot80 c50 FOR UPDATE | 578 | 86.5 | 537 | 0 | 0.9295 | 0.90 | 0.88 | 9 | 6.8 | 0.0 | 1.9 | Lock:tuple 73%；Lock:transactionid 20%；LWLock:LockManager 2% |
| 00:50:30 | 2 | pgbench | hot80 c200 原子 UPDATE | 482 | 415.3 | 2403 | 0 | 0.578 | 0.79 | 0.55 | 19 | 5.7 | 0.0 | 3.2 | Lock:transactionid 56%；LWLock:LockManager 41%；Lock:tuple 2% |
| 00:51:02 | 2 | pgbench | hot80 c200 FOR UPDATE | 538 | 371.7 | 2199 | 0 | 0.867 | 0.84 | 0.68 | 18 | 6.0 | 0.0 | 2.9 | Lock:tuple 70%；Lock:transactionid 17%；LWLock:LockManager 12% |
| 00:52:27 | 2 | python | hot80 c50 原子 UPDATE | 562 | 88.3 | 493 | 0 | 0.8154 | 0.85 | 0.78 | 10 | 6.4 | 0.0 | 1.8 | Lock:transactionid 78%；LWLock:LockManager 14%；Lock:tuple 3% |
| 00:52:59 | 2 | python | hot80 c50 FOR UPDATE | 560 | 88.4 | 535 | 0 | 0.9245 | 0.87 | 0.85 | 9 | 6.5 | 0.0 | 2.0 | Lock:tuple 72%；Lock:transactionid 20%；LWLock:LockManager 2% |
| 00:53:32 | 2 | python | hot80 c200 原子 UPDATE | 969 | 201.6 | 1195 | 0 | 0.5249 | 0.50 | 0.17 | 28 | 2.8 | 0.0 | 5.8 | Lock:transactionid 50%；LWLock:LockManager 46%；Lock:tuple 2% |
| 00:54:07 | 2 | python | hot80 c200 FOR UPDATE | 1,333 | 147.1 | 883 | 0 | 0.9184 | 0.62 | 0.28 | 30 | 3.5 | 0.0 | 5.5 | Lock:tuple 85%；Lock:transactionid 7%；LWLock:LockManager 6% |
| 00:55:34 | 3 | python | hot80 c50 FOR UPDATE | 1,700 | 29.3 | 175 | 0 | 0.8968 | 0.77 | 0.47 | 21 | 4.8 | 0.0 | 3.4 | Lock:tuple 76%；Lock:transactionid 14%；LWLock:LockManager 5% |
| 00:56:07 | 3 | python | hot80 c50 原子 UPDATE | 1,556 | 32.0 | 174 | 0 | 0.628 | 0.62 | 0.42 | 21 | 4.4 | 0.0 | 3.4 | Lock:transactionid 60%；LWLock:LockManager 32%；Lock:tuple 3% |
| 00:56:40 | 3 | python | hot80 c200 FOR UPDATE | 1,359 | 144.2 | 856 | 0 | 0.9183 | 0.60 | 0.29 | 30 | 3.5 | 0.0 | 5.6 | Lock:tuple 85%；Lock:transactionid 7%；LWLock:LockManager 6% |
| 00:57:15 | 3 | python | hot80 c200 原子 UPDATE | 1,030 | 190.3 | 1097 | 0 | 0.527 | 0.47 | 0.14 | 29 | 2.8 | 0.0 | 4.2 | Lock:transactionid 51%；LWLock:LockManager 45%；Lock:tuple 2% |
| 00:58:33 | 3 | pgbench | hot80 c50 FOR UPDATE | 1,743 | 28.7 | 168 | 0 | 0.8932 | 0.83 | 0.50 | 20 | 5.1 | 0.0 | 2.9 | Lock:tuple 77%；Lock:transactionid 12%；LWLock:LockManager 5% |
| 00:59:05 | 3 | pgbench | hot80 c50 原子 UPDATE | 1,572 | 31.8 | 176 | 0 | 0.6635 | 0.73 | 0.57 | 21 | 4.8 | 0.0 | 3.4 | Lock:transactionid 63%；LWLock:LockManager 28%；Lock:tuple 3% |
| 00:59:37 | 3 | pgbench | hot80 c200 FOR UPDATE | 1,347 | 148.4 | 882 | 0 | 0.9222 | 0.69 | 0.30 | 31 | 3.9 | 0.0 | 4.7 | Lock:tuple 86%；Lock:transactionid 6%；LWLock:LockManager 6% |
| 01:00:08 | 3 | pgbench | hot80 c200 原子 UPDATE | 1,022 | 195.7 | 1147 | 0 | 0.5028 | 0.49 | 0.21 | 30 | 3.1 | 0.0 | 4.3 | LWLock:LockManager 48%；Lock:transactionid 48%；Lock:tuple 2% |

## 3. pgbench 每秒成功筆數（逐筆紀錄，去掉頭尾不完整的秒）

看 30 秒內是一直偏低，還是某一段掉下去。

| 輪 | 情境／寫法 | 秒數 | 最低 | 中位數 | 最高 | 前 5 秒平均 | 後 5 秒平均 |
|---|---|---|---|---|---|---|---|
| 1 | hot80 c50 FOR UPDATE | 30 | 459 | 1,632 | 1,786 | 1,712 | 554 |
| 1 | hot80 c50 原子 UPDATE | 29 | 267 | 532 | 600 | 542 | 458 |
| 1 | hot80 c200 FOR UPDATE | 29 | 471 | 523 | 566 | 500 | 542 |
| 1 | hot80 c200 原子 UPDATE | 30 | 408 | 488 | 546 | 481 | 474 |
| 2 | hot80 c50 原子 UPDATE | 29 | 497 | 562 | 608 | 538 | 564 |
| 2 | hot80 c50 FOR UPDATE | 29 | 525 | 578 | 626 | 580 | 565 |
| 2 | hot80 c200 原子 UPDATE | 30 | 425 | 485 | 517 | 492 | 472 |
| 2 | hot80 c200 FOR UPDATE | 30 | 498 | 542 | 589 | 542 | 537 |
| 3 | hot80 c50 FOR UPDATE | 29 | 1,659 | 1,749 | 1,816 | 1,731 | 1,746 |
| 3 | hot80 c50 原子 UPDATE | 29 | 1,520 | 1,573 | 1,652 | 1,559 | 1,620 |
| 3 | hot80 c200 FOR UPDATE | 29 | 1,247 | 1,369 | 1,445 | 1,393 | 1,338 |
| 3 | hot80 c200 原子 UPDATE | 29 | 928 | 1,034 | 1,222 | 1,092 | 1,049 |

## 4. 報告用精簡表

<!-- section: report -->
<!-- cols: 0.22 0.25 0.25 0.12 0.16 -->
| 情境／寫法 | python 量測端 tps（逐輪） | pgbench tps（逐輪） | 差異（中位數） | 正式批次的差異 |
|---|---|---|---|---|
| hot80 c50 FOR UPDATE（對照組） | 1,705／560／1,700 | 1,183／578／1,743 | -30% | -0% |
| hot80 c50 原子 UPDATE | 1,562／562／1,556 | 504／563／1,572 | -64% | -45% |
| hot80 c200 FOR UPDATE | 1,340／1,333／1,359 | 516／538／1,347 | -60% | -61% |
| hot80 c200 原子 UPDATE | 1,023／969／1,030 | 480／482／1,022 | -53% | -54% |

## 5. 報告用時間序表（偏低 = 低於同格 python 三輪中位數的 80%）

<!-- section: timeline -->
<!-- cols: 0.1 0.09 0.25 0.1 0.12 0.1 0.12 0.12 -->
| 開始（台灣） | 工具 | 情境／寫法 | tps | 占中位數 | WALSync | WALWrite | iowait % |
|---|---|---|---|---|---|---|---|
| 00:43:38 | python | hot80 c50 FOR UPDATE | 1,705 | 100% | 0.73 | 0.53 | 4.8 |
| 00:44:11 | python | hot80 c50 原子 UPDATE | 1,562 | 100% | 0.65 | 0.45 | 4.4 |
| 00:44:44 | python | hot80 c200 FOR UPDATE | 1,340 | 100% | 0.62 | 0.26 | 3.4 |
| 00:45:19 | python | hot80 c200 原子 UPDATE | 1,023 | 100% | 0.47 | 0.16 | 2.8 |
| 00:46:37 | pgbench | hot80 c50 FOR UPDATE | **1,183** | **70%** | 0.80 | 0.63 | 5.9 |
| 00:47:09 | pgbench | hot80 c50 原子 UPDATE | **504** | **32%** | 0.90 | 0.88 | 6.8 |
| 00:47:40 | pgbench | hot80 c200 FOR UPDATE | **516** | **39%** | 0.83 | 0.72 | 6.0 |
| 00:48:12 | pgbench | hot80 c200 原子 UPDATE | **480** | **47%** | 0.81 | 0.51 | 5.7 |
| 00:49:28 | pgbench | hot80 c50 原子 UPDATE | **563** | **36%** | 0.89 | 0.84 | 6.7 |
| 00:49:59 | pgbench | hot80 c50 FOR UPDATE | **578** | **34%** | 0.90 | 0.88 | 6.8 |
| 00:50:30 | pgbench | hot80 c200 原子 UPDATE | **482** | **47%** | 0.79 | 0.55 | 5.7 |
| 00:51:02 | pgbench | hot80 c200 FOR UPDATE | **538** | **40%** | 0.84 | 0.68 | 6.0 |
| 00:52:27 | python | hot80 c50 原子 UPDATE | **562** | **36%** | 0.85 | 0.78 | 6.4 |
| 00:52:59 | python | hot80 c50 FOR UPDATE | **560** | **33%** | 0.87 | 0.85 | 6.5 |
| 00:53:32 | python | hot80 c200 原子 UPDATE | 969 | 95% | 0.50 | 0.17 | 2.8 |
| 00:54:07 | python | hot80 c200 FOR UPDATE | 1,333 | 100% | 0.62 | 0.28 | 3.5 |
| 00:55:34 | python | hot80 c50 FOR UPDATE | 1,700 | 100% | 0.77 | 0.47 | 4.8 |
| 00:56:07 | python | hot80 c50 原子 UPDATE | 1,556 | 100% | 0.62 | 0.42 | 4.4 |
| 00:56:40 | python | hot80 c200 FOR UPDATE | 1,359 | 101% | 0.60 | 0.29 | 3.5 |
| 00:57:15 | python | hot80 c200 原子 UPDATE | 1,030 | 101% | 0.47 | 0.14 | 2.8 |
| 00:58:33 | pgbench | hot80 c50 FOR UPDATE | 1,743 | 103% | 0.83 | 0.50 | 5.1 |
| 00:59:05 | pgbench | hot80 c50 原子 UPDATE | 1,572 | 101% | 0.73 | 0.57 | 4.8 |
| 00:59:37 | pgbench | hot80 c200 FOR UPDATE | 1,347 | 101% | 0.69 | 0.30 | 3.9 |
| 01:00:08 | pgbench | hot80 c200 原子 UPDATE | 1,022 | 100% | 0.49 | 0.21 | 3.1 |
<!-- section: end -->

## 6. 正式批次的 WAL 等待（python 三輪範圍 vs pgbench 單輪）

<!-- section: ref_wal -->
<!-- cols: 0.22 0.14 0.13 0.13 0.13 0.12 0.13 -->
| 情境／寫法 | python tps（3 輪） | python WALSync | python WALWrite | pgbench tps | pgbench WALSync | pgbench WALWrite |
|---|---|---|---|---|---|---|
| hot80 c50 FOR UPDATE | 1,706–1,728 | 0.67–0.70 | 0.45–0.49 | 1,706 | 0.76 | 0.56 |
| hot80 c50 原子 UPDATE | 1,548–1,573 | 0.62–0.69 | 0.39–0.41 | **866** | **0.82** | **0.69** |
| hot80 c200 FOR UPDATE | 1,344–1,346 | 0.60–0.62 | 0.21–0.31 | **531** | **0.83** | **0.63** |
| hot80 c200 原子 UPDATE | 1,002–1,040 | 0.47–0.51 | 0.14–0.18 | **471** | **0.83** | **0.59** |
| uniform c200 FOR UPDATE | 9,929–10,340 | 0.81–0.83 | 50.10–52.83 | 10,089 | 0.92 | 75.15 |
| uniform c200 原子 UPDATE | 11,389–11,694 | 0.81–0.82 | 46.72–51.12 | 11,555 | 0.89 | 59.62 |
<!-- section: end -->
