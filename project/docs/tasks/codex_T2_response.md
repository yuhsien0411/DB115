# PM 對審查 T2 的處理

Codex 原始報告：[codex_T2_report.md](codex_T2_report.md)。13 項經核對都成立，全部修正（D12）。

| # | 嚴重度 | 問題 | 修正 | 驗證 |
|---|---|---|---|---|
| 1 | P1 | `place_order` 可能沒鎖住庫存足夠的列，造成負庫存 | 先依 product_id 排序，無條件鎖住所有要求的商品，再檢查庫存 | 每件庫存 5、50 併發：庫存最低 0，沒有變負 |
| 2 | P1 | crash_test 可能把既有 Redis 當成私有實例，最後把它關掉 | port 已有回應就拒絕執行；核對 `process_id` = 子行程 PID；只關閉自己啟動且核對過的實例 | 指向 6379：拒絕執行，課程 Redis 仍正常 |
| 3 | P1 | `INCR` 會重建 key；`last` 從 0 開始會漏判倒退 | `last` 改從 PG 初始化；每次回寫都比對 Redis 的 `run_id`（`redis_restarted`） | 執行中刪掉熱門 key → `counter_went_back` abort |
| 4 | P1 | worker 宣告作廢後，負載仍繼續，結束碼還可能是 0 | 執行器每 0.2 秒監看 worker，提早結束時立刻 kill 負載器行程群組；結束碼 2 | 同上的作廢測試：結束碼 2，notes 有 `RUN VOID` |
| 5 | P1 | `N − P` 可能低估遺失量 | 改報上下界；判準 3 分為 PASS、FAIL、UNCERTAIN（D13） | T=1、5 煙霧測試：上下界相差 20（即在途數） |
| 6 | P2 | 發生例外時會殘留子行程 | 子行程都在新 session 啟動，`finally` 以行程群組 kill | 測試後沒有殘留行程 |
| 7 | P2 | init 的檢查與寫入不是原子操作 | 用 `HSETNX meta status` 當鎖 | — |
| 8 | P2 | 固定預留時間不保證所有 client 都已就緒 | 先建好連線（Redis 用 PING 把連線池建滿）；遲到就記 `late_start_s`、標 `valid=false`（結束碼 2） | — |
| 9 | P2 | 曝光時間和 P 可能對應不同批快照 | flush 事件記錄 `snap_ts`；錨點與曝光時間都改用最晚一批已 commit 的快照 | — |
| 10 | P2 | `worker_backlog` 不是真正的最大未持久化量 | 補上 init 期初 → 第一次回寫這一段；文件註明是近似值、會略為低估 | — |
| 11 | P2 | 不存在的商品會被默默略過 | 鎖到的列數 ≠ 商品數就整筆拒絕；參數錯誤丟錯 | `place_order(1, [1,1001], …)` 回傳 NULL |
| 12 | P2 | 錯誤數混入暖機期 | 成功、錯誤、未知都分暖機期與正式期 | — |
| 13 | P2 | pgbench `-T` 截斷小數，吞吐分母不一致 | pgbench 模式只接受整數秒 | `--duration 2.5` 被拒 |

## T3 複審後的處理

Codex 複審：[codex_T3_report.md](codex_T3_report.md)。9 項確認修好，4 項部分修好，另有 1 項新問題。

| 項目 | 複審結果 | 處理 |
|---|---|---|
| #3 | 部分修好 | key 被 DEL 或逐出後又追過舊值，仍會漏判。寫進 design/flush_worker.md 的限制：靠 `noeviction` 和不手動刪 key 防範；用 Lua 的話會改變被測操作，所以不採用 |
| #6 | 部分修好 | 補上 SIGTERM／SIGHUP 的處理，pgbench 也改用 spawn 納管。執行器自己被 SIGKILL 時無法清理，已在文件寫明檢查指令 |
| #9 | 部分修好 | 記錄實際相位；偏離目標超過 0.1 時判為 VOID |
| #10 | 部分修好 | 接受為已知限制，文件已註明 |
| 新 P2 | crash_test 沒檢查負載器的 `valid` | 負載器無效時判為 VOID |
