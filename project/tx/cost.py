#!/usr/bin/env python3
"""交易實驗（說明書五.8）：修好之後的代價——吞吐量、失敗率、重試率、p95、鎖等待（跑在 q01_tx）。

四種寫法跑同一份下單工作負載（只換呼叫的函式；serializable 連 SQL 都不換，只把連線的預設級別改成
SERIALIZABLE，來回次數與其他寫法相同）：
  nolock（基準，會超賣）／for_update（修法一）／atomic（修法二）／serializable（修法三）
工作負載與 pg/order_tx.sql 相同：1–3 個品項、每項 1–2 件、顧客 1–50000；
hot80 = 80% 的商品落在 1–5，uniform = 1–1000 均勻。庫存設為 1 億，量測期間不會賣光，
量到的只有並行控制本身的代價（不會有「售完被拒」混進失敗率）。

量測工具 --tool：
  python（預設）：本檔的 asyncpg 封閉迴圈，每條連線做完一筆才送下一筆（同 pgbench）；連線分給 --procs 個行程。
      40001（序列化失敗）、40P01（死結）整筆重試，最多 --max-tries 次（同 pgbench 的 --max-tries）；
      其他錯誤不重試、記為失敗並照實記下 SQLSTATE 與訊息，量測繼續。
  pgbench：交叉檢查用。pgbench 16 遇到不可重試的錯誤會中止該 client（沒有「略過錯誤繼續」的選項）；
      SERIALIZABLE 在 hot80 下會出現 PostgreSQL 內部錯誤 XX000（見報告），所以 serializable 只能用 python 量。
      中止的那次照樣記一列（aborted=1）並保留原始輸出。

每一格（情境 × 併發）先全部暖機一次（不記錄）；之後每一輪、每一格依序輪換四種寫法的先後，每次量測前：
tx_reset（清掉實驗訂單、庫存 1 億）→ VACUUM (ANALYZE) → CHECKPOINT。
量測期間每 100 ms 取樣 pg_stat_activity（pg/sample_waits.py），算鎖等待占比與最常見的等待事件。

用法（在 project/ 執行）：
  python3 tx/cost.py --out tx/out/<批次>                   # 預設：hot80 c50、hot80 c200、uniform c200；3 輪 × 30 秒
  python3 tx/cost.py --out tx/out/<批次>/pgbench --tool pgbench --rounds 1 --variants nolock for_update atomic
  python3 tx/cost.py --out ... --cells hot80:200 --rounds 1 --duration 5 --warmup 3   # 煙霧測試
  python3 tx/cost.py --out ... --rounds 1 --first-round 2   # 只跑第 2 輪（種子與輪換同正式第 2 輪）；見 tx/crosscheck.sh
輸出：<out>/cost_runs.csv、<out>/cost_raw.txt（每次量測的原始摘要）、<out>/cost/<run>/（取樣與 pgbench 原始檔）
"""
import argparse
import asyncio
import csv
import glob
import json
import math
import multiprocessing as mp
import os
import random
import re
import signal
import subprocess
import time
from collections import Counter
from datetime import datetime

import asyncpg

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
VARIANTS = {
    "nolock": ("place_order_nolock", None),
    "for_update": ("place_order", None),
    "atomic": ("place_order_atomic", None),
    "serializable": ("place_order_nolock", "serializable"),
}
RETRYABLE = {"40001": "ser", "40P01": "deadlock"}
UNIFORM_SQL = r"""-- 均勻：1–3 個品項，商品 1–1000 均勻，每項數量 1–2（與 hot80 只差商品分布）
\set customer random(1, 50000)
\set n random(1, 3)
\set p1 random(1, 1000)
\set p2 random(1, 1000)
\set p3 random(1, 1000)
\set q1 random(1, 2)
\set q2 random(1, 2)
\set q3 random(1, 2)
SELECT place_order(:customer, (ARRAY[:p1, :p2, :p3])[1:(:n)], (ARRAY[:q1, :q2, :q3])[1:(:n)]);
"""
PGBENCH = {
    "txns": r"number of transactions actually processed: (\d+)",
    "failed": r"number of failed transactions: (\d+)",
    "failed_ser": r"number of serialization failures: (\d+)",
    "failed_deadlock": r"number of deadlock failures: (\d+)",
    "retried_txns": r"number of transactions retried: (\d+)",
    "total_retries": r"total number of retries: (\d+)",
    "lat_avg_ms": r"latency average = ([\d.]+) ms",
    "tps": r"tps = ([\d.]+) \(without initial connection time\)",
}


