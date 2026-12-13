# 設計書（2026-12-04 修訂版）對應的程式修改清單

設計書原稿：`docs/對照實驗設計書_題01.md`（PDF：`題01-C_對照實驗設計書.pdf`）。
修訂內容記在 `docs/decisions.md` D45。下面每一項列出：設計書寫了什麼 → 改哪個檔案 → 改成什麼 → 怎麼確認。
全部改完、煙霧測試通過後，W15 正式批次照第 13 項的順序重跑。

狀態欄：☐ 未做　☑ 完成（第 1–12 項於 2026-12-04 完成並通過煙霧測試，見 decisions.md D46；第 13 項待組員執行）

---

## A. 設計書的寫法與現有程式不一致（先做）

### ☑ 1. 故障實驗的中斷時間點：說明文字改成「快照取得後」
- 設計書：第三節第 7 點、實驗 D 的標題都寫「以快照取得時刻（MGET 之前記錄）為起點，再過 0.8T 送 SIGKILL」。
- 程式本身已經這樣做（`redis/crash_test.py` 第 155 行以 `anchor["snap_ts"]` 為錨點），**只有文字寫錯**：
  - `redis/crash_test.py` 第 5 行 docstring：「在某次回寫完成後經過 phase×T 秒才中斷」→「在某批快照取得後經過 phase×T 秒才中斷」
  - `redis/crash_test.py` 第 104 行 `--phase` 的 help：同上
  - `docs/design/crash_test.md` 已經寫對（第 19 行），不用改
  - `docs/decisions.md` D10 是歷史紀錄，不改原文；D45 已註明更正
- 確認：`grep -rn "回寫完成後" redis docs/design` 應該沒有結果。

### ☑ 1b. 故障實驗先暖機 30 秒（對應提案判準的共同條件）
- 提案第四節：「共同條件：200 併發，暖機 30 秒不計」，判準 3 也適用。設計書第三節第 7 點已改成「負載先跑滿 30 秒，再等下一批快照、過 0.8T 中斷」。
- 現況：`redis/crash_test.py` 的 `--kill-after` 預設 10 秒（第 101 行），loader 用 `--warmup 0`；11/12 那批就是照 10 秒跑的，不符合提案。
- 改法：`--kill-after` 預設改成 30，help 寫明「暖機，對應提案共同條件」；`run_matrix.sh` 的正式模式不要覆寫它（`--smoke` 仍用 2 秒）。
  - loader 的 `--warmup` 可以維持 0：遺失量與上界都用逐筆確認時刻計算，跟暖機期有沒有被「丟掉」無關；暖機只是要讓系統先穩定。R 的定義照設計書（已確認成功次數 ÷ 負載時間）不變。
  - 負載長度 `kill_after + 10×T + 60` 會跟著變長，不用另外改。
- `tools/summarize.py` 表 4／表 5：讀 failures.csv 時檢查負載滿 30 秒才中斷（可由 `crash_at − t_measure_start` 判斷，或在 notes 寫 `kill_after=30`），不足 30 秒的那次標為「不符提案共同條件」。
- 確認：煙霧測試以外的故障實驗，notes 都有 `kill_after=30`，`crash_at − 負載開始` ≥ 30 秒。

### ☑ 2. 每輪開跑前清掉課程 Redis（6379）裡前幾輪留下的 key
- 設計書：第二節表格「開跑前清掉前幾輪留下的 key，Redis 只放本輪 1,000 個計數 key 與 1 個 meta key」；第三節第 2 點。
- 現況：2026-12-04 查到 6379 有 209,209 個 key，舊 run 的 `q01:<run_id>:views:*` 與 `q01:<run_id>:meta` 都沒有刪。
- 改法（擇一，建議 a）：
  - a. `run_cell.py` 的 Redis 分支，在呼叫 `flush_worker.py init` 之前，用 `SCAN MATCH q01:*` ＋ `UNLINK` 刪掉所有 `q01:` 開頭的 key（只刪 `q01:` 前綴，不要 FLUSHDB，避免動到課程的其他資料）。刪了幾個寫進 notes：`redis_cleared_keys=N`。
  - b. 在 `run_matrix.sh` 開跑前清一次，並讓 `flush_worker.py run` 收到 SIGTERM、做完最後一次回寫後刪掉本輪的 key。
- 故障實驗用的是 6380 私有 Redis，每次都重開，不受影響。
- 現有的 20 萬個舊 key 可以先手動清一次（確認前綴後再跑）：
  `redis-cli --scan --pattern 'q01:*' | xargs -r -n 1000 redis-cli unlink`
- 確認：跑完一格 Redis 後 `redis-cli dbsize` 應該是 1,001。

### ☑ 3. 記錄正式期內的 BGSAVE 次數
- 設計書：第三節第 4 點「每輪記錄正式期內的 BGSAVE 次數並寫進報告」。
- 改法：`run_cell.py` 的 `run_loader()`（backend＝redis 時）在正式期開始（`t_measure`）與結束時各讀一次 `redis-cli info persistence` 的 `rdb_saves`（Redis 7.0 有這個欄位，已確認），兩者相減；正式期結束時若 `rdb_bgsave_in_progress:1` 也記下。寫進 notes：`bgsave_in_measure=N`。
- `tools/summarize.py` 表 1 下方加一句：哪些 Redis 格子正式期內有 BGSAVE。
- 確認：煙霧測試的 notes 有 `bgsave_in_measure=`。

