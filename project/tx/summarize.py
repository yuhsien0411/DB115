#!/usr/bin/env python3
"""交易實驗：把一個批次資料夾的 CSV 整理成 Markdown 表格（報告用）。

用法（在 project/ 執行）：python3 tx/summarize.py tx/out/<批次> > tx/out/<批次>/summary.md
每一段以 <!-- section: 名稱 --> 開頭，報告原稿用 <!-- md: {DATA}/summary.md#名稱 --> 引入
（tools/build_tx_report.py 會展開），數字永遠和資料夾裡的 CSV 一致。
段落：timeline_A～D（兩條 session 時序節錄）、oversell（壓測正確性）、cost（代價，python 量測端）、
      cost_rounds（逐輪）、errors（錯誤訊息）、crosscheck（pgbench 對照）、meta（量測條件）。
"""
import csv
import json
import os
import re
import statistics
import sys
from datetime import datetime

NAMES = {"nolock": "nolock（拿掉 FOR UPDATE）", "for_update": "修法一 FOR UPDATE",
         "atomic": "修法二 原子 UPDATE", "serializable": "修法三 SERIALIZABLE"}
SHORT = {"nolock": "nolock", "for_update": "FOR UPDATE", "atomic": "原子 UPDATE", "serializable": "SERIALIZABLE"}
ORDER = list(NAMES)


def load(path):
    return list(csv.DictReader(open(path))) if os.path.exists(path) else []


def f(x):
    return float(x) if x not in ("", None, "None") else None


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def rng(xs, fmt="{:,.0f}"):
    xs = [x for x in xs if x is not None]
    if not xs:
        return "—"
    m = statistics.median(xs)
    if len(xs) == 1:
        return fmt.format(m)
    return f"{fmt.format(m)}（{fmt.format(min(xs))}–{fmt.format(max(xs))}）"


def section(name):
    print(f"\n<!-- section: {name} -->")


LINE = re.compile(r"^(\d\d:\d\d:\d\d\.\d{3})  (\S+)\s+([>|#!]) ?(.*)$")


def timelines(path):
    """two_sessions.txt → 每個情境一張「時間｜S1｜S2」表（只留關鍵步驟；完整原始輸出在附錄）。"""
    if not os.path.exists(path):
        section("timeline_A")
        print("（沒有 two_sessions.txt）")
        return
    scen, rows, t0, pids = None, [], None, {}

    def flush():
        if scen is None:
            return
        section(f"timeline_{scen}")
        print("<!-- cols: 0.14 0.43 0.43 -->")
        print("| 時間（相對） | S1 | S2 |")
        print("|---|---|---|")
        for t, who, text in rows:
            cell = text.replace("|", "／")
            if who in ("S1", "S2"):
                print(f"| {t} | {cell if who == 'S1' else ''} | {cell if who == 'S2' else ''} |")
            else:
                print(f"| {t} | {cell} | |")

    for raw in open(path, encoding="utf-8"):
        raw = raw.rstrip("\n")
        m = re.match(r"===== 情境 (\w)：", raw)
        if m:
            flush()
            scen, rows, t0, pids = m.group(1), [], None, {}
            continue
        m = LINE.match(raw)
        if not m or scen is None:
            continue
        ts, who, mark, text = m.groups()
        t = datetime.strptime(ts, "%H:%M:%S.%f")
        if who in ("S1", "S2") and t0 is None:
            t0 = t
        rel = f"+{(t - t0).total_seconds() * 1000:,.0f} ms" if t0 else ""
        if who in ("S1", "S2"):
            if mark == ">":
                if text.startswith("  ") or text.startswith("INSERT INTO order_items"):
                    continue
                if text.startswith("INSERT INTO orders"):
                    text = "寫訂單（INSERT orders、order_items）"
                rows.append((rel, who, f"`{text}`" if not text.startswith("寫訂單") else text))
            elif mark == "|":
                x = text.strip()
                if re.fullmatch(r"-?\d+", x):
                    rows.append((rel, who, f"→ 讀到 stock = {x}"))
                elif re.match(r"(UPDATE \d+|COMMIT|ERROR:.*)$", x):
                    rows.append((rel, who, f"→ {x}"))
                elif x.startswith("Time:"):
                    ms = float(x.split()[1])
                    if ms > 100:
                        rows.append((rel, who, f"（這句等了 {ms:,.0f} ms）"))
            elif mark == "!" and "被擋住，還在等" in text:
                rows.append((rel, who, "（1 秒沒有回應：被擋住）"))
        elif who == "監看" and mark == "|" and "tx_S" in text:
            c = [x.strip() for x in text.split("|")]
            pids[c[0][3:]] = c[1]
            if c[3] == "Lock":
                by = c[5].strip("{}")
                owner = next((k for k, v in pids.items() if v == by), "?")
                rows.append((rel, c[0][3:], f"〔第三條連線查 pg_stat_activity〕{c[0][3:]} 在等 {c[3]}:{c[4]}，"
                                            f"blocked_by = {c[5]}（{owner} 的 pid）"))
        elif who == "結果" and mark == "|" and re.match(r"\s*-?\d+\s*\|", text):
            c = [x.strip() for x in text.split("|")]
            rows.append((rel, "結果", f"〔結果〕庫存 {c[0]}、成立 {c[1]} 張訂單（賣出 {c[2]} 件）"))
    flush()


