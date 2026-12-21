#!/usr/bin/env python3
"""pgbench 對照交錯重跑（tx/crosscheck.sh）的摘要：python 與 pgbench 逐輪並排、時間順序、pgbench 每秒吞吐。

用法（在 project/ 執行）：
  python3 tx/crosscheck_summary.py tx/out/<日期>_crosscheck --ref tx/out/20261220 > tx/out/<日期>_crosscheck/summary.md
資料夾內是 r<輪>_<python|pgbench>/cost_runs.csv（每次 tx/cost.py 跑一輪）；pgbench 的逐筆紀錄在
r<輪>_pgbench/cost/<run>/pgbench_log*（--keep-logs）。--ref 是正式批次，用來並列當初的數字。
本檔只列數字，不下結論。
"""
import argparse
import csv
import glob
import json
import os
import statistics
from collections import Counter
from datetime import datetime, timedelta, timezone

SHORT = {"nolock": "nolock", "for_update": "FOR UPDATE", "atomic": "原子 UPDATE", "serializable": "SERIALIZABLE"}
TW = timezone(timedelta(hours=8))
# 正式批次裡 pgbench 對得上的那一格，這次留作對照組
CONTROL = ("hot80", 50, "for_update")


def load(path):
    return list(csv.DictReader(open(path))) if os.path.exists(path) else []


def num(x):
    return float(x) if x not in ("", None, "None") else None


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def fmt(x, f="{:,.0f}"):
    return "—" if x is None else f.format(x)


def diff(pg, py):
    return "—" if pg is None or not py else f"{100 * (pg - py) / py:+.0f}%"


def tw(iso):
    return datetime.fromisoformat(iso).astimezone(TW).strftime("%H:%M:%S")


def per_second(rdir):
    """pgbench -l 逐筆紀錄 → 每秒成功筆數（去掉頭尾不完整的秒）。
    每行：client_id transaction_no time script_no time_epoch time_us [retries]；失敗的交易 time 欄不是數字。"""
    c = Counter()
    for path in glob.glob(os.path.join(rdir, "pgbench_log*")):
        for line in open(path):
            x = line.split()
            if len(x) >= 6 and x[2].isdigit():
                c[int(x[4])] += 1
    if len(c) < 3:
        return None
    secs = sorted(c)[1:-1]
    return [c[s] for s in range(secs[0], secs[-1] + 1)]


def cpu_samples(d):
    """cpu_stat.txt：每行 <epoch> cpu user nice system idle iowait irq softirq steal ... procs_running N"""
    out = []
    path = os.path.join(d, "cpu_stat.txt")
    if not os.path.exists(path):
        return out
    for line in open(path):
        x = line.split()
        try:
            t = float(x[0])
            j = [int(v) for v in x[2:10]]
            run = int(x[x.index("procs_running") + 1]) if "procs_running" in x else None
        except (ValueError, IndexError):
            continue
        out.append((t, j, run))
    return out


def cpu_during(samples, start, seconds):
    """量測期間整機 CPU 使用率（%，非 idle／iowait）、steal（%）與平均可執行行程數。"""
    win = [s for s in samples if start - 1 <= s[0] <= start + seconds + 1]
    if len(win) < 2:
        return None
    a, b = win[0][1], win[-1][1]
    d = [y - x for x, y in zip(a, b)]
    tot = sum(d)
    if tot <= 0:
        return None
    busy = tot - d[3] - d[4]
    runs = [s[2] for s in win if s[2] is not None]
    return 100 * busy / tot, 100 * d[7] / tot, (sum(runs) / len(runs) if runs else None), 100 * d[4] / tot


def rdir_of(d, r):
    return os.path.join(d, r["_sub"], "cost", f"r{r['round']}_{r['scenario']}_c{r['conc']}_{r['variant']}")


