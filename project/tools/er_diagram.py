"""產生題 01 的完整 ER 圖（SVG）。

內容以 project/schema.sql 與 q01 資料庫的實際結構為準：7 張表的全部欄位、PK／FK／UQ、
CHECK、DEFAULT、主鍵以外的索引、所有外鍵關係，以及 Redis 的 key 與回寫路徑。

用法（在 project/ 下）：
  python3 tools/er_diagram.py er_diagram.svg
"""
import sys

W, HDR, ROW, NROW = 290, 36, 26, 21
GAP = 100
X = [20, 20 + W + GAP, 20 + 2 * (W + GAP), 20 + 3 * (W + GAP)]
Y0 = 92
FONT = "'Noto Sans CJK TC','Noto Sans TC','Microsoft JhengHei','PingFang TC',sans-serif"
INK, MUTED, LINE = "#0f172a", "#475569", "#334155"

# key: (標題, 欄位[(標記, 名稱, 型別, 註記)], 約束與索引[str])
# 註記：★ 本專題新增　※ 刻意保留的冗餘
T = {
 "customers": ("customers｜顧客", [
     ("PK", "customer_id", "int", ""), ("", "name", "text", ""), ("", "email", "text", ""),
     ("", "city", "text", ""), ("", "signup_date", "date", "")], []),
 "orders": ("orders｜訂單", [
     ("PK", "order_id", "int", ""), ("FK", "customer_id", "int", ""), ("", "order_date", "date", ""),
     ("", "status", "text", ""), ("", "amount", "numeric(10,2)", "※")],
     ["新訂單的 order_id 取自 q01_order_id_seq", "系統建立的訂單 status = 'pending'"]),
 "order_items": ("order_items｜訂單明細", [
     ("PK,FK", "order_id", "int", ""), ("PK", "line_no", "int", ""), ("FK", "product_id", "int", ""),
     ("", "quantity", "int", ""), ("", "unit_price", "numeric(10,2)", "")],
     ["PK (order_id, line_no)"]),
 "products": ("products｜商品", [
     ("PK", "product_id", "int", ""), ("", "name", "text", ""), ("", "category", "text", ""),
     ("", "price", "numeric(10,2)", ""), ("", "stock", "int", ""), ("", "view_count", "bigint", "★")],
     ["CHECK view_count >= 0", "DEFAULT view_count = 0"]),
 "order_requests": ("order_requests｜結帳冪等 ★", [
     ("PK", "request_id", "uuid", ""), ("FK,UQ", "order_id", "int", "")],
     ["UNIQUE (order_id)：一筆訂單最多一個識別碼"]),
 "cart_items": ("cart_items｜購物車 ★", [
     ("PK,FK", "customer_id", "int", ""), ("PK,FK", "product_id", "int", ""),
     ("", "quantity", "int", ""), ("", "added_price", "numeric(10,2)", ""),
     ("", "added_at", "timestamptz", "")],
     ["PK (customer_id, product_id)", "CHECK quantity BETWEEN 1 AND 10000",
      "CHECK added_price >= 0", "DEFAULT added_at = now()"]),
 "view_flush_log": ("view_flush_log｜回寫紀錄 ★", [
     ("PK", "flush_id", "bigserial", ""), ("", "run_id", "text", ""),
     ("", "flushed_at", "timestamptz", ""), ("FK", "product_id", "int", ""),
     ("", "snapshot", "bigint", "")],
     ["CHECK snapshot >= 0", "DEFAULT flushed_at = clock_timestamp()",
      "INDEX (run_id, flushed_at)"]),
}
NEW = {"view_flush_log", "order_requests", "cart_items"}


def h(k):
    n = len(T[k][2])
    return HDR + len(T[k][1]) * ROW + (n * NROW + 8 if n else 0)


ROW1 = ["customers", "orders", "order_items", "products"]
Y2 = Y0 + max(h(k) for k in ROW1) + 84
POS = {"customers": (X[0], Y0), "orders": (X[1], Y0), "order_items": (X[2], Y0), "products": (X[3], Y0),
       "order_requests": (X[1], Y2), "cart_items": (X[2], Y2), "view_flush_log": (X[3], Y2)}

out = []
def a(s): out.append(s)


