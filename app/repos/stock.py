"""دفتر حركات المخزون (stock_ledger) وأرصدة المخازن (stock_balances).

الدفتر إلحاقي: بنضيف حركة بس، ومفيش تعديل ولا حذف (trigger في قاعدة البيانات).
الرصيد المجمّع بيتحدّث في نفس المعاملة، والاختبارات بتتحقق إن الاتنين متساويين.
"""

from app import db
from app.money import D


def lock_balance(cur, lot_id, warehouse_id):
    """يقفل صف رصيد اللوط في المخزن قبل التحقق (SELECT ... FOR UPDATE)."""
    cur.execute(
        "INSERT INTO stock_balances(lot_id, warehouse_id, kilos, count_tops) "
        "VALUES (%s, %s, 0, 0) ON CONFLICT (lot_id, warehouse_id) DO NOTHING",
        (lot_id, warehouse_id))
    cur.execute(
        "SELECT kilos, count_tops FROM stock_balances "
        "WHERE lot_id = %s AND warehouse_id = %s FOR UPDATE",
        (lot_id, warehouse_id))
    return cur.fetchone()


def balance(cur, lot_id, warehouse_id):
    cur.execute(
        "SELECT kilos, count_tops FROM stock_balances "
        "WHERE lot_id = %s AND warehouse_id = %s FOR UPDATE",
        (lot_id, warehouse_id))
    return cur.fetchone()


def post(cur, doc_type, doc_id, lot_id, warehouse_id, kilos, count_tops,
         user_id=None, doc_line_id=None, note=""):
    """يضيف حركة في الدفتر ويحدّث الرصيد المجمّع وإجمالي اللوط في نفس المعاملة."""
    kilos = D(kilos)
    count_tops = int(count_tops or 0)
    if kilos == 0 and count_tops == 0:
        return
    cur.execute(
        "INSERT INTO stock_ledger(doc_type, doc_id, doc_line_id, lot_id, warehouse_id, "
        "kilos, count_tops, user_id, note) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (doc_type, doc_id, doc_line_id, lot_id, warehouse_id, kilos, count_tops,
         user_id, note or ""))
    cur.execute(
        "INSERT INTO stock_balances(lot_id, warehouse_id, kilos, count_tops) "
        "VALUES (%s,%s,%s,%s) ON CONFLICT (lot_id, warehouse_id) DO UPDATE "
        "SET kilos = stock_balances.kilos + EXCLUDED.kilos, "
        "count_tops = stock_balances.count_tops + EXCLUDED.count_tops",
        (lot_id, warehouse_id, kilos, count_tops))
    cur.execute(
        "UPDATE lots SET kilos_available = kilos_available + %s, "
        "count_available = count_available + %s WHERE id = %s",
        (kilos, count_tops, lot_id))


def ledger_rows(lot_id=None, warehouse_id=None, doc_type=None, doc_id=None):
    sql = "SELECT * FROM stock_ledger WHERE 1 = 1"
    params = []
    if lot_id is not None:
        sql += " AND lot_id = %s"
        params.append(lot_id)
    if warehouse_id is not None:
        sql += " AND warehouse_id = %s"
        params.append(warehouse_id)
    if doc_type is not None:
        sql += " AND doc_type = %s"
        params.append(doc_type)
    if doc_id is not None:
        sql += " AND doc_id = %s"
        params.append(doc_id)
    return db.query(sql + " ORDER BY id", tuple(params))


def sum_ledger(lot_id=None, warehouse_id=None):
    sql = ("SELECT COALESCE(SUM(kilos), 0) AS kilos, "
           "COALESCE(SUM(count_tops), 0) AS count_tops FROM stock_ledger WHERE 1 = 1")
    params = []
    if lot_id is not None:
        sql += " AND lot_id = %s"
        params.append(lot_id)
    if warehouse_id is not None:
        sql += " AND warehouse_id = %s"
        params.append(warehouse_id)
    row = db.query(sql, tuple(params))[0]
    return D(row["kilos"]), int(row["count_tops"])


def balances_for_lot(lot_id):
    return db.query(
        "SELECT b.warehouse_id, w.name AS warehouse, b.kilos, b.count_tops "
        "FROM stock_balances b JOIN warehouses w ON w.id = b.warehouse_id "
        "WHERE b.lot_id = %s AND (b.kilos <> 0 OR b.count_tops <> 0) "
        "ORDER BY w.name", (lot_id,))


def warehouses_of_lot(cur, lot_id):
    cur.execute("SELECT warehouse_id FROM stock_balances WHERE lot_id = %s "
                "AND (kilos <> 0 OR count_tops <> 0) ORDER BY warehouse_id", (lot_id,))
    return [r["warehouse_id"] for r in cur.fetchall()]


def warehouse_stock(warehouse_id):
    return db.query(
        "SELECT l.lot_no, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, l.stage, "
        "b.kilos AS kilos_available, b.count_tops AS count_available, l.cost_per_kg, "
        "b.kilos * l.cost_per_kg AS value "
        "FROM stock_balances b JOIN lots l ON l.id = b.lot_id "
        "JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE b.warehouse_id = %s AND (b.kilos <> 0 OR b.count_tops <> 0) "
        "ORDER BY l.lot_no", (warehouse_id,))


def all_balances():
    return db.query(
        "SELECT lot_id, warehouse_id, kilos, count_tops FROM stock_balances "
        "WHERE kilos <> 0 OR count_tops <> 0 ORDER BY lot_id, warehouse_id")


def lot_total(lot_id):
    row = db.query("SELECT kilos_available, count_available FROM lots WHERE id = %s",
                   (lot_id,))
    if not row:
        return D(0), 0
    return D(row[0]["kilos_available"]), int(row[0]["count_available"])
