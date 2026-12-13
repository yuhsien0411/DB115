#!/usr/bin/env bash
# 建立實驗 B（對照實驗設計書）用的 q01_nprod：由 q01 複製，products 補到 10,000 列。
#
#   bash tools/make_nprod.sh              # 建立；已存在就拒絕
#   bash tools/make_nprod.sh --recreate   # 先 dropdb q01_nprod 再建（只刪 q01_nprod）
#
# createdb -T q01 需要 q01 上沒有其他連線（網站、psql 都要先關）。
# 新增的 product_id 1,001–10,000：name＝'Product <id>'，category 照前 1,000 件輪流，
# price、stock 照 product_id 對 1,000 取餘數的那一件（範圍與原資料相同），view_count＝0。
set -euo pipefail
DB=q01_nprod
N=10000
if [ "${1:-}" = "--recreate" ]; then
  dropdb --if-exists "$DB"
elif [ -n "${1:-}" ]; then
  echo "未知參數：$1" >&2; exit 64
fi
if psql -X -At -d postgres -c "SELECT 1 FROM pg_database WHERE datname = '$DB'" | grep -q 1; then
  echo "$DB 已存在；要重建請加 --recreate" >&2
  exit 1
fi
createdb -T q01 "$DB"
psql -X -q -v ON_ERROR_STOP=1 -d "$DB" <<SQL
INSERT INTO products (product_id, name, category, price, stock, view_count)
SELECT g, 'Product ' || g, src.category, src.price, src.stock, 0
FROM generate_series(1001, $N) AS g
JOIN products src ON src.product_id = ((g - 1) % 1000) + 1;
VACUUM (ANALYZE) products;
SQL
psql -X -At -d "$DB" -c "SELECT 'products=' || count(*) || ', max_id=' || max(product_id) FROM products"