def wal_waits(rdir):
    """waits_summary.json → 平均每次取樣有幾條連線在 IO:WALSync、LWLock:WALWrite（等 WAL 寫到磁碟）。"""
    path = os.path.join(rdir, "waits_summary.json")
    if not os.path.exists(path):
        return None, None
    w = json.load(open(path))
    n, e = w["samples"], w["by_event_backend_samples"]
    return e.get("IO:WALSync", 0) / n, e.get("LWLock:WALWrite", 0) / n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--ref", help="正式批次資料夾（並列當初 python 中位數與 pgbench 單輪）")
    a = ap.parse_args()

    rows = []
    for path in sorted(glob.glob(os.path.join(a.dir, "r*_*", "cost_runs.csv"))):
        sub = os.path.basename(os.path.dirname(path))
        for r in load(path):
            r["_sub"] = sub
            rows.append(r)
    if not rows:
        print(f"（{a.dir} 裡沒有 r*_*/cost_runs.csv）")
        return
    key = lambda r: (r["scenario"], int(r["conc"]), r["variant"])
    cells = sorted({key(r) for r in rows}, key=lambda k: (k[0], k[1], list(SHORT).index(k[2])))
    rounds = sorted({int(r["round"]) for r in rows})

    ref_py, ref_pg = {}, {}
    if a.ref:
        for r in load(os.path.join(a.ref, "cost_runs.csv")):
            ref_py.setdefault(key(r), []).append(num(r["tps"]))
        for r in load(os.path.join(a.ref, "pgbench", "cost_runs.csv")):
            ref_pg[key(r)] = num(r["tps"])

    print(f"# pgbench 對照交錯重跑：{a.dir}\n")
    starts = sorted(r["started_at"] for r in rows)
    print(f"量測時段（台灣時間）：{datetime.fromisoformat(starts[0]).astimezone(TW):%Y-%m-%d %H:%M}–{tw(starts[-1])}；"
          f"{len(rounds)} 輪，每輪兩種工具各跑一次（奇數輪 python 先、偶數輪 pgbench 先）。"
          f"對照組：{CONTROL[0]} c{CONTROL[1]} {SHORT[CONTROL[2]]}（正式批次兩邊只差 0.4%）。\n")

    print("## 1. 吞吐（tps）並排\n")
    hdr = ["情境／寫法"] + [f"python r{n}" for n in rounds] + [f"pgbench r{n}" for n in rounds] + \
          ["python 中位數", "pgbench 中位數", "差異"]
    if a.ref:
        hdr += ["正式批次 python 中位數", "正式批次 pgbench", "當初差異"]
    print("| " + " | ".join(hdr) + " |")
    print("|" + "---|" * len(hdr))
    for k in cells:
        get = lambda tool, n: next((num(r["tps"]) for r in rows
                                    if key(r) == k and r["tool"] == tool and int(r["round"]) == n), None)
        py = [get("python", n) for n in rounds]
        pg = [get("pgbench", n) for n in rounds]
        mpy, mpg = med(py), med(pg)
        name = f"{k[0]} c{k[1]} {SHORT[k[2]]}" + ("（對照組）" if k == CONTROL else "")
        cols = [name] + [fmt(x) for x in py] + [fmt(x) for x in pg] + [fmt(mpy), fmt(mpg), diff(mpg, mpy)]
        if a.ref:
            rpy, rpg = med(ref_py.get(k, [])), ref_pg.get(k)
            cols += [fmt(rpy), fmt(rpg), diff(rpg, rpy)]
        print("| " + " | ".join(cols) + " |")

    print("\n## 2. 逐次量測（時間順序）\n")
    cpu = cpu_samples(a.dir)
    print("整機 CPU：量測期間 /proc/stat 的使用率（12 核合計，非 idle／iowait）、steal 與平均可執行行程數（tx/crosscheck.sh 每秒取樣）。\n")
    print("WALSync／WALWrite：平均每次取樣有幾條連線在等 WAL fsync（IO:WALSync）或等別人寫完 WAL（LWLock:WALWrite）。\n")
    print("| 開始（台灣） | 輪 | 工具 | 情境／寫法 | tps | 平均延遲 ms | p95 ms | 失敗 | 鎖等待占比 | WALSync | WALWrite | 整機 CPU % | iowait % | steal % | 可執行行程 | 前三名等待 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in sorted(rows, key=lambda r: r["started_at"]):
        aborted = "（中止）" if r.get("aborted") == "1" else ""
        c = cpu_during(cpu, datetime.fromisoformat(r["started_at"]).timestamp(), int(r["duration_s"]))
        cc = [fmt(c[0], "{:.0f}"), fmt(c[3], "{:.1f}"), fmt(c[1], "{:.1f}"), fmt(c[2], "{:.1f}")] if c else ["—"] * 4
        ws, ww = wal_waits(rdir_of(a.dir, r))
        print(f"| {tw(r['started_at'])} | {r['round']} | {r['tool']}{aborted} | {r['scenario']} c{r['conc']} "
              f"{SHORT[r['variant']]} | {fmt(num(r['tps']))} | {fmt(num(r['lat_avg_ms']), '{:.1f}')} | "
              f"{fmt(num(r['p95_ms']), '{:.0f}')} | {r['failed']} | {r['lock_share']} | {fmt(ws, '{:.2f}')} | {fmt(ww, '{:.2f}')} | "
              f"{' | '.join(cc)} | {r['top_waits']} |")

    print("\n## 3. pgbench 每秒成功筆數（逐筆紀錄，去掉頭尾不完整的秒）\n")
    print("看 30 秒內是一直偏低，還是某一段掉下去。\n")
    print("| 輪 | 情境／寫法 | 秒數 | 最低 | 中位數 | 最高 | 前 5 秒平均 | 後 5 秒平均 |")
    print("|---|---|---|---|---|---|---|---|")
    for r in sorted((r for r in rows if r["tool"] == "pgbench"), key=lambda r: r["started_at"]):
        s = per_second(rdir_of(a.dir, r))
        name = f"{r['scenario']} c{r['conc']} {SHORT[r['variant']]}"
        if not s:
            print(f"| {r['round']} | {name} | — | — | — | — | — | — |（沒有逐筆紀錄）")
            continue
        head, tail = s[:5], s[-5:]
        print(f"| {r['round']} | {name} | {len(s)} | {min(s):,} | {statistics.median(s):,.0f} | {max(s):,} | "
              f"{sum(head) / len(head):,.0f} | {sum(tail) / len(tail):,.0f} |")

    # 報告用精簡表（build_tx_report.py 以 <!-- md: …/summary.md#report --> 引入）
    print("\n## 4. 報告用精簡表\n")
    print("<!-- section: report -->")
    print("<!-- cols: 0.22 0.25 0.25 0.12 0.16 -->")
    print("| 情境／寫法 | python 量測端 tps（逐輪） | pgbench tps（逐輪） | 差異（中位數） | 正式批次的差異 |")
    print("|---|---|---|---|---|")
    for k in cells:
        get = lambda tool, n: next((num(r["tps"]) for r in rows
                                    if key(r) == k and r["tool"] == tool and int(r["round"]) == n), None)
        py = [get("python", n) for n in rounds]
        pg = [get("pgbench", n) for n in rounds]
        name = f"{k[0]} c{k[1]} {SHORT[k[2]]}" + ("（對照組）" if k == CONTROL else "")
        ref = diff(ref_pg.get(k), med(ref_py.get(k, []))) if a.ref else "—"
        print(f"| {name} | {'／'.join(fmt(x) for x in py)} | {'／'.join(fmt(x) for x in pg)} | "
              f"{diff(med(pg), med(py))} | {ref} |")

    # 報告用：時間序（看變慢的是一段時間，還是某一種工具）
    print("\n## 5. 報告用時間序表（偏低 = 低於同格 python 三輪中位數的 80%）\n")
    print("<!-- section: timeline -->")
    print("<!-- cols: 0.1 0.09 0.25 0.1 0.12 0.1 0.12 0.12 -->")
    print("| 開始（台灣） | 工具 | 情境／寫法 | tps | 占中位數 | WALSync | WALWrite | iowait % |")
    print("|---|---|---|---|---|---|---|---|")
    pymed = {k: med([num(r["tps"]) for r in rows if key(r) == k and r["tool"] == "python"]) for k in cells}
    for r in sorted(rows, key=lambda r: r["started_at"]):
        k = key(r)
        pct = 100 * num(r["tps"]) / pymed[k] if pymed.get(k) else None
        ws, ww = wal_waits(rdir_of(a.dir, r))
        c = cpu_during(cpu, datetime.fromisoformat(r["started_at"]).timestamp(), int(r["duration_s"]))
        low = "**" if pct is not None and pct < 80 else ""
        print(f"| {tw(r['started_at'])} | {r['tool']} | {k[0]} c{k[1]} {SHORT[k[2]]} | {low}{fmt(num(r['tps']))}{low} | "
              f"{low}{fmt(pct, '{:.0f}%')}{low} | {fmt(ws, '{:.2f}')} | {fmt(ww, '{:.2f}')} | {fmt(c[3] if c else None, '{:.1f}')} |")
    print("<!-- section: end -->")

    if a.ref:
        # 報告用：正式批次的 WAL 等待（pgbench 偏低的那幾次，是否帶著同樣的特徵）
        print("\n## 6. 正式批次的 WAL 等待（python 三輪範圍 vs pgbench 單輪）\n")
        print("<!-- section: ref_wal -->")
        print("<!-- cols: 0.22 0.14 0.13 0.13 0.13 0.12 0.13 -->")
        print("| 情境／寫法 | python tps（3 輪） | python WALSync | python WALWrite | pgbench tps | pgbench WALSync | pgbench WALWrite |")
        print("|---|---|---|---|---|---|---|")
        rp = load(os.path.join(a.ref, "cost_runs.csv"))
        rg = load(os.path.join(a.ref, "pgbench", "cost_runs.csv"))
        rd = lambda base, r: os.path.join(base, "cost", f"r{r['round']}_{r['scenario']}_c{r['conc']}_{r['variant']}")
        rng = lambda xs, f: "—" if not xs else (fmt(min(xs), f) + "–" + fmt(max(xs), f) if fmt(min(xs), f) != fmt(max(xs), f) else fmt(xs[0], f))
        for k in sorted({key(r) for r in rp if r["variant"] in ("for_update", "atomic")},
                        key=lambda k: (k[0], k[1], list(SHORT).index(k[2]))):
            py = [r for r in rp if key(r) == k]
            pw = [wal_waits(rd(a.ref, r)) for r in py]
            g = next((r for r in rg if key(r) == k), None)
            gw = wal_waits(rd(os.path.join(a.ref, "pgbench"), g)) if g else (None, None)
            gt = num(g["tps"]) if g else None
            low = "**" if gt is not None and gt < 0.8 * med([num(r["tps"]) for r in py]) else ""
            print(f"| {k[0]} c{k[1]} {SHORT[k[2]]} | {rng([num(r['tps']) for r in py], '{:,.0f}')} | "
                  f"{rng([w[0] for w in pw], '{:.2f}')} | {rng([w[1] for w in pw], '{:.2f}')} | "
                  f"{low}{fmt(gt)}{low} | {low}{fmt(gw[0], '{:.2f}')}{low} | {low}{fmt(gw[1], '{:.2f}')}{low} |")
        print("<!-- section: end -->")


if __name__ == "__main__":
    main()