def norm_err(msg, n=90):
    """錯誤訊息歸類：去掉 XX000 的 MultiXact 成員清單（「: 0 4[…]」每次不同）與長數字。"""
    msg = re.sub(r"(updating member):.*", r"\1", msg)
    return re.sub(r"[0-9]{5,}", "N", msg)[:n]


def psql(db, *sqls):
    cmd = ["psql", "-X", "-q", "-At", "-v", "ON_ERROR_STOP=1", "-d", db]
    for s in sqls:
        cmd += ["-c", s]
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()


def reset(db, stock):
    psql(db, f"CALL tx_reset({stock})", "VACUUM (ANALYZE) products, orders, order_items", "CHECKPOINT")


def counters(db):
    a, b = psql(db, "SELECT xact_commit, xact_rollback, deadlocks FROM pg_stat_database WHERE datname = current_database()",
                "SELECT checkpoints_timed + checkpoints_req FROM pg_stat_bgwriter").splitlines()
    c, rb, dl = (int(x) for x in a.split("|"))
    return {"commit": c, "rollback": rb, "deadlocks": dl, "checkpoints": int(b)}


def nearest_rank(xs, q):
    xs = sorted(xs)
    return xs[max(0, math.ceil(q * len(xs)) - 1)] if xs else None


# ---------------- python 封閉迴圈 ----------------
def gen_order(rng, scen):
    n = rng.randint(1, 3)
    if scen == "hot80":
        pids = [rng.randint(1, 5) if rng.randint(1, 100) <= 80 else rng.randint(6, 1000) for _ in range(n)]
    else:
        pids = [rng.randint(1, 1000) for _ in range(n)]
    return rng.randint(1, 50000), pids, [rng.randint(1, 2) for _ in range(n)]


async def _drive_part(db, duration, max_tries, scen, fn, iso, n, seed, t_start_wall):
    """一個行程內的 n 條連線；所有行程用同一個牆上時間開始與結束。"""
    settings = {"default_transaction_isolation": iso} if iso else {}
    conns = await asyncio.gather(*(asyncpg.connect(database=db, server_settings=settings) for _ in range(n)))
    stmts = await asyncio.gather(*(c.prepare(f"SELECT {fn}($1, $2::int[], $3::int[])") for c in conns))
    st, errors, lat = Counter(), Counter(), []
    t_start = time.perf_counter() + (t_start_wall - time.time())
    deadline = t_start + duration

    async def worker(stmt, rng):
        await asyncio.sleep(max(0.0, t_start - time.perf_counter()))
        while time.perf_counter() < deadline:
            args = gen_order(rng, scen)
            t0 = time.perf_counter()
            tries, outcome, last_err = 0, None, ""
            while outcome is None:
                tries += 1
                try:
                    await stmt.fetchval(*args)
                    outcome = "ok"
                except asyncpg.PostgresError as e:
                    kind = RETRYABLE.get(e.sqlstate)
                    if kind:
                        st[f"n_{kind}"] += 1
                        if tries >= max_tries:
                            outcome = f"failed_{kind}"
                    else:
                        # 只留第一行；XX000 後面的成員清單每次不同，去掉才能歸成同一類
                        msg = norm_err(str(e).splitlines()[0])
                        last_err = f"{e.sqlstate} {msg}"
                        outcome = "failed_other"
            t1 = time.perf_counter()
            if t1 > deadline:  # 和 pgbench -T 一樣，只算時間內完成的
                break
            st[outcome] += 1
            if outcome == "failed_other":
                errors[last_err] += 1
            if tries > 1:
                st["retried_txns"] += 1
                st["total_retries"] += tries - 1
            if outcome == "ok":
                lat.append((t1 - t0) * 1000)

    cpu0 = time.process_time()
    await asyncio.gather(*(worker(s, random.Random(seed * 100003 + i)) for i, s in enumerate(stmts)))
    cpu = time.process_time() - cpu0
    await asyncio.gather(*(c.close() for c in conns))
    return dict(st), dict(errors), lat, cpu


def _part(args):
    return asyncio.run(_drive_part(*args))


