"""استعلامات التحويل بين المخازن والتحويل بين المصابغ."""

from app import db


def insert(cur, sys_no, serial, doc_date, from_wh, to_wh, notes):
    cur.execute(
        "INSERT INTO transfers(sys_no, serial, doc_date, from_warehouse_id, "
        "to_warehouse_id, notes) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
        (sys_no, serial or "", doc_date, from_wh, to_wh, notes or ""))
    return cur.fetchone()["id"]


def insert_line(cur, doc_id, lot_id, new_lot_id, kilos, count_tops):
    cur.execute(
        "INSERT INTO transfer_lines(doc_id, lot_id, new_lot_id, kilos, count_tops) "
        "VALUES (%s,%s,%s,%s,%s)", (doc_id, lot_id, new_lot_id, kilos, count_tops))


def insert_sublot(cur, lot_no, product_id, color_id, stage, supplier_id, dyehouse_id,
                  warehouse_id, kilos, count_tops, cost_per_kg, received, parent_lot_id,
                  sale_price=None):
    """لوط فرعي: بياخد سعر البيع بتاع اللوط الأصلي — من غيره الجزء المتحوّل
    ما ينفعش يتباع."""
    cur.execute(
        "INSERT INTO lots(lot_no, product_id, color_id, stage, supplier_id, dyehouse_id, "
        "warehouse_id, kilos, count_tops, kilos_available, count_available, cost_per_kg, "
        "received, parent_lot_id, sale_price) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
        "RETURNING id",
        (lot_no, product_id, color_id, stage, supplier_id, dyehouse_id, warehouse_id,
         kilos, count_tops, kilos, count_tops, cost_per_kg, received, parent_lot_id,
         sale_price))
    return cur.fetchone()["id"]


def sublot_count(cur, lot_id):
    cur.execute("SELECT count(*) AS n FROM lots WHERE parent_lot_id = %s", (lot_id,))
    return cur.fetchone()["n"]


def lots_in_warehouse(warehouse_id):
    if not warehouse_id:
        return []
    return db.query(
        "SELECT l.id, l.lot_no, l.stage, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, "
        "b.kilos AS kilos_available, b.count_tops AS count_available, l.cost_per_kg "
        "FROM stock_balances b JOIN lots l ON l.id = b.lot_id "
        "JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE b.warehouse_id = %s AND l.stage IN ('ready', 'dyed') "
        "AND l.status = 'active' AND (b.kilos > 0 OR b.count_tops > 0) "
        "ORDER BY l.id",
        (warehouse_id,))


def set_lot_warehouse(cur, lot_id, warehouse_id):
    cur.execute("UPDATE lots SET warehouse_id = %s WHERE id = %s", (warehouse_id, lot_id))


def move_balance_warehouse(cur, lot_id, from_wh, to_wh):
    """نقل صف الرصيد كله لمخزن تاني (اللوط كله بيتحول)."""
    cur.execute("UPDATE stock_balances SET warehouse_id = %s "
                "WHERE lot_id = %s AND warehouse_id = %s", (to_wh, lot_id, from_wh))


def docs(limit=200):
    return db.query(
        "SELECT t.id, t.sys_no, t.serial, t.doc_date, wf.name AS party, wt.name AS dest, "
        "t.status, COALESCE(SUM(l.kilos), 0) AS kilos, "
        "COALESCE(SUM(l.count_tops), 0) AS count_tops "
        "FROM transfers t JOIN warehouses wf ON wf.id = t.from_warehouse_id "
        "JOIN warehouses wt ON wt.id = t.to_warehouse_id "
        "LEFT JOIN transfer_lines l ON l.doc_id = t.id "
        "GROUP BY t.id, wf.name, wt.name ORDER BY t.sys_no DESC LIMIT %s", (limit,))


