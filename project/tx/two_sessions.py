#!/usr/bin/env python3
"""交易實驗（說明書五.8）：兩條 psql session 逐步重現超賣，以及三種修法各自怎麼擋住（跑在 q01_tx）。

開兩個真的 psql 行程（application_name 為 tx_S1、tx_S2），由本程式依固定順序輪流送 SQL；
每一行輸出都記下收到的時間。一句送出後 1 秒內沒有回應，就記為「被擋住」，並由第三條連線
查 pg_stat_activity，留下「誰在等誰」的原始輸出。最後合併成一條時序。

情境（商品 2 的庫存設為 1，兩位顧客各買 1 件；SQL 與 place_order() 的步驟一一對應）：
  A 重現：READ COMMITTED、沒有 FOR UPDATE（= place_order_nolock）→ 兩張都成立，庫存 -1
  B 修法一：SELECT … FOR UPDATE（= 正本 place_order）
  C 修法二：原子條件更新 UPDATE … WHERE stock >= 1（= place_order_atomic）
  D 修法三：和 A 一字不差，只把 BEGIN 改成 BEGIN ISOLATION LEVEL SERIALIZABLE，失敗後重試一次

用法（在 project/ 執行）：python3 tx/two_sessions.py [--db q01_tx] [--only A,B] > tx/out/<批次>/two_sessions.txt
"""
import argparse
import os
import queue
import subprocess
import threading
import time
from datetime import datetime

PID = 2
CHECK = f"SELECT stock FROM products WHERE product_id = {PID};"
CHECK_FU = f"SELECT stock FROM products WHERE product_id = {PID} FOR UPDATE;"
DEC = f"UPDATE products SET stock = stock - 1 WHERE product_id = {PID};"
DEC_ATOMIC = f"UPDATE products SET stock = stock - 1 WHERE product_id = {PID} AND stock >= 1;"


def write(cust):
    """寫 orders、order_items（與 place_order 相同的兩句 INSERT，單品項、數量 1）。"""
    return ("INSERT INTO orders (order_id, customer_id, order_date, status, amount)\n"
            f"  SELECT nextval('q01_order_id_seq'), {cust}, current_date, 'pending', price"
            f" FROM products WHERE product_id = {PID};\n"
            "INSERT INTO order_items (order_id, line_no, product_id, quantity, unit_price)\n"
            f"  SELECT currval('q01_order_id_seq'), 1, {PID}, 1, price FROM products WHERE product_id = {PID};")


