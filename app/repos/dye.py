"""استعلامات الاستلام من المصبغة."""

from app import db


def insert(cur, sys_no, serial, doc_date, dyehouse_id, warehouse_id, notes, priced=True):
    cur.execute(
        "INSERT INTO dye_receipts(sys_no, serial, doc_date, dyehouse_id, warehouse_id, "
        "notes, priced) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        (sys_no, serial or "", doc_date, dyehouse_id, warehouse_id, notes or "",
         bool(priced)))
    return cur.fetchone()["id"]


def get_doc(cur, doc_id):
    cur.execute("SELECT id, status, priced, sys_no, serial, warehouse_id, "
                "COALESCE(receipt_basis, 'ready') AS receipt_basis "
                "FROM dye_receipts WHERE id = %s FOR UPDATE", (doc_id,))
    return cur.fetchone()


def lines_with_ids(doc_id):
    return db.query(
        "SELECT l.id, l.lot_id, l.raw_kilos, l.finished_kilos, l.count_tops, "
        "l.dye_price, l.pack_price, l.total_cost, l.cost_per_kg, l.stock_posted, "
        "l.sent_kilos, l.sent_count, l.remainder_lot_id, lt.lot_no, "
        "COALESCE(l.color_id, lt.color_id) AS color_id, "
        "COALESCE(c.name, lc.name) AS color, "
        "COALESCE(l.raw_price, pl.price) AS raw_price "
        "FROM dye_receipt_lines l JOIN lots lt ON lt.id = l.lot_id "
        "JOIN products p ON p.id = lt.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "LEFT JOIN colors lc ON lc.id = lt.color_id "
        "LEFT JOIN purchase_lines pl ON pl.lot_id = l.lot_id "
        "WHERE l.doc_id = %s ORDER BY l.id", (doc_id,))


def set_line_prices(cur, line_id, dye_price, pack_price, total_cost, cost_per_kg,
                    raw_price=None):
    cur.execute(
        "UPDATE dye_receipt_lines SET dye_price = %s, pack_price = %s, "
        "total_cost = %s, cost_per_kg = %s, "
        "raw_price = COALESCE(%s, raw_price) WHERE id = %s",
        (dye_price, pack_price, total_cost, cost_per_kg, raw_price, line_id))


def mark_priced(cur, doc_id, user_id):
    cur.execute("UPDATE dye_receipts SET priced = TRUE, priced_at = now(), "
                "priced_by = %s WHERE id = %s", (user_id, doc_id))


def unpriced(limit=200):
    return db.query(
        "SELECT r.id, r.sys_no, r.serial, r.doc_date, d.name AS party, w.name AS dest, "
        "r.priced, SUM(l.raw_kilos) AS kilos, SUM(l.count_tops) AS count_tops, "
        "r.created_at "
        "FROM dye_receipts r JOIN dyehouses d ON d.id = r.dyehouse_id "
        "JOIN warehouses w ON w.id = r.warehouse_id "
        "LEFT JOIN dye_receipt_lines l ON l.doc_id = r.id "
        "WHERE r.priced = FALSE AND r.status = 'posted' "
        "GROUP BY r.id, d.name, w.name ORDER BY r.sys_no DESC LIMIT %s", (limit,))


def insert_line(cur, doc_id, lot_id, raw_kilos, finished_kilos, count_tops,
                dye_price, pack_price, total_cost, cost_per_kg, stock_posted=True,
                sent_kilos=None, sent_count=None, remainder_lot_id=None,
                color_id=None, raw_price=None):
    cur.execute(
        "INSERT INTO dye_receipt_lines(doc_id, lot_id, raw_kilos, finished_kilos, "
        "count_tops, dye_price, pack_price, total_cost, cost_per_kg, stock_posted, "
        "sent_kilos, sent_count, remainder_lot_id, color_id, raw_price) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (doc_id, lot_id, raw_kilos, finished_kilos, count_tops, dye_price, pack_price,
         total_cost, cost_per_kg, bool(stock_posted), sent_kilos, sent_count,
         remainder_lot_id, color_id, raw_price))


def next_sublot_no(cur, lot):
    """رقم اللوط الفرعي: الرقم الأساسي #n (زي لوطات التحويل)."""
    root_id = lot["parent_lot_id"] or lot["id"]
    root_no = str(lot["lot_no"]).split("#")[0]
    cur.execute("SELECT count(*) AS n FROM lots WHERE parent_lot_id = %s", (root_id,))
    n = int(cur.fetchone()["n"]) + 1
    return f"{root_no}#{n}", root_id


