"""استعلامات فاتورة البيع."""

from app import db


def insert(cur, sys_no, serial, doc_date, customer_id, sales_rep_id, warehouse_id,
           payment, notes, treasury_id=None):
    cur.execute(
        "INSERT INTO sales_invoices(sys_no, serial, doc_date, customer_id, sales_rep_id, "
        "warehouse_id, payment, notes, total, treasury_id) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,0,%s) "
        "RETURNING id",
        (sys_no, serial or "", doc_date, customer_id, sales_rep_id, warehouse_id,
         payment, notes or "", treasury_id))
    return cur.fetchone()["id"]


def insert_line(cur, doc_id, lot_id, warehouse_id, kilos, count_tops, price,
                cost_per_kg=None):
    cur.execute(
        "INSERT INTO sales_invoice_lines(doc_id, lot_id, warehouse_id, kilos, count_tops, "
        "price, cost_per_kg) VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (doc_id, lot_id, warehouse_id, kilos, count_tops, price, cost_per_kg))


def delete_lines(cur, doc_id):
    cur.execute("DELETE FROM sales_invoice_lines WHERE doc_id = %s", (doc_id,))


def set_total(cur, doc_id, total):
    cur.execute("UPDATE sales_invoices SET total = %s, updated_at = now() WHERE id = %s",
                (total, doc_id))


def update_header(cur, doc_id, doc_date, customer_id, sales_rep_id, warehouse_id,
                  payment, serial, notes, treasury_id=None):
    cur.execute(
        "UPDATE sales_invoices SET doc_date = %s, customer_id = %s, sales_rep_id = %s, "
        "warehouse_id = %s, payment = %s, serial = %s, notes = %s, treasury_id = %s, "
        "updated_at = now() WHERE id = %s",
        (doc_date, customer_id, sales_rep_id, warehouse_id, payment, serial or "",
         notes or "", treasury_id, doc_id))


def lots_for_sale(warehouse_id):
    if not warehouse_id:
        return []
    return db.query(
        "SELECT l.id, l.lot_no, b.kilos AS kilos_available, "
        "b.count_tops AS count_available, l.kilos_available AS lot_total, "
        "l.cost_per_kg, l.sale_price, l.stage, b.warehouse_id, p.name AS product, "
        "CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, w.name AS warehouse "
        "FROM stock_balances b JOIN lots l ON l.id = b.lot_id "
        "JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "JOIN warehouses w ON w.id = b.warehouse_id "
        "WHERE l.stage IN ('ready', 'dyed') AND l.status = 'active' "

        "AND b.warehouse_id = %s ORDER BY l.id", (warehouse_id,))


def header(doc_id):
    """هيدر الفاتورة بأرقام الأطراف (للتعديل)."""
    rows = db.query(
        "SELECT id, sys_no, serial, doc_date, customer_id, sales_rep_id, "
        "warehouse_id, payment, notes, status, treasury_id, "
        "COALESCE(discount, 0) AS discount, COALESCE(gross_total, 0) AS gross_total, "
        "total FROM sales_invoices WHERE id = %s",
        (doc_id,))
    return rows[0] if rows else None


def docs(limit=200):
    return db.query(
        "SELECT i.id, i.sys_no, i.serial, i.doc_date, c.name AS party, "
        "COALESCE(w.name, '—') AS warehouse, COALESCE(r.name, '—') AS rep, "
        "CASE i.payment WHEN 'cash' THEN 'نقدي' ELSE 'آجل' END AS payment, i.status, "
        "COALESCE(SUM(l.kilos), 0) AS kilos, COALESCE(SUM(l.count_tops), 0) AS count_tops, "
        "i.total "
        "FROM sales_invoices i JOIN customers c ON c.id = i.customer_id "
        "LEFT JOIN sales_reps r ON r.id = i.sales_rep_id "
        "LEFT JOIN warehouses w ON w.id = i.warehouse_id "
        "LEFT JOIN sales_invoice_lines l ON l.doc_id = i.id "
        "GROUP BY i.id, c.name, r.name, w.name "
        "ORDER BY i.sys_no DESC LIMIT %s", (limit,))


def lines(doc_id):
    return db.query(
        "SELECT l.id, l.kilos, l.count_tops, l.price, l.kilos * l.price AS total, "
        "lt.lot_no, p.name AS product, CASE WHEN lt.stage = 'raw' THEN NULL ELSE c.name END AS color, l.lot_id, l.warehouse_id "
        "FROM sales_invoice_lines l JOIN lots lt ON lt.id = l.lot_id "
        "JOIN products p ON p.id = lt.product_id "
        "LEFT JOIN colors c ON c.id = lt.color_id "
        "WHERE l.doc_id = %s ORDER BY l.id", (doc_id,))


def last_price(customer_id, lot_id):
    return db.query(
        "SELECT sl.price FROM sales_invoice_lines sl "
        "JOIN sales_invoices i ON i.id = sl.doc_id "
        "WHERE sl.lot_id = %s AND i.customer_id = %s ORDER BY sl.id DESC LIMIT 1",
        (lot_id, customer_id))