def oversell(rows):
    section("oversell")
    if not rows:
        print("（沒有 oversell.csv）")
        return
    by = {}
    for r in rows:
        by.setdefault((int(r["buyers"]), r["variant"]), []).append(r)
    print("<!-- cols: 0.2 0.16 0.16 0.12 0.18 0.18 -->")
    print("| 寫法 | 每回合成立訂單 | 每回合最後庫存 | 正確回合 | 序列化失敗／回合（重試） | 全部完成 ms，中位數（範圍） |")
    print("|---|---|---|---|---|---|")
    for (n, v), rs in sorted(by.items(), key=lambda kv: (kv[0][0], ORDER.index(kv[0][1]))):
        rs.sort(key=lambda r: int(r["round"]))
        other = sum(int(r["errors"]) for r in rs)
        ser = [int(r["ser_fail"]) for r in rs]
        print(f"| {NAMES[v]}（{n} 人搶 {rs[0]['stock_initial']} 件） | {'、'.join(r['db_orders'] for r in rs)} | "
              f"{'、'.join(r['db_stock_final'] for r in rs)} | {sum(int(r['correct']) for r in rs)}/{len(rs)} | "
              f"{rng(ser)}{'；其他錯誤共 ' + str(other) + ' 人' if other else ''} | "
              f"{rng([f(r['elapsed_ms']) for r in rs])} |")
    msgs = {}
    for r in rows:
        for part in filter(None, (r.get("error_messages") or "").split("；")):
            m, _, n = part.rpartition(" ×")
            msgs[(r["variant"], m)] = msgs.get((r["variant"], m), 0) + int(n)
    for (v, m), n in msgs.items():
        print(f"\n{NAMES[v]} 的其他錯誤（不重試，全部回合合計 {n} 人）：`{m}`")


def cost(rows):
    section("cost")
    if not rows:
        print("（沒有 cost_runs.csv）")
        return
    cells = []
    for r in rows:
        k = (r["scenario"], int(r["conc"]))
        if k not in cells:
            cells.append(k)
    print("<!-- cols: 0.17 0.17 0.11 0.11 0.11 0.11 0.11 0.11 -->")
    print("| 情境／寫法 | 吞吐 tps，中位數（範圍） | 相對 nolock | 相對 FOR UPDATE | 失敗率 | 重試過的交易 | p95 ms | 鎖等待占比 |")
    print("|---|---|---|---|---|---|---|---|")
    for scen, conc in cells:
        sub = [r for r in rows if r["scenario"] == scen and int(r["conc"]) == conc]
        tps = {v: med([f(r["tps"]) for r in sub if r["variant"] == v]) for v in ORDER}
        for v in ORDER:
            rs = [r for r in sub if r["variant"] == v]
            if not rs:
                continue
            rel = lambda base: f"{100 * tps[v] / tps[base]:.0f}%" if tps.get(base) else "—"  # noqa: E731
            print(f"| {scen} c{conc}：{SHORT[v]} | {rng([f(r['tps']) for r in rs])} | {rel('nolock')} | {rel('for_update')} | "
                  f"{rng([f(r['fail_pct']) for r in rs], '{:.1f}%')} | {rng([f(r['retried_pct']) for r in rs], '{:.1f}%')} | "
                  f"{rng([f(r['p95_ms']) for r in rs])} | {rng([100 * f(r['lock_share']) for r in rs], '{:.0f}%')} |")
    section("cost_rounds")
    print("<!-- cols: 0.06 0.16 0.09 0.09 0.09 0.09 0.42 -->")
    print("| 輪 | 情境／寫法 | tps | 失敗率 | p95 ms | 量測端 CPU | 前三名等待事件（取樣占比） |")
    print("|---|---|---|---|---|---|---|")
    for r in sorted(rows, key=lambda r: (r["scenario"], int(r["conc"]), ORDER.index(r["variant"]), int(r["round"]))):
        print(f"| {r['round']} | {r['scenario']} c{r['conc']} {SHORT[r['variant']]} | {f(r['tps']):,.0f} | {f(r['fail_pct']):.1f}% | "
              f"{r['p95_ms']} | {r.get('client_cpu') or '—'} | {r['top_waits']} |")
    section("errors")
    agg = {}
    for r in rows:
        if r.get("error_messages"):
            for part in r["error_messages"].split("；"):
                msg, _, n = part.rpartition(" ×")
                msg = re.sub(r"(updating member):.*", r"\1", msg)
                key = (r["scenario"], int(r["conc"]), r["variant"], msg)
                agg[key] = agg.get(key, 0) + int(n or 0)
    fails = {}
    for r in rows:
        k = (r["scenario"], int(r["conc"]), r["variant"])
        a = fails.setdefault(k, [0, 0, 0, 0])
        for i, c in enumerate(("failed_ser", "failed_deadlock", "failed_other", "txns")):
            a[i] += int(r[c] or 0)
    print("<!-- cols: 0.2 0.14 0.14 0.14 0.38 -->")
    print("| 情境／寫法 | 重試 10 次仍序列化失敗 | 重試 10 次仍死結 | 其他錯誤（不重試） | 其他錯誤的訊息（全部輪次合計） |")
    print("|---|---|---|---|---|")
    for (scen, conc, v), (fs, fd, fo, _) in sorted(fails.items(), key=lambda kv: (kv[0][0], kv[0][1], ORDER.index(kv[0][2]))):
        if fs or fd or fo:
            msgs = "；".join(f"{m}（{n}）" for (s2, c2, v2, m), n in agg.items() if (s2, c2, v2) == (scen, conc, v))
            print(f"| {scen} c{conc} {SHORT[v]} | {fs:,} | {fd:,} | {fo:,} | {msgs or '—'} |")


