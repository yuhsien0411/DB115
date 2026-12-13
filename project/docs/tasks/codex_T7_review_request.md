# T7 審查請求：run_matrix.sh、tools/summarize.py（D23、D24）

派工：Claude（PM），2026-10-24。模式：只審查（D7 流程，程式碼經 stdin 提供，不讀寫檔案）。

## 背景
題目要求：兩方案在 50／200／500 併發的吞吐與 p95；PG 鎖競爭代價＝「集中打 5 件熱門」與「平均打散 1000 件」兩組的 p95 差；壓測中取樣 pg_stat_activity 看 Lock／transactionid 出現頻率（取樣不是時間）；Redis 回寫間隔內中斷少算多少。
本次新增 `run_matrix.sh`（依序跑矩陣＋故障實驗＋摘要）與 `tools/summarize.py`（從 runs.csv／failures.csv／每輪 waits.csv 算四張表）。

## 請檢查
1. 統計正確性：中位數、p95 差值（先各自取中位數再相減）、取樣頻率的分母（waits_summary.json 的 samples；沒有 active 連線的取樣不會在 waits.csv 留列）。
2. 排除規則：notes 含 RUN VOID／MISMATCH 的列排除；是否還有其他該排除的情況。
3. failures.csv notes 的解析是否脆弱。
4. run_matrix.sh：殘留行程檢查、set -u 與空陣列、失敗時繼續、VACUUM 是否合理。
5. 報告說法是否有誤（取樣 vs 時間、HOT update、翻盤條件）。

只回報發現，依嚴重度排序，每項附具體情境。不要修改任何檔案。