def box(k):
    x, y = POS[k]; title, cols, notes = T[k]; hh = h(k)
    stroke = "#b45309" if k in NEW else "#134e4a"
    head = "#b45309" if k in NEW else "#0f766e"
    a(f'<rect x="{x}" y="{y}" width="{W}" height="{hh}" rx="6" fill="#ffffff" stroke="{stroke}" stroke-width="1.6"/>')
    a(f'<path d="M{x} {y+HDR} V{y+6} a6 6 0 0 1 6 -6 H{x+W-6} a6 6 0 0 1 6 6 V{y+HDR} Z" fill="{head}"/>')
    a(f'<text x="{x+W/2}" y="{y+24}" text-anchor="middle" font-size="15" font-weight="700" fill="#ffffff">{title}</text>')
    for i, (tag, name, typ, note) in enumerate(cols):
        ry = y + HDR + i * ROW
        if note == "★": a(f'<rect x="{x+1}" y="{ry}" width="{W-2}" height="{ROW}" fill="#fef3c7"/>')
        if note == "※": a(f'<rect x="{x+1}" y="{ry}" width="{W-2}" height="{ROW}" fill="#ede9fe"/>')
        if i: a(f'<line x1="{x}" y1="{ry}" x2="{x+W}" y2="{ry}" stroke="#e2e8f0"/>')
        ty = ry + 18
        a(f'<text x="{x+10}" y="{ty}" font-size="11" font-weight="700" fill="#b91c1c">{tag}</text>')
        bold = ' font-weight="700"' if "PK" in tag else ""
        u = ' text-decoration="underline"' if "PK" in tag else ""
        a(f'<text x="{x+56}" y="{ty}" font-size="13" fill="{INK}"{bold}{u}>{name}{(" "+note) if note else ""}</text>')
        a(f'<text x="{x+W-10}" y="{ty}" text-anchor="end" font-size="12" fill="#64748b">{typ}</text>')
    if notes:
        ny = y + HDR + len(cols) * ROW
        a(f'<path d="M{x+1} {ny} H{x+W-1} V{y+hh-6} a5 5 0 0 1 -5 5 H{x+6} a5 5 0 0 1 -5 -5 Z" fill="#f1f5f9"/>')
        a(f'<line x1="{x}" y1="{ny}" x2="{x+W}" y2="{ny}" stroke="#cbd5e1"/>')
        for j, t in enumerate(notes):
            a(f'<text x="{x+10}" y="{ny+17+j*NROW}" font-size="11.5" fill="{MUTED}">{t}</text>')


