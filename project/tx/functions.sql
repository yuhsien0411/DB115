-- 交易實驗（說明書五.8）用的物件，只建在專用資料庫 q01_tx（tx/setup.sh 會呼叫）。
-- 正本 place_order()（schema.sql，修法一：FOR UPDATE）原封不動；這裡只新增：
--   tx_reset(p_stock)          每回合前重設：清掉實驗訂單、庫存全部設為 p_stock
--   place_order_atomic(...)    修法二：原子條件更新 UPDATE … WHERE stock >= qty
-- 重現用的 place_order_nolock() 不寫在這裡，由 setup.sh 從正本自動產生（只刪掉 FOR UPDATE 一處），
-- 保證和正本只差那一處；修法三（SERIALIZABLE）就是 nolock 版原封不動、改在 SERIALIZABLE 下執行。

-- 重設：order_requests 指向 orders，要先刪；seed 的 100 萬筆訂單沒有 'pending'，不受影響
CREATE OR REPLACE PROCEDURE tx_reset(p_stock int) LANGUAGE sql AS $$
    DELETE FROM order_requests;
    DELETE FROM cart_items;
    DELETE FROM order_items i USING orders o WHERE i.order_id = o.order_id AND o.status = 'pending';
    DELETE FROM orders WHERE status = 'pending';
    UPDATE products SET stock = p_stock;
$$;

-- 修法二：不先鎖、不先讀，「有貨才扣」寫成一句 UPDATE。
-- READ COMMITTED 下，若那一列正被別人改，這句會等對方結束，再用「最新版本」重新檢查 WHERE stock >= qty
-- （PostgreSQL 的 EvalPlanQual 重新檢查）；對方已經扣到不夠，就更新 0 列。檢查和扣減之間沒有空隙。
-- 多品項訂單：依 product_id 由小到大逐件扣（與正本同樣的上鎖順序，避免死結）；
-- 任一件扣不到，就丟出自訂錯誤、由內層 EXCEPTION 區塊接住，前面已扣的商品隨子交易一起退回，回傳 NULL。
-- 代價：每次呼叫都進入一個 EXCEPTION 區塊（PL/pgSQL 會開一個子交易）。
-- 參數檢查、合併重複商品、寫 orders／order_items 的 SQL 與正本相同；只有「鎖＋檢查＋扣庫存」換掉。
CREATE OR REPLACE FUNCTION place_order_atomic(p_customer int, p_products int[], p_qty int[])
RETURNS int LANGUAGE plpgsql AS $$
DECLARE
    v_pids int[];
    v_qtys int[];
    v_order int;
    i int;
BEGIN
    IF coalesce(cardinality(p_products), 0) = 0
       OR cardinality(p_products) <> coalesce(cardinality(p_qty), -1)
       OR EXISTS (SELECT 1 FROM unnest(p_qty) AS q WHERE q IS NULL OR q <= 0) THEN
        RAISE EXCEPTION 'place_order: 商品與數量陣列須等長、非空，數量須為正整數';
    END IF;

    SELECT array_agg(pid ORDER BY pid), array_agg(qty ORDER BY pid) INTO v_pids, v_qtys
    FROM (SELECT pid, sum(qty)::int AS qty
          FROM unnest(p_products, p_qty) AS x(pid, qty) GROUP BY pid) g;

    BEGIN
        FOR i IN 1 .. cardinality(v_pids) LOOP
            UPDATE products SET stock = stock - v_qtys[i]
            WHERE product_id = v_pids[i] AND stock >= v_qtys[i];
            IF NOT FOUND THEN  -- 商品不存在或庫存不足
                RAISE EXCEPTION USING ERRCODE = 'QS001', MESSAGE = 'place_order_atomic: 庫存不足';
            END IF;
        END LOOP;
    EXCEPTION WHEN SQLSTATE 'QS001' THEN
        RETURN NULL;
    END;

    v_order := nextval('q01_order_id_seq');
    INSERT INTO orders (order_id, customer_id, order_date, status, amount)
    SELECT v_order, p_customer, current_date, 'pending', sum(p.price * x.qty)
    FROM unnest(v_pids, v_qtys) AS x(pid, qty) JOIN products p ON p.product_id = x.pid;

    INSERT INTO order_items (order_id, line_no, product_id, quantity, unit_price)
    SELECT v_order, x.ord, x.pid, x.qty, p.price
    FROM unnest(v_pids, v_qtys) WITH ORDINALITY AS x(pid, qty, ord)
    JOIN products p ON p.product_id = x.pid;
    RETURN v_order;
END $$;
