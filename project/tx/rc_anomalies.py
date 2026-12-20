#!/usr/bin/env python3
"""交易實驗（說明書五.8）：系統實際跑在 READ COMMITTED，這個級別下「還會」發生哪些異常（跑在 q01_tx）。

每個試驗用兩條連線、固定先後順序：觀察者 T1 開交易 → 另一條連線 T2 做事並提交 → T1 再看一次。
同一試驗分別在 READ COMMITTED（系統實際級別）與 REPEATABLE READ 下跑，最後一個也跑 SERIALIZABLE。
  1 不可重複讀：同一交易讀兩次 stock，數字不同
  2 幻讀：同一交易數兩次「商品 1 的待出貨訂單」，筆數不同
  3 讀偏斜：後台商品頁先讀 stock、再算已售（defense/d10 的情境），stock + 已售對不上
  4 遺失更新：應用程式「先讀再寫」stock = 讀到的值 - 1（本系統沒有這樣寫，用來說明 RC 不保護什麼）
  5 寫入偏差：「每位顧客最多一張待出貨訂單」這種跨列規則由應用程式先查再寫（本系統目前沒有這條規則）
用法（在 project/ 執行）：python3 tx/rc_anomalies.py [--db q01_tx]
"""
import argparse
import asyncio

import asyncpg

PID = 1
CUST = 777  # 試驗 5 用的顧客
SOLD = """SELECT coalesce(sum(i.quantity), 0) FROM orders o JOIN order_items i USING (order_id)
          WHERE o.status = 'pending' AND i.product_id = $1"""
COUNT = """SELECT count(*) FROM orders o JOIN order_items i USING (order_id)
           WHERE o.status = 'pending' AND i.product_id = $1"""
ISOS = ("read_committed", "repeatable_read")
NAME = {"read_committed": "READ COMMITTED ", "repeatable_read": "REPEATABLE READ", "serializable": "SERIALIZABLE   "}


async def conns(db):
    return await asyncpg.connect(database=db), await asyncpg.connect(database=db)


def say(tag, iso, text, happened):
    print(f"[{tag}] {NAME[iso]}  {text} → {'發生' if happened else '沒有發生'}")


async def t1_nonrepeatable(db, iso):
    t1, t2 = await conns(db)
    tx = t1.transaction(isolation=iso)
    await tx.start()
    a = await t1.fetchval("SELECT stock FROM products WHERE product_id = $1", PID)
    oid = await t2.fetchval("SELECT place_order(1, ARRAY[$1::int], ARRAY[3])", PID)
    b = await t1.fetchval("SELECT stock FROM products WHERE product_id = $1", PID)
    await tx.commit()
    say("1 不可重複讀", iso, f"第一次讀 stock={a:,}；T2 下單 #{oid} 買 3 件並提交；同一交易再讀 stock={b:,}", a != b)
    await t1.close(); await t2.close()


async def t2_phantom(db, iso):
    t1, t2 = await conns(db)
    tx = t1.transaction(isolation=iso)
    await tx.start()
    a = await t1.fetchval(COUNT, PID)
    oid = await t2.fetchval("SELECT place_order(2, ARRAY[$1::int], ARRAY[1])", PID)
    b = await t1.fetchval(COUNT, PID)
    await tx.commit()
    say("2 幻讀    ", iso, f"第一次數商品 {PID} 的待出貨訂單 {a} 筆；T2 新增訂單 #{oid}；同一交易再數 {b} 筆", a != b)
    await t1.close(); await t2.close()


async def t3_read_skew(db, iso):
    t1, t2 = await conns(db)
    tx = t1.transaction(isolation=iso)
    await tx.start()
    stock = await t1.fetchval("SELECT stock FROM products WHERE product_id = $1", PID)  # 後台第 1 條 SQL
    oid = await t2.fetchval("SELECT place_order(3, ARRAY[$1::int], ARRAY[3])", PID)
    sold = await t1.fetchval(SOLD, PID)                                                 # 後台第 2 條 SQL
    await tx.commit()
    truth = await t2.fetchval(f"SELECT stock + ({SOLD}) FROM products WHERE product_id = $1", PID)
    say("3 讀偏斜  ", iso, f"畫面 stock={stock:,} + 已售={sold:,} = {stock + sold:,}；實際不變式 {truth:,}"
        f"（T2 的訂單 #{oid} 在兩條 SQL 之間提交）", stock + sold != truth)
    await t1.close(); await t2.close()