def stroke_line(x1, y1, x2, y2):
    a(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{LINE}" stroke-width="1.6"/>')


def one(px, py, d):  # 恰好一個 ||；d：從方框指向線的方向（+1 右、-1 左、"down"）
    for off in (10, 16):
        if d == "down": stroke_line(px - 8, py + off, px + 8, py + off)
        else: stroke_line(px + d * off, py - 8, px + d * off, py + 8)


def many(px, py, d, optional):  # 鴉爪腳碰到方框 (px,py)；d：從方框指向線的方向（+1/-1/"up"/"down"）
    if d in ("up", "down"):
        s = -1 if d == "up" else 1
        for dx in (-9, 0, 9): stroke_line(px, py + s * 14, px + dx, py)
        if optional: a(f'<circle cx="{px}" cy="{py+s*21}" r="5" fill="#fff" stroke="{LINE}" stroke-width="1.6"/>')
        else: stroke_line(px - 8, py + s * 20, px + 8, py + s * 20)
        return
    for dy in (-9, 0, 9): stroke_line(px + d * 14, py, px, py + dy)
    if optional: a(f'<circle cx="{px+d*21}" cy="{py}" r="5" fill="#fff" stroke="{LINE}" stroke-width="1.6"/>')
    else: stroke_line(px + d * 20, py - 8, px + d * 20, py + 8)


def zero_one(px, py):  # 線從上方接到方框頂端：o| 零或一
    stroke_line(px - 8, py - 10, px + 8, py - 10)
    a(f'<circle cx="{px}" cy="{py-19}" r="5" fill="#fff" stroke="{LINE}" stroke-width="1.6"/>')


def label(x, y, t, anchor="middle", size=13, bold=True, fill=INK):
    w = ' font-weight="700"' if bold else ""
    a(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}"{w} fill="{fill}">{t}</text>')


def card(x, y, t, anchor="start"):
    label(x, y, t, anchor, 12, False, MUTED)


def row_y(k, i):  # 第 i 個欄位那一列的中線
    return POS[k][1] + HDR + i * ROW + ROW / 2


# ---- 版面高度 ----
YB = Y2 + max(h("cart_items"), h("order_requests")) + 44   # 購物車 → 顧客 的繞線高度
RX, RY = X[3], max(YB, Y2 + h("view_flush_log")) + 70        # Redis 區塊
R_KEYS = [
    ("q01:&lt;run_id&gt;:views:&lt;product_id&gt;", "string", "整數；每次瀏覽 INCR；init 時從 view_count 載入"),
    ("q01:&lt;run_id&gt;:meta", "hash", "status、started_at、baseline_sum、redis_run_id"),
]
RH = 40 + len(R_KEYS) * 48 + 6
CH = 52                                                       # 右側繞線通道
Wt = X[3] + W + CH + 34
LY = YB + 64   # 圖例放左下，與右側 Redis 區塊並排
LEG = [
    ("#fef3c7", "★ 本專題新增：products.view_count、view_flush_log；網站用的 order_requests〔D37〕、cart_items〔D38〕"),
    ("#ede9fe", "※ 刻意保留的冗餘：orders.amount ＝ Σ quantity × unit_price，由 place_order() 在同一個交易寫入；只對系統建立的 pending 訂單成立（seed 的 amount 是隨機值，講評 p.27）"),
    ("#ede9fe", "※ Redis 方案下 products.view_count ＝ 最新一次回寫的快照（Redis 計數是暫存，PostgreSQL 是正本）"),
    (None, "不是冗餘：order_items.unit_price 是成交當下的價格、cart_items.added_price 是加入購物車當下的價格，之後調價不跟著改，從現價算不出來"),
    (None, "PK 主鍵（底線）　FK 外鍵　UQ 唯一　全部欄位皆 NOT NULL　灰底為 CHECK／DEFAULT／索引　虛線為 Redis 與回寫流程（不是外鍵）"),
    (None, "設計取捨：view_count 與 stock 同在 products 一列 → PG 方案下熱門商品的計數 UPDATE 會和下單扣庫存爭同一把行鎖（備案：拆成 product_stats）"),
]
Ht = max(LY + 26 + len(LEG) * 26, RY + RH) + 24

a(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {Wt} {Ht}" width="{Wt}" height="{Ht}" font-family="{FONT}">')
a('<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">'
  '<path d="M0 0 L10 5 L0 10 Z" fill="#b91c1c"/></marker></defs>')
a(f'<rect width="{Wt}" height="{Ht}" fill="#ffffff"/>')
label(20, 36, "題 1｜熱門商品即時計數 — 完整 ER 圖（PostgreSQL 資料庫 q01，期末版）", "start", 20)
label(20, 62, "Crow&#39;s foot 表示法：|| 恰好一個　o| 零或一個　o&lt; 零到多個　|&lt; 一到多個。"
      "7 張表，與 project/schema.sql 及資料庫實際結構一致；購物車存在 PostgreSQL（cart_items，D38），系統不使用 MongoDB。",
      "start", 12.5, False, MUTED)
for k in T: box(k)

# customers 1 —— orders 0..N
x1, x2, y = X[0] + W, X[1], row_y("orders", 1)
stroke_line(x1, y, x2, y); one(x1, y, 1); many(x2, y, -1, True)
label((x1 + x2) / 2, y - 14, "下單"); card(x1 + 6, y + 24, "1"); card(x2 - 6, y + 24, "0..N", "end")
# orders 1 —— order_items 1..N
x1, x2, y = X[1] + W, X[2], row_y("order_items", 0)
stroke_line(x1, y, x2, y); one(x1, y, 1); many(x2, y, -1, False)
label((x1 + x2) / 2, y - 14, "包含"); card(x1 + 6, y + 24, "1"); card(x2 - 6, y + 24, "1..N", "end")
# products 1 —— order_items 0..N
x1, x2, y = X[2] + W, X[3], row_y("order_items", 2)
stroke_line(x1, y, x2, y); many(x1, y, 1, True); one(x2, y, -1)
label((x1 + x2) / 2, y - 14, "被購買"); card(x1 + 6, y + 24, "0..N"); card(x2 - 6, y + 24, "1", "end")
# products 1 —— view_flush_log 0..N（垂直）
px, py1, py2 = X[3] + W / 2, Y0 + h("products"), Y2
stroke_line(px, py1, px, py2); one(px, py1, "down"); many(px, py2, "up", True)
label(px + 14, (py1 + py2) / 2 + 5, "回寫紀錄", "start")
card(px - 12, py1 + 30, "1", "end"); card(px - 12, py2 - 6, "0..N", "end")
# orders 1 —— order_requests 0..1（垂直）
px, py1, py2 = X[1] + W / 2, Y0 + h("orders"), Y2
stroke_line(px, py1, px, py2); one(px, py1, "down"); zero_one(px, py2)
label(px + 14, (py1 + py2) / 2 + 5, "網站結帳識別碼", "start")
card(px - 12, py1 + 30, "1", "end"); card(px - 12, py2 - 6, "0..1", "end")
# products 1 —— cart_items 0..N（購物車右側 → 商品左側）
x1, yc = X[2] + W, row_y("cart_items", 1)
xm, yp, x2 = X[3] - GAP / 2, row_y("products", 4), X[3]
a(f'<polyline points="{x1},{yc} {xm},{yc} {xm},{yp} {x2},{yp}" fill="none" stroke="{LINE}" stroke-width="1.6"/>')
many(x1, yc, 1, True); one(x2, yp, -1)
label(xm - 8, (yc + yp) / 2 + 30, "放入購物車", "end")
card(x1 + 6, yc + 24, "0..N"); card(x2 - 6, yp + 22, "1", "end")
# customers 1 —— cart_items 0..N（購物車底部 → 顧客底部）
cx, cy = X[2] + W / 2, Y2 + h("cart_items")
ux, uy = X[0] + W / 2, Y0 + h("customers")
a(f'<polyline points="{cx},{cy} {cx},{YB} {ux},{YB} {ux},{uy}" fill="none" stroke="{LINE}" stroke-width="1.6"/>')
many(cx, cy, "down", True); one(ux, uy, "down")
label((cx + ux) / 2, YB - 8, "擁有購物車（每位顧客一台，一件商品一列）")
card(cx + 12, cy + 34, "0..N"); card(ux + 12, uy + 30, "1")

# ---- Redis 區塊（不是資料表，虛線框） ----
a(f'<rect x="{RX}" y="{RY}" width="{W}" height="{RH}" rx="6" fill="#fef2f2" stroke="#b91c1c" stroke-width="1.6" stroke-dasharray="6 4"/>')
label(RX + W / 2, RY + 25, "Redis（計數暫存，非正本）", "middle", 15, True, "#991b1b")
for i, (key, typ, desc) in enumerate(R_KEYS):
    ky = RY + 40 + i * 48
    a(f'<line x1="{RX}" y1="{ky}" x2="{RX+W}" y2="{ky}" stroke="#fecaca"/>')
    a(f'<text x="{RX+10}" y="{ky+18}" font-size="12" font-weight="700" fill="{INK}">{key}</text>')
    label(RX + W - 10, ky + 18, typ, "end", 11.5, False, "#64748b")
    label(RX + 10, ky + 37, desc, "start", 11, False, MUTED)
# Redis → view_flush_log（向上）
vx = RX + W / 2
a(f'<line x1="{vx}" y1="{RY}" x2="{vx}" y2="{Y2+h("view_flush_log")+2}" stroke="#b91c1c" stroke-width="1.6" stroke-dasharray="6 4" marker-end="url(#arr)"/>')
label(vx + 10, RY - 26, "flush_worker 每 T 秒取快照", "start", 12, True, "#991b1b")
label(vx + 10, RY - 10, "→ INSERT 一列紀錄", "start", 11.5, False, "#991b1b")
# Redis → products.view_count（右側通道繞上去）
cxr, ry2, yv = X[3] + W + CH / 2 + 6, RY + RH / 2, row_y("products", 5)
a(f'<polyline points="{RX+W},{ry2} {cxr},{ry2} {cxr},{yv} {RX+W+2},{yv}" fill="none" stroke="#b91c1c" stroke-width="1.6" stroke-dasharray="6 4" marker-end="url(#arr)"/>')
a(f'<text transform="translate({cxr+14},{(yv+ry2)/2}) rotate(90)" text-anchor="middle" font-size="12" font-weight="700" fill="#991b1b">'
  f'回寫 view_count = GREATEST(view_count, snapshot)</text>')

# ---- 圖例 ----
label(20, LY, "圖例與說明", "start", 14)
for i, (c, t) in enumerate(LEG):
    yy = LY + 26 + i * 26
    if c: a(f'<rect x="20" y="{yy-14}" width="22" height="18" fill="{c}" stroke="#94a3b8"/>')
    label(20 + (32 if c else 0), yy, t, "start", 13, False, LINE)
a('</svg>')
open(sys.argv[1], "w", encoding="utf-8").write("\n".join(out))
