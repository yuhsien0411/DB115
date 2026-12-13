# 遺失視窗實驗 `redis/crash_test.py`

對應提案判準 3：T = 5 秒時，強制停掉 Redis 後少算的次數 ≤ 該次實測吞吐 × 5 秒。

## 終端機進度
等待負載／中斷相位以及負載停止／回寫收尾時，以共用 `tools/terminal_progress.py::Spinner` 在 stderr 顯示旋轉圖示與該階段已用時間。只有互動 TTY 且 `TERM` 不是 `dumb` 才顯示，每 0.2 秒更新，離開等待區塊時清除；不更改中斷時間的計算、stdout JSON 或結果檔格式。

## 隔離
另外起一個**私有 Redis**（預設 port 6380，`--save "" --appendonly no`，資料目錄放在該次結果目錄內），只對它送 SIGKILL。課程的 Redis（6379，有開 RDB）完全不動。

防呆：啟動前如果該 port 已經有 Redis 回應，就拒絕執行。啟動後核對 `INFO server` 的 `process_id` 等於子行程 PID；重啟時也同樣核對。最後只關閉自己啟動、且已核對過的實例。

關掉持久化是為了讓「沒回寫就遺失」看得清楚。若改測有持久化的情況，要另外記錄，不能混在一起。

## 流程
1. 啟動私有 Redis，記錄它的持久化設定。
2. 記下 PG 期初總數 B0，執行 `flush_worker init`，啟動 worker（間隔 T）。
3. 啟動負載器：`--stop-on-error --timeout 2 --warmup 0`，開始時刻由本程式以 `--start-at` 指定。
4. 等負載開始滿 `--kill-after` 秒（預設 30，暖機，對應提案共同條件「暖機 30 秒不計」，D46；11/12 以前用 10 秒），再等下一批快照，以它的**快照取得時間** `snap_ts`（MGET 之前記錄）當錨點。在錨點後 `phase × T` 秒（預設 0.8T）送出 SIGKILL。這樣不同 T 的中斷相位一致，結果才能互相比較。
5. 負載器的 client 遇錯即停；worker 收到 SIGTERM 後嘗試最後回寫（Redis 已死，所以會失敗）。
6. 用同一個資料目錄重啟私有 Redis，確認 `dbsize=0`（沒有可恢復的計數），然後關閉。
7. 計算並 append 一列到批次資料夾的 `failures.csv`（預設 `results/<今天日期>/`，`--batch` 可指定，D39）。

## 計算
| 量 | 定義 |
|---|---|
| N（`acknowledged_N`） | 負載器收到成功回應的 INCR 總數 |
| P（`pg_increment_P`） | PG 現在的總數 − B0 |
| 少算量下界（`pg_gap_N_minus_P`） | N − P |
| 少算量上界 | N − P ＋ 在最後一批快照取得之前就送出、到中斷都沒收到回應的請求數（`fail_sent_us`，notes 的 `sent_before_snapshot`）；沒有逐筆紀錄時退回加全部在途數（`failed_ops` ＋ `unknown_ops`），寫在 notes |
| 實際曝光時間（`actual_exposure_s`） | 中斷時刻 − 最晚一批已 commit 快照的 `snap_ts` |
| 判準 3 門檻（notes 的 `bound`） | 提案原文：最後一批成功寫入 PG 的快照**取得之後**，才確認成功的請求數＝`ack_us` 中晚於該批 `snap_ts` 的筆數（D41）。`snap_ts` 在發出 MGET 前記錄，所以早於它確認的請求一定在快照內。D41 前用「吞吐 × T」，現在只以 `ref throughput*T` 留作參考 |
| 判定（notes 的 `criterion3`） | 上界 ≤ 門檻 → PASS；下界 > 門檻 → FAIL；介於兩者之間 → UNCERTAIN；負載器無效或實際相位偏離目標超過 0.1 → VOID |
| 實際相位（notes 的 `phase`） | （中斷時刻 − 中斷前最後一次快照的 `snap_ts`）÷ T |
| R（`R_ops_per_s`） | 已確認成功次數 N ÷ 負載時間（負載開始到中斷），設計書第三節第 7 點 |
| `loss_ratio` | 少算下界 ÷（R × phase × T），phase 用目標值 0.8；設計書實驗 D 預期每個 T 都在 0.9–1.05 |
| 負載時間（notes 的 `load_before_crash_s`） | 中斷時刻 − 負載開始；摘要用它檢查有沒有跑滿 30 秒，不足的標「不符提案共同條件」 |
| 回寫耗時（notes 的 `flush_ms_median`、`flush_ms_max`） | 本次 `flush.jsonl` 所有成功回寫的 `ms`（MGET＋PG 交易）；設計書預期 < 100 ms，且與 T 無關 |

暖機期間的請求一樣算進 N 與 R：遺失量與上界都用逐筆確認時刻計算，與暖機期有沒有被「丟掉」無關，暖機只是讓系統先穩定。

**為什麼要上下界**（Codex 審查 T2 #5）：中斷時還在途的請求，可能已在 Redis 執行、也被回寫進 PG，只是回應沒送到負載器。這種請求算進了 P，卻沒算進 N，會抵銷掉一部分真正的遺失。所以「已確認卻遺失」的真值介於 N − P 和 N − P ＋ 在途數之間。

`last_flush_commit_at` 取的是最晚那批快照的 commit 時間，它可能晚於中斷時刻：MGET 在中斷前完成、PG 在中斷後才 commit 也是可能的。

## 限制
- 回寫耗時接近 T 時，錨點後可能又多做一次快照，使實際相位偏離目標；這種情況會判為 VOID，需要重跑（T3 #9）。
- 依提案的門檻，理論上少算量只比門檻少「MGET 前一刻已執行、回應晚於 `snap_ts` 才到」的請求，餘裕只有數百次；超過門檻就代表快照之前確認的請求也遺失了，正是判準 3 要抓的錯。
- `--ack-log` 每筆多記 8 bytes，正式故障實驗（約 1.6M 筆）每次約 13 MB。
