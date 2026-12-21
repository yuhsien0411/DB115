#!/usr/bin/env python3
"""tx/fsync_check.sh 的摘要：synchronous_commit on／off 的吞吐、延遲、WAL fsync 次數與每次 fsync 合併的 commit 數。

用法（在 project/ 執行）：
  python3 tx/fsync_check_summary.py tx/out/<日期>_fsync_check > tx/out/<日期>_fsync_check/summary.md
報告以 <!-- md: …/summary.md#report --> 引入。本檔只列數字，不下結論。
"""
import argparse
import os
import re
from datetime import datetime, timezone


def cpu_iowait(path, start, seconds):
    """量測期間整機 iowait（%），來源是 fsync_check.sh 每秒取樣的 /proc/stat。"""
    if not os.path.exists(path):
        return None
    win = []
    for line in open(path):
        x = line.split()
        try:
            t = float(x[0])
            j = [int(v) for v in x[2:10]]
        except (ValueError, IndexError):
            continue
        if start - 1 <= t <= start + seconds + 1:
            win.append(j)
    if len(win) < 2:
        return None
    d = [b - a for a, b in zip(win[0], win[-1])]
    return 100 * d[4] / sum(d) if sum(d) > 0 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    a = ap.parse_args()
    text = open(os.path.join(a.dir, "fsync_check.txt"), encoding="utf-8").read()
    runs = []
    for block in text.split("===== ")[1:]:
        m = re.match(r"第 (\d+) 次 synchronous_commit=(\w+) (\w+) c(\d+) FOR UPDATE 開始 (\S+)", block)
        tps = re.search(r"^tps = ([\d.]+)", block, re.M)
        lat = re.search(r"^latency average = ([\d.]+) ms", block, re.M)
        fs = re.search(r"WAL fsync 次數 (\d+)", block)
        if not (m and tps and fs):
            continue
        start = datetime.strptime(m.group(5), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
        runs.append({"rep": int(m.group(1)), "sc": m.group(2), "scen": m.group(3), "conc": int(m.group(4)),
                     "tps": float(tps.group(1)), "lat": float(lat.group(1)) if lat else None, "fsync": int(fs.group(1)),
                     "io": cpu_iowait(os.path.join(a.dir, "cpu_stat.txt"), start, 30)})

    print(f"# synchronous_commit 對照：{a.dir}\n")
    print("每次 30 秒、FOR UPDATE；on／off 交錯各 2 次。每次 fsync 合併的 commit ≈ 成功筆數 ÷ 量測期間 WAL fsync 次數"
          "（pg_stat_wal.wal_sync；off 時 fsync 由背景的 WAL writer 定期做，這一欄沒有意義）。\n")
    print("## 逐次\n")
    print("| 次 | 情境 | synchronous_commit | tps | 平均延遲 ms | WAL fsync 次數 | 每次 fsync 合併的 commit | iowait % |")
    print("|---|---|---|---|---|---|---|---|")
    for r in runs:
        per = r["tps"] * 30 / r["fsync"] if r["fsync"] else None
        print(f"| {r['rep']} | {r['scen']} c{r['conc']} | {r['sc']} | {r['tps']:,.0f} | {r['lat']:.1f} | {r['fsync']:,} | "
              f"{'—' if per is None else f'{per:.1f}'} | {'—' if r['io'] is None else format(r['io'], '.1f')} |")

    print("\n## 報告用\n")
    print("<!-- section: report -->")
    print("<!-- cols: 0.22 0.2 0.2 0.14 0.24 -->")
    print("| 情境（FOR UPDATE） | on：commit 等 fsync（tps，2 次） | off：不等（tps，2 次） | off ÷ on | on 時每次 fsync 合併的 commit |")
    print("|---|---|---|---|---|")
    for scen, conc in sorted({(r["scen"], r["conc"]) for r in runs}):
        on = [r for r in runs if (r["scen"], r["conc"], r["sc"]) == (scen, conc, "on")]
        off = [r for r in runs if (r["scen"], r["conc"], r["sc"]) == (scen, conc, "off")]
        mon = sum(r["tps"] for r in on) / len(on) if on else None
        moff = sum(r["tps"] for r in off) / len(off) if off else None
        per = [r["tps"] * 30 / r["fsync"] for r in on if r["fsync"]]
        print(f"| {scen} c{conc} | {'／'.join(f'{r['tps']:,.0f}' for r in on)} | {'／'.join(f'{r['tps']:,.0f}' for r in off)} | "
              f"{'—' if not (mon and moff) else f'{moff / mon:.2f} 倍'} | {'／'.join(f'{x:.1f}' for x in per) or '—'} |")
    print("<!-- section: end -->")


if __name__ == "__main__":
    main()