def drive_python(a, scen, conc, variant, seed):
    """把 conc 條連線平均分給 --procs 個行程（避免量測端單核成為瓶頸），彙總結果。"""
    fn, iso = VARIANTS[variant]
    procs = max(1, min(a.procs, conc))
    sizes = [conc // procs + (i < conc % procs) for i in range(procs)]
    t_start_wall = time.time() + 1.0 + conc / 100  # 留時間給各行程建連線
    jobs = [(a.db, a.duration, a.max_tries, scen, fn, iso, n, seed * 10 + i, t_start_wall) for i, n in enumerate(sizes)]
    with mp.get_context("spawn").Pool(procs) as pool:
        parts = pool.map(_part, jobs)
    st, errors, lat, cpus = Counter(), Counter(), [], []
    for s, e, l, c in parts:
        st.update(s)
        errors.update(e)
        lat.extend(l)
        cpus.append(c / (a.duration + 0.2))
    ok = st["ok"]
    failed = st["failed_ser"] + st["failed_deadlock"] + st["failed_other"]
    return {
        "tps": round(ok / a.duration, 1), "txns": ok, "failed": failed,
        "failed_ser": st["failed_ser"], "failed_deadlock": st["failed_deadlock"], "failed_other": st["failed_other"],
        "ser_errors": st["n_ser"], "deadlock_errors": st["n_deadlock"],
        "retried_txns": st["retried_txns"], "total_retries": st["total_retries"],
        "lat_avg_ms": round(sum(lat) / len(lat), 3) if lat else None,
        "p95_ms": round(nearest_rank(lat, 0.95), 2) if lat else None,
        # 量測端最忙那個行程的 CPU 使用率（1.0 = 一整個核心滿載；接近 1 代表量測端可能是瓶頸）
        "client_cpu": round(max(cpus), 2), "aborted": 0,
        "error_messages": "；".join(f"{m} ×{n}" for m, n in errors.most_common()),
    }


# ---------------- pgbench（交叉檢查） ----------------
def make_scripts(out):
    base = open(os.path.join(ROOT, "pg", "order_tx.sql"), encoding="utf-8").read()
    assert base.count("SELECT place_order(") == 1, "pg/order_tx.sql 的格式和預期不同"
    sdir = os.path.join(out, "cost", "scripts")
    os.makedirs(sdir, exist_ok=True)
    paths = {}
    for scen, text in (("hot80", base), ("uniform", UNIFORM_SQL)):
        for v, (fn, _) in VARIANTS.items():
            p = os.path.join(sdir, f"{scen}_{v}.sql")
            open(p, "w", encoding="utf-8").write(text.replace("SELECT place_order(", f"SELECT {fn}("))
            paths[(scen, v)] = p
    return paths


def pgbench_cmd(a, script, conc, seconds, log_prefix=None):
    cmd = ["pgbench", "-n", "-c", str(conc), "-j", str(min(conc, a.jobs)), "-T", str(seconds),
           "--max-tries", str(a.max_tries), "--failures-detailed", "-f", script]
    if log_prefix:
        cmd += ["-l", "--log-prefix", log_prefix]
    return cmd + [a.db]


def pg_env(variant):
    env = dict(os.environ)
    if VARIANTS[variant][1]:
        env["PGOPTIONS"] = f"-c default_transaction_isolation={VARIANTS[variant][1]}"
    return env


def drive_pgbench(a, scripts, scen, conc, variant, rdir):
    prefix = os.path.join(rdir, "pgbench_log")
    cmd = pgbench_cmd(a, scripts[(scen, variant)], conc, a.duration, prefix)
    r = subprocess.run(cmd, capture_output=True, text=True, env=pg_env(variant))
    open(os.path.join(rdir, "pgbench_stdout.txt"), "w").write(r.stdout)
    open(os.path.join(rdir, "pgbench_stderr.txt"), "w").write(r.stderr)
    v = {k: (float(m.group(1)) if (m := re.search(p, r.stdout)) else 0.0) for k, p in PGBENCH.items()}
    lat = []
    for path in glob.glob(prefix + "*"):
        for line in open(path):
            x = line.split()
            if len(x) >= 6 and x[2].isdigit():  # 失敗的交易這一欄是 serialization／deadlock／failed
                lat.append(int(x[2]) / 1000)
        if not a.keep_logs:
            os.remove(path)
    errs = Counter(norm_err(re.sub(r"client \d+ script", "client N script", ln), 140)
                   for ln in r.stderr.splitlines() if "ERROR" in ln)
    return {
        "tps": round(v["tps"], 1), "txns": int(v["txns"]), "failed": int(v["failed"]),
        "failed_ser": int(v["failed_ser"]), "failed_deadlock": int(v["failed_deadlock"]), "failed_other": 0,
        "ser_errors": None, "deadlock_errors": None,
        "retried_txns": int(v["retried_txns"]), "total_retries": int(v["total_retries"]),
        "lat_avg_ms": v["lat_avg_ms"], "p95_ms": round(nearest_rank(lat, 0.95), 2) if lat else None,
        "client_cpu": None, "aborted": int(r.returncode != 0),
        "error_messages": "；".join(f"{m} ×{n}" for m, n in errs.most_common()),
    }, cmd, r.stdout


# ---------------- 一次量測 ----------------
def run_one(a, scripts, scen, conc, variant, rnd, raw):
    name = f"r{rnd}_{scen}_c{conc}_{variant}"
    rdir = os.path.join(a.out, "cost", name)
    os.makedirs(rdir, exist_ok=True)
    reset(a.db, a.stock)
    before = counters(a.db)
    sampler = subprocess.Popen(["python3", os.path.join(ROOT, "pg", "sample_waits.py"), "--db", a.db,
                                "--out", rdir, "--every", "0.1"], stdout=subprocess.DEVNULL)
    time.sleep(0.3)
    started = datetime.now().astimezone()
    if a.tool == "python":
        res = drive_python(a, scen, conc, variant, seed=rnd * 1000 + conc)
        cmd, out = None, None
    else:
        res, cmd, out = drive_pgbench(a, scripts, scen, conc, variant, rdir)
    sampler.send_signal(signal.SIGTERM)
    sampler.wait(timeout=30)
    after = counters(a.db)
    w = json.load(open(os.path.join(rdir, "waits_summary.json")))
    tot = sum(w["by_event_backend_samples"].values())
    ev = [(k, n) for k, n in w["by_event_backend_samples"].items() if not k.startswith("none")]
    attempts = res["txns"] + res["failed"] + res["total_retries"]
    done = res["txns"] + res["failed"]
    row = {
        "tool": a.tool, "round": rnd, "scenario": scen, "conc": conc, "variant": variant,
        "started_at": started.isoformat(timespec="seconds"), "duration_s": a.duration, **res,
        # 失敗率：沒成功的交易 ÷ 結束的交易；重試率：重試過的交易 ÷ 結束的交易；白做率：被中止的嘗試 ÷ 所有嘗試
        "fail_pct": round(100 * res["failed"] / max(1, done), 3),
        "retried_pct": round(100 * res["retried_txns"] / max(1, done), 3),
        "wasted_pct": round(100 * (res["total_retries"] + res["failed"]) / max(1, attempts), 3),
        "lock_share": w["share_active_backends_on_lock"],
        "top_waits": "；".join(f"{k} {100 * n / tot:.0f}%" for k, n in ev[:3]) if tot else "",
        "db_rollback": after["rollback"] - before["rollback"], "db_deadlocks": after["deadlocks"] - before["deadlocks"],
        "checkpoints": after["checkpoints"] - before["checkpoints"],
        "min_stock": int(psql(a.db, "SELECT min(stock) FROM products")),
    }
    raw.write(f"\n===== {name}（{a.tool}）開始 {row['started_at']}\n")
    if cmd:
        pre = f"PGOPTIONS='{pg_env(variant)['PGOPTIONS']}' " if VARIANTS[variant][1] else ""
        raw.write("$ " + pre + " ".join(os.path.relpath(c, a.out) if c.startswith("/") else c for c in cmd) + "\n")
        keep = False
        for line in out.splitlines():
            keep = keep or line.startswith("transaction type")
            if keep and not line.startswith("initial connection time"):
                raw.write(line + "\n")
        if row["aborted"]:
            raw.write(f"[pgbench 中止] {row['error_messages']}\n")
    else:
        raw.write(f"{VARIANTS[variant][0]}（{VARIANTS[variant][1] or 'read committed'}）{scen} c{conc} {a.duration} s："
                  f"成功 {row['txns']}，tps {row['tps']}；失敗 {row['failed']}（序列化 {row['failed_ser']}、死結 "
                  f"{row['failed_deadlock']}、其他 {row['failed_other']}）；重試過的交易 {row['retried_txns']}、總重試 "
                  f"{row['total_retries']}（40001 共 {row['ser_errors']} 次、40P01 共 {row['deadlock_errors']} 次）；"
                  f"平均 {row['lat_avg_ms']} ms、p95 {row['p95_ms']} ms；量測端 CPU {row['client_cpu']}\n")
        if row["error_messages"]:
            raw.write(f"其他錯誤：{row['error_messages']}\n")
    raw.write(f"[取樣] 鎖等待占比 {row['lock_share']}；前三名等待：{row['top_waits']}；pg_stat_database 回滾 "
              f"+{row['db_rollback']}、死結 +{row['db_deadlocks']}；checkpoint +{row['checkpoints']}；最低庫存 {row['min_stock']}\n")
    raw.flush()
    return row


def warm(a, scripts, scen, conc, v):
    if a.tool == "python":
        b = argparse.Namespace(**{**vars(a), "duration": a.warmup})
        drive_python(b, scen, conc, v, seed=0)
        return
    r = subprocess.run(pgbench_cmd(a, scripts[(scen, v)], conc, a.warmup), capture_output=True, text=True, env=pg_env(v))
    if r.returncode != 0:
        print(f"  暖機 {scen} c{conc} {v}：pgbench 中止（{r.stderr.strip().splitlines()[0][:120]}）", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--db", default="q01_tx")
    ap.add_argument("--tool", choices=["python", "pgbench"], default="python")
    ap.add_argument("--cells", nargs="+", default=["hot80:50", "hot80:200", "uniform:200"], help="情境:併發")
    ap.add_argument("--variants", nargs="+", default=list(VARIANTS), choices=list(VARIANTS))
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--first-round", type=int, default=1,
                    help="第一輪的編號（決定 python 的亂數種子與寫法輪換）；tx/crosscheck.sh 分次跑單輪時用")
    ap.add_argument("--duration", type=int, default=30, help="每次量測秒數")
    ap.add_argument("--warmup", type=int, default=10, help="每格每種寫法的暖機秒數（不記錄）")
    ap.add_argument("--max-tries", type=int, default=10)
    ap.add_argument("--jobs", type=int, default=8, help="pgbench -j 上限")
    ap.add_argument("--procs", type=int, default=4, help="python 量測端的行程數（連線平均分配）")
    ap.add_argument("--stock", type=int, default=100_000_000)
    ap.add_argument("--keep-logs", action="store_true", help="保留 pgbench -l 逐筆紀錄（預設算完 p95 就刪）")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    cells = [(c.split(":")[0], int(c.split(":")[1])) for c in a.cells]
    scripts = make_scripts(a.out)
    commit = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--", "tx", "pg", "schema.sql"],
                           capture_output=True, text=True).stdout.strip()
    meta = {"started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "commit": commit + ("（tx/ 有未提交修改）" if dirty else ""), "args": vars(a), "cpu_count": os.cpu_count(),
            "pg": dict(x.split("|") for x in psql(a.db, """SELECT name, setting FROM pg_settings WHERE name IN
                ('server_version','max_connections','shared_buffers','max_pred_locks_per_transaction',
                 'default_transaction_isolation','synchronous_commit','checkpoint_timeout','max_wal_size')""").splitlines())}
    json.dump(meta, open(os.path.join(a.out, "cost_meta.json"), "w"), ensure_ascii=False, indent=1)
    total = len(cells) * len(a.variants)
    print(f"代價量測（tx/cost.py，{a.tool}）{meta['started_at']}；{len(cells)} 格 × {len(a.variants)} 種 × {a.rounds} 輪 × "
          f"{a.duration} 秒（暖機 {total} × {a.warmup} 秒）；預估 {(total * (a.warmup + 2) + total * a.rounds * (a.duration + 8)) / 60:.0f} 分鐘",
          flush=True)
    reset(a.db, a.stock)
    for scen, conc in cells:
        for v in a.variants:
            warm(a, scripts, scen, conc, v)
        print(f"  暖機 {scen} c{conc} 完成", flush=True)
    with open(os.path.join(a.out, "cost_runs.csv"), "w", newline="") as fc, \
         open(os.path.join(a.out, "cost_raw.txt"), "w") as raw:
        raw.write(f"代價量測原始輸出（tx/cost.py --tool {a.tool}，commit {meta['commit']}）\n"
                  f"{json.dumps(meta['pg'], ensure_ascii=False)}；CPU {os.cpu_count()} 核\n")
        w = None
        for rnd in range(a.first_round, a.first_round + a.rounds):
            for scen, conc in cells:
                k = (rnd - 1) % len(a.variants)
                for v in a.variants[k:] + a.variants[:k]:  # 每輪輪換先後
                    row = run_one(a, scripts, scen, conc, v, rnd, raw)
                    if w is None:
                        w = csv.DictWriter(fc, fieldnames=list(row))
                        w.writeheader()
                    w.writerow(row)
                    fc.flush()
                    print(f"{row['started_at'][11:19]}  r{rnd} {scen:<7} c{conc:<3} {v:<12} tps {row['tps']:>8.1f}  "
                          f"失敗 {row['fail_pct']:.2f}%  重試過 {row['retried_pct']:.2f}%  p95 {row['p95_ms']} ms  "
                          f"鎖等待 {row['lock_share']}  {'【pgbench 中止】' if row['aborted'] else ''}{row['top_waits']}", flush=True)
    psql(a.db, "CALL tx_reset(1000000)")
    print(f"結束：{datetime.now().astimezone().isoformat(timespec='seconds')}；已重設 {a.db}")


if __name__ == "__main__":
    main()
