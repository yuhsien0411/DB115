# 統一負載器 `loader/load.py`

## 目的
用同一套邏輯對 PG 和 Redis 施壓，讓兩個方案的延遲在同一把尺下比較。這樣可以消除提案裡列出的效度限制：「pgbench 和 redis-benchmark 是不同工具」。

- Redis 線只能用它，因為 redis-benchmark 做不出 80/20 熱點分布。
- PG 線的主實驗仍用課程指定的 pgbench；負載器版（`--tool loader`）是交叉驗證用。

## 模型
- **閉迴路**：每個 client 一次只有一個在途請求、不用 pipeline，與 pgbench 預設行為對齊。
- **多行程**：`--procs`（預設 min(8, CPU 數)）個行程平分 client，每個行程內用 asyncio。這樣單一 Python 行程不會成為瓶頸。
- **時間軸**：每個行程先建好所有連線（PG 併發 connect；Redis 同時發 n 個 PING，讓連線池建滿），再等到共同的絕對時間 `t_start` 才開始。`t_start + warmup` 起算正式期，`t_end` 結束。請求依**送出時間**歸入暖機或正式期。
- **遲到判定**：任一行程建好連線時已經超過 `t_start`，就記下 `late_start_s`，並把摘要標為 `valid=false`（結束碼 1）。這種情況下正式期的實際併發不足，該輪不能用。
- **PG**：每個 client 一條 asyncpg 連線，執行 `UPDATE products SET view_count = view_count + 1 WHERE product_id = $1`（autocommit，一請求一交易）。
- **Redis**：redis-py asyncio 連線池，執行 `INCR q01:<run_id>:views:<pid>`。
- **亂數**：每個 client 的種子為 `seed*100003 + 行程編號*1009 + client 編號`，可重現。

## 結果分類
| 類別 | 條件 | 計入 |
|---|---|---|
| 成功 | 收到回應 | 延遲樣本（正式期）、每商品計數 |
| 錯誤 | 拋出例外（例如連線中斷） | `error_ops`；預設等 50 ms 後繼續，`--stop-on-error` 時 client 直接停止 |
| 未知 | 超過 `--timeout` | `unknown_ops`；伺服器可能已執行，**不重送** |

成功、錯誤、未知都分成暖機期與正式期兩組計數（`*_warmup`）。CSV 的 `successful_ops`、`error_ops`、`unknown_ops` 只算正式期，和延遲樣本是同一個範圍。

## 逐筆時刻紀錄（`--ack-log`，D41）
故障實驗要算「最後一批快照取得之後才確認成功的請求數」（判準 3），所以每筆成功請求記下收到回應的時刻，失敗／逾時的請求記下送出時刻。主矩陣不開，避免每輪多寫數十 MB。

## 輸出
見 [interfaces.md §6](../interfaces.md#6-腳本-cli)。

## 已知限制
- 延遲含 Python 客戶端的排程成本。Redis 在高併發下，負載端 CPU 可能先飽和，要在報告中檢查並揭露。
- 與 pgbench 的數字不能混在同一張比較表；交叉驗證只看趨勢是否一致。
