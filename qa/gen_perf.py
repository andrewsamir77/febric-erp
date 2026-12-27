"""توليد بيانات سنتين للأداء: 500 عميل، 5,000 لوط، 20,000 فاتورة، 100,000 حركة.

INSERT مباشر على الجداول (الخدمات بتاخد ساعات). البيانات متسقة في اللي التقارير
بتقراه: lots + stock_ledger + sales_invoices + lines + journal_entries/lines
(قيود متوازنة).

التشغيل: python3 qa/gen_perf.py
"""
import os
import random
import sys
import time
from decimal import Decimal

REPO = "/workspace/feb"
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import psycopg2                                          # noqa: E402
from psycopg2.extras import execute_values                # noqa: E402

D = Decimal
PG = {"host": "127.0.0.1", "port": 5544, "user": "sandbox", "dbname": "perf_run"}
N_CUSTOMERS = 500
N_LOTS = 5000
N_INVOICES = 20000
N_MOVES = 100000
DAYS = 730


def main():
    random.seed(7)
    c = psycopg2.connect(**PG)
    cur = c.cursor()
    t0 = time.time()

    execute_values(cur,
                   "INSERT INTO customers(name, phone, active) VALUES %s",
                   [("عميل أداء %d" % i, "0100%07d" % i, True)
                    for i in range(1, N_CUSTOMERS + 1)])
    cur.execute("SELECT id FROM customers ORDER BY id")
    customers = [r[0] for r in cur.fetchall()]

    cur.execute("SELECT id FROM products LIMIT 1")
    product = cur.fetchone()[0]
    cur.execute("SELECT id FROM colors LIMIT 1")
    color = cur.fetchone()[0]
    cur.execute("SELECT id FROM warehouses ORDER BY id LIMIT 1")
    wh = cur.fetchone()[0]

    execute_values(cur,
                   "INSERT INTO lots(lot_no, product_id, color_id, stage, warehouse_id, "
                   "kilos, count_tops, cost_per_kg, sale_price, status, received) "
                   "VALUES %s",
                   [("P%05d/1" % i, product, color, "ready", wh, 100, 10, 50, 120,
                     "active", True) for i in range(1, N_LOTS + 1)])
    cur.execute("SELECT id FROM lots ORDER BY id")
    lots = [r[0] for r in cur.fetchall()]
    print("customers", len(customers), "lots", len(lots), "%.1fs" % (time.time() - t0), flush=True)

    # حسابات
    cur.execute("SELECT id, code FROM accounts")
    acct = {code: aid for aid, code in cur.fetchall()}
    ar = acct.get("1200-perf")
    if ar is None:
        cur.execute("INSERT INTO accounts(code, name, kind, is_group) "
                    "VALUES ('1200-perf', 'عملاء الأداء', 'asset', false) "
                    "RETURNING id")
        ar = cur.fetchone()[0]
    rev = acct.get("4100")
    if rev is None:
        raise SystemExit("حساب 4100 مش موجود")

    inv_rows, line_rows, move_rows, entry_rows, jl_rows = [], [], [], [], []
    for n in range(1, N_INVOICES + 1):
        day = int(n * DAYS / N_INVOICES)
        date = "2025-01-01"
        qty = D(random.choice(["5", "10", "15", "20"]))
        price = D("120")
        total = qty * price
        cust = customers[n % len(customers)]
        inv_rows.append((n, 100000 + n, date, cust, wh, "credit", total, total, 0,
                         "posted"))
        lot_id = lots[n % len(lots)]
        line_rows.append((n, lot_id, wh, qty, 1, price, D("50")))
        move_rows.append(("2025-01-01", "sales_invoice", n, lot_id, wh, -qty, -1))
        entry_rows.append((n, 100000 + n, date, "بيع %d" % n, "sales_invoices", n, "posted"))
        jl_rows.append((n, ar, total, 0))
        jl_rows.append((n, rev, 0, total))

    # حركات إضافية لحد 100 ألف
    extra = N_MOVES - len(move_rows)
    for k in range(extra):
        move_rows.append(("2025-01-01", "perf_seed", k + 1, lots[k % len(lots)], wh,
                          D("0.001"), 0))

    execute_values(cur,
                   "INSERT INTO sales_invoices(id, sys_no, doc_date, customer_id, "
                   "warehouse_id, payment, total, gross_total, discount, status) "
                   "VALUES %s", inv_rows)
    execute_values(cur,
                   "INSERT INTO sales_invoice_lines(doc_id, lot_id, warehouse_id, kilos, "
                   "count_tops, price, cost_per_kg) VALUES %s", line_rows)
    execute_values(cur,
                   "INSERT INTO stock_ledger(ts, doc_type, doc_id, lot_id, warehouse_id, "
                   "kilos, count_tops) VALUES %s", move_rows)
    execute_values(cur,
                   "INSERT INTO journal_entries(id, sys_no, entry_date, description, "
                   "source_type, source_id, status) VALUES %s", entry_rows)
    execute_values(cur,
                   "INSERT INTO journal_lines(entry_id, account_id, debit, credit) "
                   "VALUES %s", jl_rows)
    c.commit()
    print("inserted invoices", len(inv_rows), "lines", len(line_rows),
          "moves", len(move_rows), "entries", len(entry_rows),
          "in %.1fs" % (time.time() - t0), flush=True)
    cur.execute("ANALYZE")
    for table in ("customers", "lots", "sales_invoices", "sales_invoice_lines",
                  "stock_ledger", "journal_entries", "journal_lines"):
        cur.execute("SELECT setval(pg_get_serial_sequence(%s, 'id'), "
                    "COALESCE((SELECT MAX(id) FROM " + table + "), 1))", (table,))
    c.commit()
    print("analyzed + sequences reset", flush=True)


if __name__ == "__main__":
    main()
