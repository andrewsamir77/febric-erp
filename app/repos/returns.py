"""استعلامات المرتجعات (مورد خام، مورد جاهز، عميل)."""

from app import db


def insert_supplier(cur, sys_no, serial, doc_date, kind, supplier_id, dyehouse_id,
                    warehouse_id, notes):
    cur.execute(
        "INSERT INTO returns_supplier(sys_no, serial, doc_date, kind, supplier_id, "
        "dyehouse_id, warehouse_id, notes, total) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,0) RETURNING id",
        (sys_no, serial or "", doc_date, kind, supplier_id, dyehouse_id, warehouse_id,
         notes or ""))
    return cur.fetchone()["id"]


def insert_supplier_line(cur, doc_id, lot_id, warehouse_id, kilos, count_tops, price, total):
    cur.execute(
        "INSERT INTO return_supplier_lines(doc_id, lot_id, warehouse_id, kilos, "
        "count_tops, price, total) VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (doc_id, lot_id, warehouse_id, kilos, count_tops, price, total))


def set_supplier_total(cur, doc_id, total):
    cur.execute("UPDATE returns_supplier SET total = %s WHERE id = %s", (total, doc_id))


def insert_customer(cur, sys_no, serial, doc_date, customer_id, sales_rep_id,
                    warehouse_id, notes):
    cur.execute(
        "INSERT INTO returns_customer(sys_no, serial, doc_date, customer_id, "
        "sales_rep_id, warehouse_id, notes, total) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,0) RETURNING id",
        (sys_no, serial or "", doc_date, customer_id, sales_rep_id, warehouse_id,
         notes or ""))
    return cur.fetchone()["id"]


def insert_customer_line(cur, doc_id, lot_id, warehouse_id, kilos, count_tops, price,
                         total, sale_line_id=None, cost_per_kg=None):
    cur.execute(
        "INSERT INTO return_customer_lines(doc_id, lot_id, warehouse_id, kilos, "
        "count_tops, price, total, sale_line_id, cost_per_kg) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (doc_id, lot_id, warehouse_id, kilos, count_tops, price, total, sale_line_id,
         cost_per_kg))


def set_customer_total(cur, doc_id, total):
    cur.execute("UPDATE returns_customer SET total = %s WHERE id = %s", (total, doc_id))


def dyehouses_with_lots(supplier_id):
    if not supplier_id:
        return []
    return db.query(
        "SELECT DISTINCT d.id, d.name FROM lots l "
        "JOIN dyehouses d ON d.id = l.dyehouse_id "
        "LEFT JOIN (SELECT lot_id, SUM(kilos) AS k FROM return_supplier_lines "
        "           GROUP BY lot_id) r ON r.lot_id = l.id "
        "WHERE l.supplier_id = %s AND l.stage = 'raw' AND l.received = FALSE "
        "AND l.status = 'active' AND l.kilos - COALESCE(r.k, 0) > 0 ORDER BY d.name",
        (supplier_id,))


def lots_for_supplier_return(kind, supplier_id, place_id=None):
    if not supplier_id:
        return []
    if kind == "ready":
        sql = ("SELECT l.id, l.lot_no, l.stage, b.warehouse_id, p.name AS product, "
               "CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, b.kilos AS kilos_available, "
               "b.count_tops AS count_available, l.kilos_available AS lot_total, "
               "l.cost_per_kg "
               "FROM lots l JOIN stock_balances b ON b.lot_id = l.id "
               "JOIN products p ON p.id = l.product_id "
               "LEFT JOIN colors c ON c.id = l.color_id "
               "WHERE l.supplier_id = %s AND l.stage = 'ready' AND l.status = 'active' "
               "AND (b.kilos > 0 OR b.count_tops > 0)")
        params = [supplier_id]
        if place_id:
            sql += " AND b.warehouse_id = %s"
            params.append(place_id)
        return db.query(sql + " ORDER BY l.id", tuple(params))
    sql = ("SELECT l.id, l.lot_no, l.stage, l.dyehouse_id, p.name AS product, "
           "CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, l.kilos - COALESCE(r.k, 0) AS sent_kilos, "
           "l.count_tops - COALESCE(r.c, 0) AS sent_count, l.cost_per_kg "
           "FROM lots l JOIN products p ON p.id = l.product_id "
           "LEFT JOIN colors c ON c.id = l.color_id "
           "LEFT JOIN (SELECT lot_id, SUM(kilos) AS k, SUM(count_tops) AS c "
           "           FROM return_supplier_lines GROUP BY lot_id) r ON r.lot_id = l.id "
           "WHERE l.supplier_id = %s AND l.stage = 'raw' AND l.received = FALSE "
           "AND l.status = 'active' AND l.kilos - COALESCE(r.k, 0) > 0")
    params = [supplier_id]
    if place_id:
        sql += " AND l.dyehouse_id = %s"
        params.append(place_id)
    return db.query(sql + " ORDER BY l.id", tuple(params))


