# 矩陣執行器 `run_matrix.sh`

一個指令跑完正式實驗：主矩陣 → 遺失視窗實驗 → 摘要。每格仍由 [`run_cell.py`](run_cell.md) 執行與對帳，本腳本只負責排順序與記錄。

## 預設內容
| 部分 | 內容 | 時間 |
|---|---|---|
| 主矩陣 | 輪次 1–3 × 併發 50／200／500 × hot80／uniform1000 × PG（pgbench）／Redis（T=5）＝ 36 格，每格暖機 30 秒＋正式 60 秒 | 約 1 小時 |
| 遺失視窗 | `crash_test.py` T=1、5 各 3 次（200 併發），每次以 `--repeat 1..N` 分別呼叫（D29） | 約 2 分鐘 |
| 摘要 | `tools/summarize.py --dir <批次> --out <批次>/summary.md` | 數秒 |

| 工具交叉檢查（`--crosscheck`） | loader 打 PG：c200 × hot80／uniform1000 × 輪次 1–3，每格前 VACUUM `q01` | 約 9 分鐘 |
| 實驗 B（`--nprod "1000 2000 4000 10000"`） | `q01_nprod`，PG（pgbench）c200 × 4 個 N × 輪次 1–3，每格前 VACUUM `q01_nprod` | 約 18 分鐘 |

後兩項預設不跑。執行順序固定是：主矩陣 → 交叉檢查 → 實驗 B → 故障實驗 → 摘要；`--no-main` 跳過主矩陣，`--crash-only` 只跑故障實驗（D46）。實驗 C（hot5）沿用主矩陣迴圈：`--scenarios hot5 --concurrency 200 --no-crash`。實驗 D：`--crash-only --crash-t "2 10"`。

順序是「輪次 → 併發 → 流量 → 方案」由外到內，同一個條件的 PG 與 Redis 相鄰執行。每組交替先跑哪個方案（第 1 組 PG 先、第 2 組 Redis 先……，預設 18 組正好各半），機器狀態的漂移就不會固定落在同一邊（T7 #11）。

## 開跑前（D26）
以矩陣中最大的併發數執行 [`tools/preflight.py`](preflight.md)：確認 PG、Redis 沒有其他連線，沒有殘留行程或網站，名額與 `ulimit -n` 夠用。給了 `--close-others` 就代為斷開連線（不砍行程）。沒通過就整批不開始，結束碼 1。

## 每格之前
- `VACUUM (ANALYZE) products`（對該格的資料庫：主矩陣與交叉檢查是 `q01`，實驗 B 是 `q01_nprod`）：熱門商品的列每秒被更新上千次，舊版本會累積。不清的話，後跑的格子會被先跑的拖慢，順序就成了干擾變因（D24）。VACUUM 只能清掉沒人還看得到的舊版本，也不會把表縮回原大小，所以這是降低、不是消除順序效應。VACUUM 失敗時照跑，但該格 notes 會加 `vacuum_failed`。
- 檢查有沒有殘留的 `load.py`、`flush_worker`、`pgbench`、`crash_test.py`。每格之前都查，不只開頭；有就**中止整批**，不代為砍掉不明行程，因為殘留負載會汙染之後每一格（[run_cell.md](run_cell.md) 的已知限制，T7 #3）。

## 失敗處理
任一格結束碼不為 0 時，記在 log 並繼續下一格，結束時印出失敗的指令數。那一格是否可用，由 `runs.csv` 的 notes 判斷（`RUN VOID`、`COUNT MISMATCH`），摘要會自動排除，並列出輪數不足的格。連線名額不足時 `run_cell.py` 不會寫入任何列，log 會有 `EXIT 1`，要補跑那一格。

| 結束碼 | 意義 |
|---|---|
| 0 | 跑完且摘要產生成功（個別格是否有效看 notes） |
| 1 | 有殘留行程，或開跑前確認沒通過，整批中止 |
| 3 | 摘要產生失敗；`summary.md` 不是這一批的結果 |
| 64 | 未知參數 |

## 煙霧模式 `--smoke`
暖機 1 秒、正式 3 秒，故障實驗 20 併發、`--kill-after 2` 各 1 次，預設寫到 `results/_smoke/`（給了 `--out` 就寫到該處），摘要用 `--duration any`。只用來確認流程能跑通，不是正式數據。

## 輸出
全部寫在同一個批次資料夾 `results/<開跑當天日期>/`（D39；`--out` 可指定）：
- `matrix_<時間>.log`：每個指令的開始、結束碼。
- 各格的 `<run_id>/`、`runs.csv`、`failures.csv`。
- `summary.md`。

一般執行的 RUN／EXIT 紀錄加入 `[目前/總數]`，EXIT 另印完成百分比。總數按輪次 × 併發 × 流量 × 方案，加上交叉檢查、實驗 B 的格數與實際的故障實驗呼叫數；失敗指令也算已完成執行，100% 不代表全部通過。摘要另行執行，不計入百分比。個別測試在互動終端機另以 stderr 顯示旋轉圖示及已用時間；轉存 stderr 時不產生動畫控制碼。`--dry-run` 不增加進度紀錄。

## 注意
- 跑之前停掉網站、關掉 psql 與資料庫瀏覽工具（見 README）。也可以加 `--close-others`。網站沒停的話，開跑前確認一定不會通過，因為它的連線池會重連。
- 正式數據由組員親自執行（README 的分工），AI 只做煙霧測試。

## CLI
見 [interfaces.md §6](../interfaces.md#6-腳本-cli)。