### ☑ 4. 記錄平均延遲（實驗 C 要用）
- 設計書：第三節第 1 點「平均延遲與 p95 都記錄」；實驗 C 的預期是「平均延遲約 1.25 倍、p95 ≤ 1.1 倍」。
- 改法：
  - `pg/p95_pgbench.py`：輸出多一個 `mean_ms`（成功交易的平均）。
  - `loader/load.py`：`loader_summary.json` 多一個 `mean_ms`。
  - `run_cell.py`：兩條路徑都把 `mean_ms` 帶進結果。
  - `results/runs_template.csv`：在 `p95_ms` 後面加 `mean_ms` 欄（舊批次沒有這欄，`summarize.py` 讀不到時當成空白）。
- 確認：煙霧測試的 runs.csv 有 `mean_ms`，PG 那格的值與 pgbench stdout 的 `latency average` 接近。

### ☑ 5. 記錄 redis-server 在正式期用掉的 CPU 時間
- 設計書：第三節第 6 點「判斷吞吐卡在 Redis 還是負載器」；實驗 A 依據「Redis 吞吐多半卡在 Python 負載器」。
- 改法：`run_cell.py` 的 Redis 分支在正式期開始與結束時讀 `redis-cli info cpu` 的 `used_cpu_user＋used_cpu_sys`，相減後除以正式期秒數，寫進 notes：`redis_cpu_util=0.xx`（1.0＝吃滿一核）。
- 判讀：遠低於 1.0 → Redis 沒吃滿，吞吐卡在負載器；接近 1.0 → 卡在 Redis 單執行緒。
- 確認：煙霧測試的 notes 有 `redis_cpu_util=`。

## B. 新增實驗需要的程式

### ☑ 6. 實驗 B：打散商品數 N（只跑 PG）
- 設計書：實驗 B，c200，N＝1,000／2,000／4,000／10,000，各 3 輪，在 `q01_nprod` 跑。
- 要做的：
  - 建庫腳本（例如 `pg/make_q01_nprod.sql` 或 `tools/make_nprod.sh`）：`createdb -T q01 q01_nprod`，再把 products 補到 10,000 列（product_id 1,001–10,000，欄位照 schema 填，view_count＝0），最後 `VACUUM (ANALYZE) products`。
  - pgbench 腳本 `pg/pg_uniformN.sql`：`\set pid random(1, :nprod)` ＋ 同一句 UPDATE；執行時用 `pgbench -D nprod=N` 傳入。
  - `run_cell.py`：`--scenario` 加 `uniformN`，新增 `--nprod N`（只在 uniformN 時用），`--db q01_nprod`；`hot_share_actual` 在 uniformN 時留空；runs.csv 要看得出 N（建議 scenario 寫成 `uniform{N}`，或在 notes 加 `nprod=N`）。
  - `run_matrix.sh`：`vacuum()` 目前寫死 `-d q01`，改成跟著該格的 `--db`；新增 `--nprod "1000 2000 4000 10000"` 選項（或另寫 `run_nprod.sh`），只跑 PG、c200、3 輪。
  - `tools/summarize.py` 新增「表 B」：每個 N 的鎖等待比例（中位數與三輪）、相鄰兩個 N 的比例比值（預期約 0.5）、四個 N 吞吐的 max ÷ min（預期 ≤ 1.15），並標出 N＝10,000 落在 ≤ 1.5%／1.5–3%／≥ 3% 哪一段。
- 確認：`q01_nprod` 的 `SELECT count(*) FROM products` ＝ 10,000；煙霧測試四個 N 各跑一次。

### ☑ 7. 實驗 C：hot5 只跑 c200，並和 hot80 對照
- 設計書：實驗 C，c200，PG 與 Redis 各 3 輪。
- 程式已經有：`pg/pg_hot5.sql`、`loader/load.py --scenario hot5`、`run_cell.py --scenario hot5`。
- 跑法（不用改程式）：`bash run_matrix.sh --scenarios hot5 --concurrency 200 --no-crash --out results/<W15批次>`
- `tools/summarize.py` 新增「表 C」：同一批次 c200 下，hot5 ÷ hot80 的吞吐、平均延遲（第 4 項）、p95 比值，PG 與 Redis 各一列，旁邊列出設計書的預期區間（PG：吞吐 0.68–0.9、平均延遲 1.1–1.4、p95 ≤ 1.1；Redis：都在 ±5%）。

