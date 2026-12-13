-- 實驗 B（對照實驗設計書）：均勻打前 N 件商品；N 由 pgbench -D nprod=N 傳入，在 q01_nprod 跑。
\set pid random(1, :nprod)
UPDATE products
SET view_count = view_count + 1
WHERE product_id = :pid;
