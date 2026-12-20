#!/usr/bin/env python3
"""交易實驗（說明書五.8）：N 人同時搶 S 件（壓測版的超賣重現與正確性驗證，跑在 q01_tx）。

每一回合：tx_reset 後把商品 --pid 的庫存設成 --stock；--buyers 條連線先各自準備好語句，
在同一個閘門放行後同時呼叫一次下單（各買 1 件），結束後直接查資料庫數「實際成立的訂單、
賣出件數、最後庫存」。成功訂單恰為 min(庫存, 人數)、庫存不為負，才算正確（說明書 p.30 的判準範例）。

四種寫法（呼叫的都是 q01_tx 裡的函式）：
  nolock        place_order_nolock，READ COMMITTED（正本只拿掉 FOR UPDATE）→ 預期超賣
  for_update    place_order（正本），READ COMMITTED                         → 修法一
  atomic        place_order_atomic，READ COMMITTED                          → 修法二
  serializable  place_order_nolock 原封不動，連線改成 SERIALIZABLE          → 修法三
四種都用同一個重試規則：遇到序列化失敗（40001）或死結（40P01）就整筆重試，最多 --max-tries 次。
只有 serializable 預期會用到；其他寫法若出現也照實記錄。回合間依序輪換四種寫法的先後。

用法（在 project/ 執行）：
  python3 tx/oversell_stress.py --out tx/out/<批次>            # 預設 500 人搶 100 件、每種 5 回合
  python3 tx/oversell_stress.py --out ... --buyers 100 300 500 --rounds 3
輸出：<out>/oversell.csv（每回合一列）、<out>/oversell_buyers.csv（每位買家一列）、stdout（逐回合原始紀錄）
"""
import argparse
import asyncio
import csv
import math
import os
import time
from datetime import datetime

import asyncpg

VARIANTS = {
    "nolock": ("place_order_nolock", "read committed"),
    "for_update": ("place_order", "read committed"),
    "atomic": ("place_order_atomic", "read committed"),
    "serializable": ("place_order_nolock", "serializable"),
}
RETRYABLE = (asyncpg.exceptions.SerializationError, asyncpg.exceptions.DeadlockDetectedError)
VERIFY = """SELECT (SELECT stock FROM products WHERE product_id = $1) AS stock,
       count(*) AS orders, coalesce(sum(i.quantity), 0) AS qty
FROM orders o JOIN order_items i USING (order_id) WHERE o.status = 'pending' AND i.product_id = $1"""


def p95(xs):
    xs = sorted(xs)
    return xs[max(0, math.ceil(0.95 * len(xs)) - 1)] if xs else None


async def buy(stmt, cust, pid, gate, max_tries):
    await gate.wait()
    t0 = time.perf_counter()
    tries = ser = dl = 0
    err = ""
    while True:
        tries += 1
        try:
            oid = await stmt.fetchval(cust, pid)
            res = "ok" if oid is not None else "sold_out"
            break
        except asyncpg.exceptions.SerializationError:
            ser += 1
        except asyncpg.exceptions.DeadlockDetectedError:
            dl += 1
        except Exception as e:  # noqa: BLE001  照實記錄，不中斷整回合
            res = f"error:{getattr(e, 'sqlstate', None) or type(e).__name__}"
            err = f"{getattr(e, 'sqlstate', '')} {str(e).splitlines()[0]}".strip()
            if getattr(e, "hint", None):
                err += f"（HINT: {e.hint}）"
            break
        if tries >= max_tries:
            res = "gave_up"
            break
    t1 = time.perf_counter()
    return {"cust": cust, "result": res, "tries": tries, "ser_fail": ser, "deadlock": dl, "err": err, "t0": t0, "t1": t1}


