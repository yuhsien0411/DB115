#!/usr/bin/env bash
# 交易實驗（說明書五.8）：建專用資料庫 q01_tx（由正式資料庫 q01 複製），不動 q01 本身。
#   1. createdb -T q01 q01_tx（q01 不能有其他連線：先關網站、壓測、psql）
#   2. tx/functions.sql：tx_reset()、place_order_atomic()
#   3. 從正本 place_order() 產生 place_order_nolock()：只刪掉 FOR UPDATE 一處，印出 diff 當證據
#   4. tx_reset(1000000)：清掉實驗訂單，庫存全部設為 100 萬
# 用法（在 project/ 執行）：bash tx/setup.sh
# 環境變數：TX_DB（預設 q01_tx）、TX_SRC（預設 q01）。已有 q01_tx 會先刪掉重建。
set -euo pipefail
cd "$(dirname "$0")"
DB=${TX_DB:-q01_tx}
SRC=${TX_SRC:-q01}
[ "$DB" != "$SRC" ] || { echo "TX_DB 不能等於 TX_SRC"; exit 1; }

echo "== PostgreSQL：$(psql -X -At -d postgres -c 'SHOW server_version')；來源 $SRC → 實驗庫 $DB"
busy=$(psql -X -At -d postgres -c "SELECT count(*) FROM pg_stat_activity WHERE datname = '$SRC'")
if [ "$busy" != 0 ]; then
  echo "$SRC 還有 $busy 條連線（網站？壓測？psql？），createdb -T 需要來源庫沒有連線："
  psql -X -d postgres -c "SELECT pid, application_name, state, left(query, 60) AS query FROM pg_stat_activity WHERE datname = '$SRC'"
  exit 1
fi
dropdb --if-exists "$DB"
createdb -T "$SRC" "$DB"
echo "== 已複製 $SRC → $DB（$(psql -X -At -d postgres -c "SELECT pg_size_pretty(pg_database_size('$DB'))")）"

psql -X -q -v ON_ERROR_STOP=1 -d "$DB" -f functions.sql

# place_order_nolock：取正本定義，只改函式名與 FOR UPDATE 那一行（和 defense/d11_make_nolock.sh 同一個替換）
DEF=$(psql -X -At -d "$DB" -c "SELECT pg_get_functiondef('place_order(int,int[],int[])'::regprocedure)")
NEW=$(sed -e 's/FUNCTION public.place_order(/FUNCTION public.place_order_nolock(/' \
          -e 's/          ORDER BY product_id FOR UPDATE) l;/          ORDER BY product_id) l;   -- ← 交易實驗：FOR UPDATE 拿掉了/' <<<"$DEF")
grep -q "交易實驗：FOR UPDATE 拿掉了" <<<"$NEW" || { echo "替換失敗：正本 place_order() 的 FOR UPDATE 那一行和預期不同"; exit 1; }
psql -X -q -v ON_ERROR_STOP=1 -d "$DB" <<<"$NEW"
echo "== place_order（正本）→ place_order_nolock 的完整差異（只有這兩處）："
diff <(echo "$DEF") <(echo "$NEW") || true

psql -X -q -v ON_ERROR_STOP=1 -d "$DB" -c "CALL tx_reset(1000000)" -c "VACUUM (ANALYZE) products, orders, order_items"
echo "== 函式清單："
psql -X -d "$DB" -c "SELECT p.proname, pg_get_function_identity_arguments(p.oid) AS args FROM pg_proc p
  JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'public'
  AND p.proname IN ('place_order', 'place_order_nolock', 'place_order_atomic', 'tx_reset') ORDER BY 1"
echo "== 完成"
