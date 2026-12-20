#!/usr/bin/env bash
# 交易實驗（說明書五.8）：系統實際跑在哪個隔離級別？證據四段：
#   1. 伺服器／資料庫／角色設定（查正式資料庫 q01，只讀）
#   2. 系統每一條連線路徑「實際拿到」的級別：psql、pgbench（壓測）、asyncpg（網站、載入器、本實驗）
#   3. 程式碼裡所有指定隔離級別的地方（不含本實驗 tx/ 與防禦題 defense/）
#   4. READ COMMITTED 下仍會發生的異常（tx/rc_anomalies.py，跑在 q01_tx）
# 用法（在 project/ 執行）：bash tx/isolation.sh > tx/out/<批次>/isolation.txt
set -euo pipefail
cd "$(dirname "$0")/.."
PROD=${TX_SRC:-q01}
DB=${TX_DB:-q01_tx}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

echo "== 1. 設定（$PROD，只讀查詢）"
psql -X -P pager=off -d "$PROD" \
  -c "SHOW default_transaction_isolation" \
  -c "SELECT name, setting, source, boot_val FROM pg_settings WHERE name IN ('default_transaction_isolation', 'transaction_isolation')" \
  -c "SELECT coalesce(d.datname, '(所有資料庫)') AS database, coalesce(r.rolname, '(所有角色)') AS role, s.setconfig
      FROM pg_db_role_setting s LEFT JOIN pg_database d ON d.oid = s.setdatabase LEFT JOIN pg_roles r ON r.oid = s.setrole"
echo "（上表若沒有 default_transaction_isolation，代表沒有任何資料庫或角色改過預設）"

echo
echo "== 2. 各條連線路徑實際拿到的級別（連 $PROD）"
echo -n "psql（libpq 預設）：                  "
psql -X -At -d "$PROD" -c "SELECT current_setting('transaction_isolation')"
printf "SELECT current_setting('transaction_isolation') AS iso \\\\gset\n\\\\shell echo pgbench（主實驗壓測的連線方式）：     :iso\n" > "$TMP/iso.sql"
pgbench -n -t 1 -c 1 -f "$TMP/iso.sql" "$PROD" 2>/dev/null | grep "pgbench（" || true
python3 - "$PROD" <<'EOF'
import asyncio, sys, asyncpg
async def main(db):
    c = await asyncpg.connect(database=db)
    q = "SELECT current_setting('transaction_isolation')"
    print(f"asyncpg 不開交易（載入器、網站讀取、回寫程式）：{await c.fetchval(q)}")
    async with c.transaction(isolation='read_committed'):   # 與 web/server.py 結帳相同的寫法
        print(f"asyncpg 結帳交易（web/server.py）：   {await c.fetchval(q)}")
    async with c.transaction():                              # asyncpg 不指定級別時的預設
        print(f"asyncpg transaction() 不指定級別：    {await c.fetchval(q)}")
    await c.close()
asyncio.run(main(sys.argv[1]))
EOF
echo "place_order() 不自己開交易，跑在呼叫它的交易裡，所以級別就是上面呼叫端的級別。"

echo
echo "== 3. 程式碼裡指定隔離級別的地方（grep，不含 tx/、defense/、results/）"
grep -rn -i -E "isolation|default_transaction_isolation|set transaction" \
  --include='*.py' --include='*.sql' --include='*.sh' --include='*.js' . \
  | grep -v -E '^\./(tx|defense|results)/' | grep -v '/__pycache__/' || echo "（沒有）"

echo
echo "== 4. READ COMMITTED 下仍會發生的異常（$DB）"
python3 tx/rc_anomalies.py --db "$DB"