async def one_round(conns, variant, a, pid):
    fn, iso = VARIANTS[variant]
    admin = conns[0]
    await admin.execute("CALL tx_reset(1000000)")
    await admin.execute("VACUUM products")
    await admin.execute("UPDATE products SET stock = $1 WHERE product_id = $2", a.stock, pid)
    await asyncio.gather(*(c.execute(f"SET default_transaction_isolation = '{iso}'") for c in conns))
    sql = f"SELECT {fn}($1, ARRAY[$2::int], ARRAY[1])"
    stmts = await asyncio.gather(*(c.prepare(sql) for c in conns))
    gate = asyncio.Event()
    tasks = [asyncio.create_task(buy(s, i + 1, pid, gate, a.max_tries)) for i, s in enumerate(stmts)]
    await asyncio.sleep(0.3)
    started_at = datetime.now().astimezone()
    tg = time.perf_counter()
    gate.set()
    rows = await asyncio.gather(*tasks)
    await asyncio.gather(*(c.execute("RESET default_transaction_isolation") for c in conns))
    stock, orders, qty = await admin.fetchrow(VERIFY, pid)
    lat = [(r["t1"] - r["t0"]) * 1000 for r in rows]
    cnt = lambda k: sum(r["result"] == k for r in rows)  # noqa: E731
    errors = sum(r["result"].startswith("error") for r in rows)
    msgs = {}
    for r in rows:
        if r["err"]:
            msgs[r["err"]] = msgs.get(r["err"], 0) + 1
    expect = min(a.stock, len(conns))
    correct = qty == expect and stock == a.stock - qty and stock >= 0
    summary = {
        "variant": variant, "function": fn, "isolation": iso, "buyers": len(conns), "stock_initial": a.stock,
        "started_at": started_at.isoformat(timespec="milliseconds"),
        "ok": cnt("ok"), "sold_out": cnt("sold_out"), "gave_up": cnt("gave_up"), "errors": errors,
        "ser_fail": sum(r["ser_fail"] for r in rows), "deadlock": sum(r["deadlock"] for r in rows),
        "retried_buyers": sum(r["tries"] > 1 for r in rows),
        "db_orders": orders, "db_qty_sold": qty, "db_stock_final": stock,
        "oversold": max(0, qty - a.stock), "correct": int(correct),
        "elapsed_ms": round((max(r["t1"] for r in rows) - tg) * 1000, 1),
        "lat_p50_ms": round(sorted(lat)[len(lat) // 2], 1), "lat_p95_ms": round(p95(lat), 1),
        "lat_max_ms": round(max(lat), 1),
        "error_messages": "；".join(f"{m} ×{k}" for m, k in msgs.items()),
    }
    detail = [{"cust": r["cust"], "result": r["result"], "tries": r["tries"], "ser_fail": r["ser_fail"],
               "deadlock": r["deadlock"], "start_ms": round((r["t0"] - tg) * 1000, 2),
               "end_ms": round((r["t1"] - tg) * 1000, 2)} for r in rows]
    return summary, detail


async def main_async(a):
    os.makedirs(a.out, exist_ok=True)
    probe = await asyncpg.connect(database=a.db)
    maxc = int(await probe.fetchval("SHOW max_connections"))
    others = await probe.fetchval("SELECT count(*) FROM pg_stat_activity WHERE backend_type = 'client backend'") - 1
    ver = await probe.fetchval("SHOW server_version")
    await probe.close()
    need = max(a.buyers)
    if need + others > maxc:
        raise SystemExit(f"需要 {need} 條連線，但 max_connections={maxc}、已有 {others} 條其他連線；"
                         "先關掉網站／psql，或把 --buyers 調小")
    print(f"超賣壓測（tx/oversell_stress.py）PostgreSQL {ver}，資料庫 {a.db}，商品 {a.pid}，"
          f"庫存 {a.stock}，人數 {a.buyers}，每種 {a.rounds} 回合，重試上限 {a.max_tries} 次")
    print(f"開始：{datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %Z')}")
    fs = open(os.path.join(a.out, "oversell.csv"), "w", newline="")
    fd = open(os.path.join(a.out, "oversell_buyers.csv"), "w", newline="")
    ws = wd = None
    variants = a.variants
    for n in a.buyers:
        conns = await asyncio.gather(*(asyncpg.connect(database=a.db) for _ in range(n)))
        try:
            for r in range(1, a.rounds + 1):
                k = (r - 1) % len(variants)
                for v in variants[k:] + variants[:k]:  # 每回合輪換先後
                    s, det = await one_round(conns, v, a, a.pid)
                    s = {"round": r, **s}
                    if ws is None:
                        ws = csv.DictWriter(fs, fieldnames=list(s))
                        ws.writeheader()
                        wd = csv.DictWriter(fd, fieldnames=["variant", "buyers", "round", *det[0]])
                        wd.writeheader()
                    ws.writerow(s)
                    for d in det:
                        wd.writerow({"variant": v, "buyers": n, "round": r, **d})
                    fs.flush()
                    verdict = (f"超賣 {s['oversold']} 件" if s["oversold"] or s["db_stock_final"] < 0
                               else "正確" if s["correct"] else "沒超賣但數量不對")
                    print(f"{s['started_at'][11:23]}  {v:<12} r{r}  {n} 人搶 {a.stock} 件：成立 {s['ok']}｜"
                          f"售完被拒 {s['sold_out']}｜放棄 {s['gave_up']}｜錯誤 {s['errors']}｜"
                          f"序列化失敗 {s['ser_fail']}、死結 {s['deadlock']}（重試過的人 {s['retried_buyers']}）｜"
                          f"資料庫：訂單 {s['db_orders']} 張、賣出 {s['db_qty_sold']} 件、庫存 {s['db_stock_final']}｜"
                          f"全部完成 {s['elapsed_ms']:.0f} ms、p95 {s['lat_p95_ms']:.0f} ms → {verdict}", flush=True)
                    if s["error_messages"]:
                        print(f"              錯誤訊息：{s['error_messages']}", flush=True)
        finally:
            await asyncio.gather(*(c.close() for c in conns))
    c = await asyncpg.connect(database=a.db)
    await c.execute("CALL tx_reset(1000000)")
    await c.close()
    fs.close()
    fd.close()
    print(f"結束：{datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %Z')}；已重設 {a.db}（庫存 100 萬、清掉實驗訂單）")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--db", default="q01_tx")
    ap.add_argument("--pid", type=int, default=2)
    ap.add_argument("--stock", type=int, default=100)
    ap.add_argument("--buyers", type=int, nargs="+", default=[500])
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--max-tries", type=int, default=100)
    ap.add_argument("--variants", nargs="+", default=list(VARIANTS), choices=list(VARIANTS))
    asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    main()
