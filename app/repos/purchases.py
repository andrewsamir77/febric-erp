"""استعلامات أوامر الشراء (جاهز وخام)."""

from app import db


def insert(cur, sys_no, serial, doc_date, kind, supplier_id, warehouse_id, dyehouse_id,
           notes, priced=True):
    cur.execute(
        "INSERT INTO purchases(sys_no, serial, doc_date, kind, supplier_id, "
        "warehouse_id, dyehouse_id, notes, priced) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        (sys_no, serial or "", doc_date, kind, supplier_id, warehouse_id, dyehouse_id,
         notes or "", bool(priced)))
    return cur.fetchone()["id"]


def get_doc(cur, doc_id):
    """أمر الشراء مقفول (FOR UPDATE) للتسعير."""
    cur.execute("SELECT id, kind, status, priced, sys_no, serial, warehouse_id "
                "FROM purchases WHERE id = %s FOR UPDATE", (doc_id,))
    return cur.fetchone()


def lines_with_ids(doc_id):
    return db.query(
        "SELECT pl.id, pl.lot_id, pl.kilos, pl.count_tops, pl.price, p.name AS product, "
        "CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, l.lot_no, "
        "l.sale_price FROM purchase_lines pl "
        "JOIN products p ON p.id = pl.product_id "
        "LEFT JOIN colors c ON c.id = pl.color_id "
        "LEFT JOIN lots l ON l.id = pl.lot_id "
        "WHERE pl.doc_id = %s ORDER BY pl.id", (doc_id,))


def set_line_price(cur, line_id, price):
    cur.execute("UPDATE purchase_lines SET price = %s WHERE id = %s", (price, line_id))


def set_lot_cost(cur, lot_id, price):
    """تكلفة اللوط — وكل اللوطات الفرعية اللي اتقسمت منه (تحويل أو باقي
    استلام) بتاخد نفس التكلفة، وإلا الجزء المتحوّل يفضل بلا تكلفة."""
    cur.execute(
        "WITH RECURSIVE tree(id) AS ("
        "  SELECT id FROM lots WHERE id = %s"
        "  UNION ALL"
        "  SELECT l.id FROM lots l JOIN tree t ON l.parent_lot_id = t.id"
        ") UPDATE lots SET cost_per_kg = %s WHERE id IN (SELECT id FROM tree)",
        (lot_id, price))


def set_lot_sale_price(cur, lot_id, price):
    """سعر البيع المنفصل عن التكلفة (بيتحدد في تسعير الجاهز)."""
    cur.execute("UPDATE lots SET sale_price = %s WHERE id = %s", (price, lot_id))


def mark_priced(cur, doc_id, user_id):
    cur.execute("UPDATE purchases SET priced = TRUE, priced_at = now(), priced_by = %s "
                "WHERE id = %s", (user_id, doc_id))


def insert_lot(cur, lot_no, product_id, color_id, stage, supplier_id, warehouse_id,
               dyehouse_id, kilos, count_tops, kilos_available, count_available, price,
               sale_price=None):
    cur.execute(
        "INSERT INTO lots(lot_no, product_id, color_id, stage, supplier_id, warehouse_id, "
        "dyehouse_id, kilos, count_tops, kilos_available, count_available, cost_per_kg, "
        "sale_price) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        (lot_no, product_id, color_id, stage, supplier_id, warehouse_id, dyehouse_id,
         kilos, count_tops, kilos_available, count_available, price, sale_price))
    return cur.fetchone()["id"]


def insert_line(cur, doc_id, product_id, color_id, kilos, count_tops, price, lot_id,
                stock_posted=True):
    cur.execute(
        "INSERT INTO purchase_lines(doc_id, product_id, color_id, kilos, count_tops, "
        "price, lot_id, stock_posted) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        (doc_id, product_id, color_id, kilos, count_tops, price, lot_id,
         bool(stock_posted)))


def mark_line_posted(cur, line_id):
    cur.execute("UPDATE purchase_lines SET stock_posted = TRUE WHERE id = %s", (line_id,))


def unposted_lines(doc_id):
    return db.query("SELECT id, lot_id, kilos, count_tops FROM purchase_lines "
                    "WHERE doc_id = %s AND stock_posted = FALSE ORDER BY id", (doc_id,))


def docs(kind, limit=200):
    return db.query(
        "SELECT p.id, p.sys_no, p.serial, p.doc_date, s.name AS party, "
        "COALESCE(w.name, d.name) AS dest, p.status, "
        "COALESCE(SUM(pl.kilos), 0) AS kilos, COALESCE(SUM(pl.count_tops), 0) AS count_tops, "
        "p.priced, "
        "CASE WHEN bool_and(pl.price IS NOT NULL) "
        "     THEN SUM(pl.kilos * pl.price) END AS total "
        "FROM purchases p JOIN suppliers s ON s.id = p.supplier_id "
        "LEFT JOIN warehouses w ON w.id = p.warehouse_id "
        "LEFT JOIN dyehouses d ON d.id = p.dyehouse_id "
        "LEFT JOIN purchase_lines pl ON pl.doc_id = p.id "
        "WHERE p.kind = %s GROUP BY p.id, s.name, w.name, d.name "
        "ORDER BY p.sys_no DESC LIMIT %s", (kind, limit))


def unpriced(kind, limit=200):
    """أوامر شراء لسه بدون سعر."""
    return db.query(
        "SELECT p.id, p.sys_no, p.serial, p.doc_date, s.name AS party, "
        "COALESCE(w.name, d.name) AS dest, p.priced, "
        "SUM(pl.kilos) AS kilos, SUM(pl.count_tops) AS count_tops "
        "FROM purchases p JOIN suppliers s ON s.id = p.supplier_id "
        "LEFT JOIN warehouses w ON w.id = p.warehouse_id "
        "LEFT JOIN dyehouses d ON d.id = p.dyehouse_id "
        "LEFT JOIN purchase_lines pl ON pl.doc_id = p.id "
        "WHERE p.kind = %s AND p.priced = FALSE AND p.status = 'posted' "
        "GROUP BY p.id, s.name, w.name, d.name ORDER BY p.sys_no DESC LIMIT %s",
        (kind, limit))


def lines(doc_id):
    return db.query(
        "SELECT pl.kilos, pl.count_tops, pl.price, pl.kilos * pl.price AS total, "
        "p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, l.lot_no "
        "FROM purchase_lines pl JOIN products p ON p.id = pl.product_id "
        "LEFT JOIN colors c ON c.id = pl.color_id "
        "LEFT JOIN lots l ON l.id = pl.lot_id "
        "WHERE pl.doc_id = %s ORDER BY pl.id", (doc_id,))


def lot(cur, lot_id):
    cur.execute("SELECT * FROM lots WHERE id = %s FOR UPDATE", (lot_id,))
    return cur.fetchone()
