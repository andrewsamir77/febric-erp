"""استعلامات العينات."""

from app import db


def insert(cur, sys_no, serial, doc_date, customer_id, warehouse_id, notes):
    cur.execute(
        "INSERT INTO samples(sys_no, serial, doc_date, customer_id, warehouse_id, notes) "
        "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
        (sys_no, serial or "", doc_date, customer_id or None, warehouse_id, notes or ""))
    return cur.fetchone()["id"]


def insert_line(cur, doc_id, lot_id, kilos, count_tops):
    cur.execute(
        "INSERT INTO sample_lines(doc_id, lot_id, kilos, count_tops) VALUES (%s,%s,%s,%s)",
        (doc_id, lot_id, kilos, count_tops))


def docs(limit=200):
    return db.query(
        "SELECT s.id, s.sys_no, s.serial, s.doc_date, s.notes, "
        "COALESCE(c.name, '—') AS party, w.name AS warehouse, "
        "COALESCE(sum(sl.kilos), 0) AS kilos, "
        "COALESCE(sum(sl.count_tops), 0) AS count_tops, s.status "
        "FROM samples s "
        "LEFT JOIN customers c ON c.id = s.customer_id "
        "JOIN warehouses w ON w.id = s.warehouse_id "
        "LEFT JOIN sample_lines sl ON sl.doc_id = s.id "
        "GROUP BY s.id, s.sys_no, s.serial, s.doc_date, s.notes, c.name, w.name, "
        "s.status "
        "ORDER BY s.id DESC LIMIT %s", (limit,))


def lines(doc_id):
    return db.query(
        "SELECT sl.lot_id, l.lot_no, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, "
        "sl.kilos, sl.count_tops, l.cost_per_kg "
        "FROM sample_lines sl JOIN lots l ON l.id = sl.lot_id "
        "JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE sl.doc_id = %s ORDER BY sl.id", (doc_id,))


def lots_for_sample(warehouse_id):
    if not warehouse_id:
        return []
    return db.query(
        "SELECT l.id, l.lot_no, l.stage, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, "
        "b.kilos AS kilos_available, b.count_tops AS count_available, l.cost_per_kg "
        "FROM stock_balances b JOIN lots l ON l.id = b.lot_id "
        "JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE b.warehouse_id = %s AND l.stage IN ('ready', 'dyed') "
        "AND l.status = 'active' AND (b.kilos > 0 OR b.count_tops > 0) ORDER BY l.id",
        (warehouse_id,))