def mark_line_posted(cur, line_id):
    cur.execute("UPDATE dye_receipt_lines SET stock_posted = TRUE WHERE id = %s",
                (line_id,))


def unposted_lines(doc_id):
    return db.query("SELECT id, lot_id, finished_kilos, count_tops, raw_kilos "
                    "FROM dye_receipt_lines WHERE doc_id = %s AND stock_posted = FALSE "
                    "ORDER BY id", (doc_id,))


def raw_lots(dyehouse_id):
    return db.query(
        "SELECT l.id, l.lot_no, l.kilos, l.count_tops, l.cost_per_kg, "
        "p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color "
        "FROM lots l JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE l.stage = 'raw' AND l.received = FALSE AND l.dyehouse_id = %s "
        "ORDER BY l.id", (dyehouse_id,))


def docs(limit=200):
    return db.query(
        "SELECT r.id, r.sys_no, r.serial, r.doc_date, d.name AS party, w.name AS dest, "
        "r.status, COALESCE(SUM(l.raw_kilos), 0) AS raw_kilos, "
        "COALESCE(SUM(l.finished_kilos), 0) AS finished_kilos, "
        "COALESCE(SUM(l.count_tops), 0) AS count_tops, "
        "r.priced, CASE WHEN bool_and(l.cost_per_kg IS NOT NULL) "
        "     THEN SUM(l.total_cost) END AS total "
        "FROM dye_receipts r JOIN dyehouses d ON d.id = r.dyehouse_id "
        "JOIN warehouses w ON w.id = r.warehouse_id "
        "LEFT JOIN dye_receipt_lines l ON l.doc_id = r.id "
        "GROUP BY r.id, d.name, w.name ORDER BY r.sys_no DESC LIMIT %s", (limit,))


def lines(doc_id):
    return db.query(
        "SELECT l.raw_kilos, l.finished_kilos, l.count_tops, l.dye_price, l.pack_price, "
        "l.total_cost, l.cost_per_kg, lt.lot_no, p.name AS product, "
        "COALESCE(c.name, lc.name) AS color "
        "FROM dye_receipt_lines l JOIN lots lt ON lt.id = l.lot_id "
        "JOIN products p ON p.id = lt.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "LEFT JOIN colors lc ON lc.id = lt.color_id "
        "WHERE l.doc_id = %s ORDER BY l.id", (doc_id,))


def open_commitment(cur, lot_id, exclude_doc_id=None):
    """الكيلو والأتواب المحجوزة على أذون استلام سارية لسه ما اترحّلش للمخزن.

    إذن الاستلام غير المسعّر بيسيب اللوط خام عند المصبغة (stock_posted = FALSE)،
    والكيلو اللي عليه محسوب مستهلك. أي حركة تانية (مرتجع مورد، تحويل مصابغ،
    استلام تاني) لازم تشوفه مشغول وما تاخدش منه.
    """
    cur.execute(
        "SELECT COALESCE(SUM(l.raw_kilos), 0) AS k, "
        "       COALESCE(SUM(l.count_tops), 0) AS c, "
        "       MIN(r.sys_no) AS sys_no, MIN(r.serial) AS serial, COUNT(*) AS docs "
        "FROM dye_receipt_lines l JOIN dye_receipts r ON r.id = l.doc_id "
        "WHERE l.lot_id = %s AND r.status = 'posted' AND l.stock_posted = FALSE "
        "AND (%s IS NULL OR r.id <> %s)",
        (lot_id, exclude_doc_id, exclude_doc_id))
    return cur.fetchone()


def commitment_label(row):
    """وصف قصير للإذن اللي حاجز الكيلو: «1/D1»."""
    if not row or not row.get("docs"):
        return ""
    serial = row.get("serial") or ""
    return f"{row['sys_no']}/{serial}" if serial else str(row["sys_no"])


def returned_kilos(cur, lot_id):
    """اللي رجع للمورد من اللوط ده (خام) قبل الاستلام."""
    cur.execute(
        "SELECT COALESCE(SUM(l.kilos), 0) AS k, COALESCE(SUM(l.count_tops), 0) AS c "
        "FROM return_supplier_lines l JOIN returns_supplier r ON r.id = l.doc_id "
        "WHERE l.lot_id = %s AND r.status = 'posted'", (lot_id,))
    return cur.fetchone()