def crosscheck(py, pg):
    section("crosscheck")
    if not pg:
        print("（沒有 pgbench/cost_runs.csv）")
        return
    print("<!-- cols: 0.24 0.2 0.2 0.12 0.24 -->")
    print("| 情境／寫法 | python 量測端 tps（中位數） | pgbench tps | 差異 | pgbench 是否跑完 |")
    print("|---|---|---|---|---|")
    for r in sorted(pg, key=lambda r: (r["scenario"], int(r["conc"]), ORDER.index(r["variant"]), int(r["round"]))):
        p = med([f(x["tps"]) for x in py if (x["scenario"], x["conc"], x["variant"]) == (r["scenario"], r["conc"], r["variant"])])
        g = f(r["tps"])
        diff = f"{100 * (g - p) / p:+.0f}%" if p and g and r["aborted"] == "0" else "—"
        done = "跑完" if r["aborted"] == "0" else "中止：" + (r["error_messages"].split("ERROR:")[-1].split("×")[0].strip()[:60])
        ps = f"{p:,.0f}" if p is not None else "—"
        print(f"| {r['scenario']} c{r['conc']} {SHORT[r['variant']]}（第 {r['round']} 輪） | {ps} | {g:,.0f} | {diff} | {done} |")


def meta(d):
    section("meta")
    p = os.path.join(d, "cost_meta.json")
    if not os.path.exists(p):
        print("（沒有 cost_meta.json）")
        return
    m = json.load(open(p))
    a = m["args"]
    print(f"- 量測開始 {m['started_at']}，程式版本 commit {m['commit']}，CPU {m['cpu_count']} 核")
    print(f"- PostgreSQL {m['pg'].get('server_version')}：max_connections {m['pg'].get('max_connections')}、"
          f"shared_buffers {m['pg'].get('shared_buffers')}（8 kB 頁）、max_pred_locks_per_transaction "
          f"{m['pg'].get('max_pred_locks_per_transaction')}、synchronous_commit {m['pg'].get('synchronous_commit')}")
    print(f"- 代價量測：{'、'.join(a['cells'])}；每格四種寫法 × {a['rounds']} 輪 × {a['duration']} 秒，暖機 {a['warmup']} 秒；"
          f"重試上限 {a['max_tries']} 次；量測端 {a['tool']}（{a.get('procs', 1)} 個行程）；庫存 {a['stock']:,}")


def main():
    d = sys.argv[1]
    py = load(os.path.join(d, "cost_runs.csv"))
    print(f"<!-- 由 tx/summarize.py 產生，來源 {d} -->")
    meta(d)
    timelines(os.path.join(d, "two_sessions.txt"))
    oversell(load(os.path.join(d, "oversell.csv")))
    cost(py)
    crosscheck(py, load(os.path.join(d, "pgbench", "cost_runs.csv")))


if __name__ == "__main__":
    main()
