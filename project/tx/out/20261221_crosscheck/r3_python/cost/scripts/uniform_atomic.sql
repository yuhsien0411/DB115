-- 均勻：1–3 個品項，商品 1–1000 均勻，每項數量 1–2（與 hot80 只差商品分布）
\set customer random(1, 50000)
\set n random(1, 3)
\set p1 random(1, 1000)
\set p2 random(1, 1000)
\set p3 random(1, 1000)
\set q1 random(1, 2)
\set q2 random(1, 2)
\set q3 random(1, 2)
SELECT place_order_atomic(:customer, (ARRAY[:p1, :p2, :p3])[1:(:n)], (ARRAY[:q1, :q2, :q3])[1:(:n)]);