async def t4_lost_update(db, iso):
    a, b = await conns(db)
    start = await a.fetchval("SELECT stock FROM products WHERE product_id = $1", PID)
    ta, tb = a.transaction(isolation=iso), b.transaction(isolation=iso)
    await ta.start(); await tb.start()
    sa = await a.fetchval("SELECT stock FROM products WHERE product_id = $1", PID)
    sb = await b.fetchval("SELECT stock FROM products WHERE product_id = $1", PID)
    await a.execute("UPDATE products SET stock = $1 WHERE product_id = $2", sa - 1, PID)
    await ta.commit()
    note = ""
    try:
        await b.execute("UPDATE products SET stock = $1 WHERE product_id = $2", sb - 1, PID)
        await tb.commit()
    except asyncpg.PostgresError as e:
        await tb.rollback()
        note = f"；T2 收到 {e.sqlstate} {e}（要重試）"
    end = await a.fetchval("SELECT stock FROM products WHERE product_id = $1", PID)
    sold = 2 if not note else 1
    say("4 遺失更新", iso, f"兩邊都讀到 {sa:,}、各寫回「讀到的值 - 1」{note}；成功扣 {sold} 次，"
        f"stock {start:,} → {end:,}", start - end != sold)
    await a.close(); await b.close()


async def t5_write_skew(db, iso):
    a, b = await conns(db)
    await a.execute("DELETE FROM order_items i USING orders o WHERE i.order_id = o.order_id "
                    "AND o.status = 'pending' AND o.customer_id = $1", CUST)
    await a.execute("DELETE FROM orders WHERE status = 'pending' AND customer_id = $1", CUST)
    rule = "SELECT count(*) FROM orders WHERE customer_id = $1 AND status = 'pending'"
    ta, tb = a.transaction(isolation=iso), b.transaction(isolation=iso)
    await ta.start(); await tb.start()
    na = await a.fetchval(rule, CUST)
    nb = await b.fetchval(rule, CUST)
    made, err = 0, ""
    for c, t, n, pid in ((a, ta, na, 3), (b, tb, nb, 4)):
        try:
            if n == 0:
                await c.fetchval("SELECT place_order($1, ARRAY[$2::int], ARRAY[1])", CUST, pid)
            await t.commit()
            made += n == 0
        except asyncpg.PostgresError as e:
            await t.rollback()
            err = f"；第二筆收到 {e.sqlstate}（要重試，重試時會看到已有一張而放棄）"
    final = await a.fetchval(rule, CUST)
    say("5 寫入偏差", iso, f"兩邊都先查到這位顧客有 {na}、{nb} 張待出貨訂單，各自下單{err}；"
        f"最後有 {final} 張（規則：最多 1 張）", final > 1)
    await a.close(); await b.close()


async def main_async(db):
    c = await asyncpg.connect(database=db)
    print(f"資料庫 {db}，伺服器預設 default_transaction_isolation = {await c.fetchval('SHOW default_transaction_isolation')}")
    await c.execute("CALL tx_reset(1000000)")
    await c.close()
    for fn in (t1_nonrepeatable, t2_phantom, t3_read_skew, t4_lost_update):
        for iso in ISOS:
            await fn(db, iso)
    for iso in (*ISOS, "serializable"):
        await t5_write_skew(db, iso)
    c = await asyncpg.connect(database=db)
    await c.execute("CALL tx_reset(1000000)")
    await c.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default="q01_tx")
    asyncio.run(main_async(ap.parse_args().db))


if __name__ == "__main__":
    main()