# 每個情境是一串動作：(session, SQL, 註解)、("mon",) 查等待、("finish", session) 收齊被擋住那句的輸出
SCENARIOS = {
    "A": ("重現超賣：READ COMMITTED，拿掉 FOR UPDATE（place_order_nolock 的步驟）", [
        ("S1", "BEGIN;", ""),
        ("S1", CHECK, "place_order 第 1 步：檢查庫存夠不夠（沒有上鎖）"),
        ("S2", "BEGIN;", ""),
        ("S2", CHECK, "S1 還沒提交，S2 讀到的也是提交過的舊值"),
        ("S1", write(1), "第 2 步：寫訂單"),
        ("S1", DEC, "第 3 步：扣庫存（這時才鎖住商品列）"),
        ("S2", write(2), "S2 已經檢查過了，照樣寫訂單"),
        ("S2", DEC, "S2 扣庫存：那一列被 S1 鎖著"),
        ("mon",),
        ("S1", "COMMIT;", ""),
        ("finish", "S2"),
        ("S2", "COMMIT;", ""),
    ]),
    "B": ("修法一：SELECT … FOR UPDATE（正本 place_order 的步驟）", [
        ("S1", "BEGIN;", ""),
        ("S1", CHECK_FU, "第 1 步：先鎖住商品列再檢查"),
        ("S2", "BEGIN;", ""),
        ("S2", CHECK_FU, "S2 也要鎖同一列"),
        ("mon",),
        ("S1", write(1), ""),
        ("S1", DEC, ""),
        ("S1", "COMMIT;", ""),
        ("finish", "S2"),
        ("S2", "ROLLBACK;", "S2 等到的是 S1 提交後的新值；不夠就放棄（place_order 回傳 NULL，整筆不成立）"),
    ]),
    "C": ("修法二：原子條件更新 UPDATE … WHERE stock >= 1（place_order_atomic 的步驟）", [
        ("S1", "BEGIN;", ""),
        ("S1", DEC_ATOMIC, "檢查和扣減合成一句：有貨才扣"),
        ("S2", "BEGIN;", ""),
        ("S2", DEC_ATOMIC, "S2 同一句：那一列被 S1 鎖著"),
        ("mon",),
        ("S1", write(1), ""),
        ("S1", "COMMIT;", ""),
        ("finish", "S2"),
        ("S2", "ROLLBACK;", "更新到 0 列就是沒貨：不寫訂單、整筆不成立"),
    ]),
    "D": ("修法三：SERIALIZABLE（SQL 和 A 一字不差，只改 BEGIN 的隔離級別）", [
        ("S1", "BEGIN ISOLATION LEVEL SERIALIZABLE;", ""),
        ("S1", CHECK, ""),
        ("S2", "BEGIN ISOLATION LEVEL SERIALIZABLE;", ""),
        ("S2", CHECK, ""),
        ("S1", write(1), ""),
        ("S1", DEC, ""),
        ("S2", write(2), ""),
        ("S2", DEC, ""),
        ("mon",),
        ("S1", "COMMIT;", ""),
        ("finish", "S2"),
        ("S2", "ROLLBACK;", "交易已失敗，只能回滾；應用程式重試整筆交易"),
        ("S2", "BEGIN ISOLATION LEVEL SERIALIZABLE;", "重試第 2 次"),
        ("S2", CHECK, ""),
        ("S2", "ROLLBACK;", "重試時讀到的是 S1 提交後的庫存，不夠就放棄"),
    ]),
}

MON_SQL = """SELECT application_name AS app, pid, state, wait_event_type, wait_event,
       pg_blocking_pids(pid) AS blocked_by, left(regexp_replace(query, '\\s+', ' ', 'g'), 32) AS query
FROM pg_stat_activity WHERE datname = current_database() AND application_name LIKE 'tx_S%' ORDER BY 1;"""
VERIFY_SQL = f"""SELECT (SELECT stock FROM products WHERE product_id = {PID}) AS stock_now,
       count(*) AS orders, coalesce(sum(i.quantity), 0) AS qty_sold
FROM orders o JOIN order_items i USING (order_id) WHERE o.status = 'pending' AND i.product_id = {PID};"""


def stamp(t):
    return datetime.fromtimestamp(t).strftime("%H:%M:%S.%f")[:-3]


class Timeline:
    def __init__(self):
        self.rows = []  # (t, 序號, 誰, 記號, 文字)；同一時間依加入順序

    def add(self, t, who, mark, text):
        self.rows.append((t, len(self.rows), who, mark, text))

    def dump(self):
        for t, _, who, mark, text in sorted(self.rows):
            print(f"{stamp(t)}  {who:<4} {mark} {text}".rstrip())