def lots_for_customer_return(customer_id):
    if not customer_id:
        return []
    rows = db.query(
        "SELECT l.id, l.lot_no, l.stage, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, "
        "l.cost_per_kg, l.sale_price, w.name AS warehouse, "
        "(SELECT sl2.price FROM sales_invoice_lines sl2 "
        " JOIN sales_invoices si2 ON si2.id = sl2.doc_id "
        " WHERE sl2.lot_id = l.id AND si2.customer_id = %s "
        " ORDER BY sl2.id DESC LIMIT 1) AS last_sale_price, "
        "SUM(sl.kilos) AS sold_kilos, SUM(sl.count_tops) AS sold_count, "
        "COALESCE((SELECT SUM(rl.kilos) FROM return_customer_lines rl "
        "          JOIN returns_customer rc ON rc.id = rl.doc_id "
        "          WHERE rl.lot_id = l.id AND rc.customer_id = %s "
        "            AND rc.status = 'posted'), 0) AS back_kilos, "
        "COALESCE((SELECT SUM(rl.count_tops) FROM return_customer_lines rl "
        "          JOIN returns_customer rc ON rc.id = rl.doc_id "
        "          WHERE rl.lot_id = l.id AND rc.customer_id = %s "
        "            AND rc.status = 'posted'), 0) AS back_count "
        "FROM sales_invoice_lines sl JOIN sales_invoices i ON i.id = sl.doc_id "
        "JOIN lots l ON l.id = sl.lot_id JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "LEFT JOIN warehouses w ON w.id = l.warehouse_id "
        "WHERE i.customer_id = %s AND i.status = 'posted' "
        "GROUP BY l.id, p.name, c.name, w.name ORDER BY l.id",
        (customer_id, customer_id, customer_id, customer_id))
    out = []
    for r in rows:
        left_k = r["sold_kilos"] - r["back_kilos"]
        left_c = int(r["sold_count"]) - int(r["back_count"])
        if left_k > 0 or left_c > 0:
            r = dict(r)
            r["left_kilos"] = left_k
            r["left_count"] = left_c
            out.append(r)
    return out


def sold_and_returned(cur, lot_id, customer_id):
    cur.execute(
        "SELECT COALESCE(SUM(l.kilos),0) AS k, COALESCE(SUM(l.count_tops),0) AS c "
        "FROM sales_invoice_lines l JOIN sales_invoices i ON i.id = l.doc_id "
        "WHERE l.lot_id = %s AND i.customer_id = %s AND i.status = 'posted'",
        (lot_id, customer_id))
    sold = cur.fetchone()
    cur.execute(
        "SELECT COALESCE(SUM(l.kilos),0) AS k, COALESCE(SUM(l.count_tops),0) AS c "
        "FROM return_customer_lines l JOIN returns_customer r ON r.id = l.doc_id "
        "WHERE l.lot_id = %s AND r.customer_id = %s AND r.status = 'posted'",
        (lot_id, customer_id))
    back = cur.fetchone()
    return sold, back


def supplier_docs(kind, limit=200):
    return db.query(
        "SELECT r.id, r.sys_no, r.serial, r.doc_date, s.name AS party, "
        "COALESCE(d.name, '—') AS dyehouse, COALESCE(w.name, '—') AS warehouse, "
        "r.status, COALESCE(SUM(l.kilos), 0) AS kilos, "
        "COALESCE(SUM(l.count_tops), 0) AS count_tops, r.total "
        "FROM returns_supplier r JOIN suppliers s ON s.id = r.supplier_id "
        "LEFT JOIN dyehouses d ON d.id = r.dyehouse_id "
        "LEFT JOIN warehouses w ON w.id = r.warehouse_id "
        "LEFT JOIN return_supplier_lines l ON l.doc_id = r.id "
        "WHERE r.kind = %s GROUP BY r.id, s.name, d.name, w.name "
        "ORDER BY r.sys_no DESC LIMIT %s", (kind, limit))


def supplier_lines(doc_id):
    return db.query(
        "SELECT l.lot_no, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, rl.kilos, rl.count_tops, "
        "rl.price, rl.total FROM return_supplier_lines rl "
        "JOIN lots l ON l.id = rl.lot_id JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id WHERE rl.doc_id = %s ORDER BY rl.id",
        (doc_id,))


def customer_docs(limit=200):
    return db.query(
        "SELECT r.id, r.sys_no, r.serial, r.doc_date, cu.name AS party, "
        "COALESCE(rp.name, '—') AS rep, COALESCE(w.name, '—') AS warehouse, "
        "r.status, COALESCE(SUM(l.kilos), 0) AS kilos, "
        "COALESCE(SUM(l.count_tops), 0) AS count_tops, r.total "
        "FROM returns_customer r JOIN customers cu ON cu.id = r.customer_id "
        "LEFT JOIN sales_reps rp ON rp.id = r.sales_rep_id "
        "LEFT JOIN warehouses w ON w.id = r.warehouse_id "
        "LEFT JOIN return_customer_lines l ON l.doc_id = r.id "
        "GROUP BY r.id, cu.name, rp.name, w.name "
        "ORDER BY r.sys_no DESC LIMIT %s", (limit,))


def customer_lines(doc_id):
    return db.query(
        "SELECT l.lot_no, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, rl.kilos, rl.count_tops, "
        "rl.price, rl.total FROM return_customer_lines rl "
        "JOIN lots l ON l.id = rl.lot_id JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id WHERE rl.doc_id = %s ORDER BY rl.id",
        (doc_id,))