def lines(doc_id):
    return db.query(
        "SELECT sl.lot_no AS lot_from, nl.lot_no AS lot_to, p.name AS product, "
        "CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, tl.kilos, tl.count_tops, nl.cost_per_kg "
        "FROM transfer_lines tl JOIN lots sl ON sl.id = tl.lot_id "
        "JOIN lots nl ON nl.id = tl.new_lot_id JOIN products p ON p.id = sl.product_id "
        "LEFT JOIN colors c ON c.id = sl.color_id WHERE tl.doc_id = %s ORDER BY tl.id",
        (doc_id,))


def insert_dye_transfer(cur, sys_no, serial, doc_date, from_dh, to_dh, notes):
    cur.execute(
        "INSERT INTO dye_transfers(sys_no, serial, doc_date, from_dyehouse_id, "
        "to_dyehouse_id, notes) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
        (sys_no, serial or "", doc_date, from_dh, to_dh, notes or ""))
    return cur.fetchone()["id"]


def insert_dye_transfer_line(cur, doc_id, lot_id, kilos, count_tops,
                             parent_lot_id=None):
    cur.execute(
        "INSERT INTO dye_transfer_lines(doc_id, lot_id, kilos, count_tops, "
        "parent_lot_id) VALUES (%s,%s,%s,%s,%s)",
        (doc_id, lot_id, kilos, count_tops, parent_lot_id))


def set_lot_dyehouse(cur, lot_id, dyehouse_id):
    cur.execute("UPDATE lots SET dyehouse_id = %s WHERE id = %s", (dyehouse_id, lot_id))


def raw_lots_at_dyehouse(dyehouse_id):
    if not dyehouse_id:
        return []
    return db.query(
        "SELECT l.id, l.lot_no, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, "
        "l.kilos, l.count_tops, l.cost_per_kg "
        "FROM lots l JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        # تحويل الخام بين المصابغ مسموح قبل التسعير: الحركة نفسها مش بتغيّر قيمة،
        # ومن غير كده الغلط في المصبغة ما يتصلحش.
        "WHERE l.stage = 'raw' AND l.received = FALSE AND l.status = 'active' "
        "AND l.dyehouse_id = %s ORDER BY l.id", (dyehouse_id,))


def dye_docs(limit=200):
    return db.query(
        "SELECT t.id, t.sys_no, t.serial, t.doc_date, df.name AS party, dt.name AS dest, "
        "t.status, COALESCE(SUM(l.kilos), 0) AS kilos, "
        "COALESCE(SUM(l.count_tops), 0) AS count_tops "
        "FROM dye_transfers t JOIN dyehouses df ON df.id = t.from_dyehouse_id "
        "JOIN dyehouses dt ON dt.id = t.to_dyehouse_id "
        "LEFT JOIN dye_transfer_lines l ON l.doc_id = t.id "
        "GROUP BY t.id, df.name, dt.name ORDER BY t.sys_no DESC LIMIT %s", (limit,))


def dye_lines(doc_id):
    return db.query(
        "SELECT l.lot_no, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, tl.kilos, tl.count_tops "
        "FROM dye_transfer_lines tl JOIN lots l ON l.id = tl.lot_id "
        "JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id WHERE tl.doc_id = %s ORDER BY tl.id",
        (doc_id,))


def dye_transfers_for(dyehouse_id):
    return db.query(
        "SELECT t.doc_date, t.sys_no, t.serial, df.name AS from_dh, dt.name AS to_dh, "
        "l.lot_no, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, tl.kilos, tl.count_tops "
        "FROM dye_transfers t JOIN dye_transfer_lines tl ON tl.doc_id = t.id "
        "JOIN dyehouses df ON df.id = t.from_dyehouse_id "
        "JOIN dyehouses dt ON dt.id = t.to_dyehouse_id "
        "JOIN lots l ON l.id = tl.lot_id JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE t.from_dyehouse_id = %s OR t.to_dyehouse_id = %s "
        "ORDER BY t.doc_date, t.sys_no", (dyehouse_id, dyehouse_id))