### ☑ 8. 實驗 D：故障實驗 T＝2、10，並算出「少算量 ÷（R × 0.8T）」
- 設計書：實驗 D；第三節第 7 點的 R 定義是「該次已確認成功次數 ÷ 負載時間」。
- 程式已經支援任意 T：`crash_test.py --interval 2`、`--interval 10`。T＝10 時負載長度＝10＋10×10＋60＝170 秒，等快照的逾時＝3×10＋5 秒，都夠。
- 要改的：
  - `redis/crash_test.py`：failures.csv 多兩欄 `R_ops_per_s`（就是程式裡的 `throughput`）與 `loss_ratio`＝`gap ÷ (throughput × phase × T)`；另把本次所有回寫耗時的中位數與最大值（flush.jsonl 的 `ms`）寫進 notes：`flush_ms_median=…; flush_ms_max=…`。`results/failure_template.csv` 同步加欄。
  - `run_matrix.sh`：加 `--crash-only`（跳過主矩陣，只跑 `--crash-t` 指定的 T），或確認 `--rounds ""` 能正確跳過主矩陣。
  - `tools/summarize.py` 表 4：加 `loss_ratio` 欄、回寫耗時欄；判準 3 的 PASS／FAIL 只對 T＝1、5 判定，T＝2、10 標為「延伸，不計入判準」。
- 確認：煙霧測試 T＝2 一次，`loss_ratio` 在 0.9–1.05 附近、`phase` 接近 0.8。

### ☑ 9. 工具交叉檢查：loader 打 PG
- 設計書：第三節第 6 點，c200 的 hot80、uniform1000 各 3 輪，與 pgbench 相差超過 20% 時寫明。
- 程式已經有 `run_cell.py --backend pg --tool loader`，但 `run_matrix.sh` 沒有排進去。
- 要改的：`run_matrix.sh` 加 `--crosscheck` 選項，在主矩陣之後跑這 6 格（每格前一樣 VACUUM）；`tools/summarize.py` 加一張表：同場景、同輪的 pgbench 與 loader 吞吐、p95，以及相差百分比，超過 20% 的標出來（現在 summarize 只有一句「另有 pgl 輪次，不在表 1、2 中」）。
- 同一張表再列「c200 的 Redis ÷ PG 吞吐倍數」兩種算法：PG 用 pgbench 的數字、PG 用 loader 的數字（後者兩邊同一個工具，設計書第三節第 6 點）。實驗 A「hot80 ≥ 10 倍、uniform1000 2–4 倍」的預期兩種都要對照。

## C. 摘要表要能直接對照設計書的預期

### ☑ 10. 穩定性條件（第三節第 5 點）
- `tools/summarize.py`：每一格算三輪吞吐的 max ÷ min，> 1.10 的格子標出來，摘要最上方列出需要重跑的格子。重跑是手動的，報告兩次都要寫。

### ☑ 11. 實驗 A 的預期逐條對照
在 `tools/summarize.py` 新增一張「設計書預期對照」表，每條預期一列，欄位是：預期、實測、成立／不成立。
- PG hot80 吞吐：c50 → c200 → c500 是否遞減
- c200：p95(hot80) ÷ p95(uniform1000) ≥ 10；鎖等待比例 > 50%
- Redis：六格吞吐 max ÷ min ≤ 1.15；p95(hot80) ÷ p95(uniform1000) < 1.2；p95(c500) ÷ p95(c50) 在 5–15
- Redis ÷ PG 吞吐：hot80 ≥ 10；uniform1000 在 2–4
- PG uniform1000 c200 鎖等待「約 10%」：列出實測值
- 判準 1、2、3 照表 5（已有）

### ☑ 12. 文件同步
- `README.md`、`tools/README.md`、`docs/design/run_cell.md`、`docs/design/run_matrix.md`、`docs/design/crash_test.md`、`docs/design/summarize.md`：補上新選項（`--nprod`、`--crosscheck`、`--crash-only`）與新欄位（`mean_ms`、`loss_ratio` 等）。
- 每改完一項在 `docs/decisions.md` 記一筆。

## D. W15 重跑順序（全部改完、煙霧測試通過後）

### ☐ 13. 正式批次
同一個批次資料夾，開跑前先清 Redis 舊 key（第 2 項）、關掉網站與其他連線。`<批次>` 開跑前先定好名稱，每一步都帶同一個 `--out`（不帶的話預設用當天日期，跨午夜會分到兩個資料夾）：
1. 主矩陣＋故障實驗 T＝1、5：`bash run_matrix.sh --out results/<批次>`（約 1 小時 10 分）
2. 工具交叉檢查：`bash run_matrix.sh --out results/<批次> --no-main --no-crash --crosscheck`（第 9 項；只加 `--crosscheck` 會連主矩陣與故障實驗一起重跑，見 D47）
3. 實驗 C：`bash run_matrix.sh --scenarios hot5 --concurrency 200 --no-crash --out results/<批次>`
4. 實驗 D：`bash run_matrix.sh --out results/<批次> --crash-only --crash-t "2 10"`（第 8 項）
5. 實驗 B：`bash run_matrix.sh --out results/<批次> --no-main --no-crash --nprod "1000 2000 4000 10000"`（第 6 項，在 `q01_nprod` 跑）
6. `python3 tools/summarize.py …` 產生摘要，檢查穩定性（第 10 項），超過 1.10 的格子重跑
7. 期末報告、防禦回答稿、README 裡引用的數字全部換成這一批（11/12 那批不當正式數據）