class Session:
    """一個 psql 行程；stdout、stderr 合併，每行記收到時間。"""

    def __init__(self, name, db):
        self.name, self.k, self.pending = name, 0, None
        env = dict(os.environ, PGAPPNAME=f"tx_{name}")
        self.p = subprocess.Popen(
            ["stdbuf", "-oL", "-eL", "psql", "-X", "-n", "-d", db, "-v", "ON_ERROR_STOP=0", "-P", "pager=off"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1, env=env)
        self.q = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self.send_raw("\\timing on")
        self.collect(self._mark(), 5)

    def _read(self):
        for line in self.p.stdout:
            self.q.put((time.time(), line.rstrip("\n")))
        self.q.put((time.time(), None))

    def _mark(self):
        self.k += 1
        m = f"__end_{self.name}_{self.k}__"
        self.send_raw(f"\\echo {m}")
        return m

    def send_raw(self, text):
        self.p.stdin.write(text + "\n")
        self.p.stdin.flush()

    def collect(self, marker, timeout):
        """收輸出直到看到 marker；逾時回傳 (False, 已收到的行)。"""
        deadline, out = time.time() + timeout, []
        while True:
            rest = deadline - time.time()
            if rest <= 0:
                return False, out
            try:
                t, line = self.q.get(timeout=rest)
            except queue.Empty:
                return False, out
            if line is None:
                raise RuntimeError(f"{self.name} 的 psql 意外結束")
            if line == marker:
                return True, out
            if line != "Timing is on.":
                out.append((t, line))

    def close(self):
        self.send_raw("\\q")
        self.p.wait(timeout=5)


def monitor(db, sql, tl, who="監看"):
    t = time.time()
    tl.add(t, who, ">", " ".join(sql.split()))
    r = subprocess.run(["psql", "-X", "-d", db, "-P", "pager=off", "-c", sql],
                       capture_output=True, text=True, timeout=10)
    t2 = time.time()
    for line in (r.stdout + r.stderr).rstrip("\n").splitlines():
        tl.add(t2, who, "|", line)
    return r.stdout


def run_scenario(db, key, wait):
    title, steps = SCENARIOS[key]
    tl = Timeline()
    t0 = time.time()
    print(f"\n===== 情境 {key}：{title}")
    print(f"開始：{datetime.fromtimestamp(t0).astimezone().strftime('%Y-%m-%d %H:%M:%S %Z')}　資料庫 {db}　商品 {PID}")
    print("記號：> 送出的 SQL　| psql 原始輸出　# 本程式的註解（不是輸出）　! 本程式的判斷")
    monitor(db, f"CALL tx_reset(1000000); UPDATE products SET stock = 1 WHERE product_id = {PID};", tl, "重設")
    s = {n: Session(n, db) for n in ("S1", "S2")}
    try:
        for st in steps:
            if st[0] == "mon":
                monitor(db, MON_SQL, tl)
                continue
            if st[0] == "finish":
                sess = s[st[1]]
                done, lines = sess.collect(sess.pending, 10)
                for t, line in lines:
                    tl.add(t, sess.name, "|", line)
                tl.add(time.time(), sess.name, "!",
                       "被擋住的那句現在完成了" if done else "10 秒內仍未完成（異常）")
                sess.pending = None
                continue
            name, sql, note = st
            sess = s[name]
            assert sess.pending is None, f"{name} 還有一句沒完成"
            if note:
                tl.add(time.time(), name, "#", note)
            t = time.time()
            sess.send_raw(sql)
            for line in sql.splitlines():
                tl.add(t, name, ">", line)
            marker = sess._mark()
            done, lines = sess.collect(marker, wait)
            for tt, line in lines:
                tl.add(tt, name, "|", line)
            if not done:
                sess.pending = marker
                tl.add(time.time(), name, "!", f"{wait:g} 秒內沒有回應：這句被擋住，還在等")
        monitor(db, VERIFY_SQL, tl, "結果")
    finally:
        for x in s.values():
            x.close()
    tl.dump()
    raw = subprocess.run(["psql", "-X", "-At", "-F", " ", "-d", db, "-c", VERIFY_SQL],
                         capture_output=True, text=True, check=True).stdout.split()
    stock, orders, qty = (int(x) for x in raw)
    verdict = "超賣" if stock < 0 or qty > 1 else "正確（只賣出庫存那 1 件）"
    print(f"! 判定：庫存 1 件，成立 {orders} 張訂單、賣出 {qty} 件，最後庫存 {stock} → {verdict}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default="q01_tx")
    ap.add_argument("--only", default="A,B,C,D", help="要跑的情境，逗號分隔")
    ap.add_argument("--wait", type=float, default=1.0, help="一句送出後等多久沒回應就算被擋住（秒）")
    a = ap.parse_args()
    ver = subprocess.run(["psql", "-X", "-At", "-d", a.db, "-c", "SELECT version()"],
                         capture_output=True, text=True).stdout.strip()
    print(f"兩條 session 的超賣重現與修法（tx/two_sessions.py）\n{ver}")
    for key in a.only.split(","):
        run_scenario(a.db, key.strip(), a.wait)
    subprocess.run(["psql", "-X", "-q", "-d", a.db, "-c", "CALL tx_reset(1000000)"], check=True)


if __name__ == "__main__":
    main()
