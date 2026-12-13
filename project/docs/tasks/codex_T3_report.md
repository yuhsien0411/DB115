1. Fixed：先依序鎖住全部商品。
2. Fixed：兩次啟動皆核對 PID，只終止自有行程。
3. Partly fixed：補基準及重啟檢查；INCR 仍會重建 key，取樣前追平仍漏判。
4. Fixed：監看 worker，停止負載並強制作廢。
5. Fixed：將斷線等未確認結果納入損失上界。
6. Partly fixed：有 finally；SIGTERM 仍跳過清理，pgbench 未納管，父行程已死也會漏殺子群組。
7. Fixed：HSETNX 排除相同 run 的併發初始化。
8. Fixed：先建立連線，共同起跑，遲到標無效。
9. Partly fixed：依最終提交快照算曝光；提交太慢時仍未驗證中斷相位。
10. Partly fixed：補首段；仍是快照增量，未量到提交期間的 backlog。
11. Fixed：缺商品整筆拒絕，並驗證參數。
12. Fixed：成功、錯誤、未知均區分暖機與正式期。
13. Fixed：正式期限制正整數秒，消除截斷。

新增：
- **[P2] `redis/crash_test.py:140–154`**：未檢查 `ls["valid"]`；連線遲到、負載已判無效時，仍可能輸出 PASS。建議無效時停止判定並記錄原因。