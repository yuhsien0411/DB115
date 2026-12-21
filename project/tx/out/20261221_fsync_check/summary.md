# synchronous_commit 對照：tx/out/20261221_fsync_check

每次 30 秒、FOR UPDATE；on／off 交錯各 2 次。每次 fsync 合併的 commit ≈ 成功筆數 ÷ 量測期間 WAL fsync 次數（pg_stat_wal.wal_sync；off 時 fsync 由背景的 WAL writer 定期做，這一欄沒有意義）。

## 逐次

| 次 | 情境 | synchronous_commit | tps | 平均延遲 ms | WAL fsync 次數 | 每次 fsync 合併的 commit | iowait % |
|---|---|---|---|---|---|---|---|
| 1 | hot80 c50 | on | 1,748 | 28.6 | 43,369 | 1.2 | 5.2 |
| 1 | uniform c200 | on | 10,608 | 18.9 | 11,320 | 28.1 | 0.6 |
| 1 | hot80 c50 | off | 4,343 | 11.5 | 163 | 799.4 | 0.1 |
| 1 | uniform c200 | off | 12,331 | 16.2 | 317 | 1167.0 | 0.0 |
| 2 | hot80 c50 | on | 1,741 | 28.7 | 43,212 | 1.2 | 5.2 |
| 2 | uniform c200 | on | 10,583 | 18.9 | 11,429 | 27.8 | 0.6 |
| 2 | hot80 c50 | off | 4,312 | 11.6 | 160 | 808.4 | 0.1 |
| 2 | uniform c200 | off | 12,681 | 15.8 | 324 | 1174.2 | 0.0 |

## 報告用

<!-- section: report -->
<!-- cols: 0.22 0.2 0.2 0.14 0.24 -->
| 情境（FOR UPDATE） | on：commit 等 fsync（tps，2 次） | off：不等（tps，2 次） | off ÷ on | on 時每次 fsync 合併的 commit |
|---|---|---|---|---|
| hot80 c50 | 1,748／1,741 | 4,343／4,312 | 2.48 倍 | 1.2／1.2 |
| uniform c200 | 10,608／10,583 | 12,331／12,681 | 1.18 倍 | 28.1／27.8 |
<!-- section: end -->
