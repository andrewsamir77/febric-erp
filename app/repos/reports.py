"""استعلامات الكشوف (موردين، مصابغ، عملاء، مناديب، مخازن)."""

from app import db


def supplier_statement(supplier_id):
    return db.query(
        "SELECT * FROM ("
        "  SELECT p.doc_date, p.sys_no, p.serial, "
        "         CASE p.kind WHEN 'ready' THEN 'شراء جاهز' ELSE 'شراء خام' END AS kind, "
        "         COALESCE(w.name, d.name) AS dest, p.status, "
        "         SUM(pl.kilos) AS kilos, SUM(pl.count_tops) AS count_tops, "
        "         SUM(pl.kilos * pl.price) AS amount, 1 AS ord "
        "  FROM purchases p LEFT JOIN purchase_lines pl ON pl.doc_id = p.id "
        "  LEFT JOIN warehouses w ON w.id = p.warehouse_id "
        "  LEFT JOIN dyehouses d ON d.id = p.dyehouse_id "
        "  WHERE p.supplier_id = %s AND p.priced = TRUE "
        "  GROUP BY p.id, w.name, d.name "
        "  UNION ALL "
        "  SELECT r.doc_date, r.sys_no, r.serial, "
        "         CASE r.kind WHEN 'ready' THEN 'مرتجع جاهز' ELSE 'مرتجع خام' END, "
        "         COALESCE(w.name, d.name, '—'), r.status, "
        "         -SUM(rl.kilos), -SUM(rl.count_tops), -SUM(rl.kilos * rl.price), 2 "
        "  FROM returns_supplier r JOIN return_supplier_lines rl ON rl.doc_id = r.id "
        "  LEFT JOIN warehouses w ON w.id = rl.warehouse_id "
        "  LEFT JOIN dyehouses d ON d.id = r.dyehouse_id "
        "  WHERE r.supplier_id = %s GROUP BY r.id, w.name, d.name "
        ") t ORDER BY doc_date, ord, sys_no", (supplier_id, supplier_id))


def dyehouse_statement(dyehouse_id):
    sent = db.query(
        "SELECT * FROM ("
        "  SELECT p.doc_date, p.sys_no, p.serial, l.lot_no, pr.name AS product, "
        "         CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, l.kilos, l.count_tops, l.stage, l.received, "
        "         l.dyehouse_id AS cur_dh, p.status, 1 AS ord "
        "  FROM purchases p JOIN purchase_lines pl ON pl.doc_id = p.id "
        "  JOIN lots l ON l.id = pl.lot_id JOIN products pr ON pr.id = l.product_id "
        "  LEFT JOIN colors c ON c.id = l.color_id "
        "  WHERE p.kind = 'raw' AND p.dyehouse_id = %s "
        "  UNION ALL "
        "  SELECT t.doc_date, t.sys_no, t.serial, l.lot_no, pr.name, c.name, "
        "         l.kilos, l.count_tops, l.stage, l.received, l.dyehouse_id, t.status, 2 "
        "  FROM dye_transfers t JOIN dye_transfer_lines tl ON tl.doc_id = t.id "
        "  JOIN lots l ON l.id = tl.lot_id JOIN products pr ON pr.id = l.product_id "
        "  LEFT JOIN colors c ON c.id = l.color_id "
        "  WHERE t.to_dyehouse_id = %s"
        ") t ORDER BY doc_date, ord, sys_no, lot_no", (dyehouse_id, dyehouse_id))
    received = db.query(
        "SELECT r.doc_date, r.sys_no, r.serial, l.lot_no, pr.name AS product, "
        "CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, rl.raw_kilos, rl.finished_kilos, rl.count_tops, "
        "rl.dye_price, rl.pack_price, rl.total_cost, rl.cost_per_kg, w.name AS warehouse, "
        "r.status "
        "FROM dye_receipts r JOIN dye_receipt_lines rl ON rl.doc_id = r.id "
        "JOIN lots l ON l.id = rl.lot_id JOIN products pr ON pr.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id JOIN warehouses w ON w.id = r.warehouse_id "
        "WHERE r.dyehouse_id = %s AND r.priced = TRUE AND r.status = 'posted' "
        "ORDER BY r.doc_date, r.sys_no, rl.id", (dyehouse_id,))
    pending = db.query(
        "SELECT l.lot_no, pr.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, l.kilos, l.count_tops "
        "FROM lots l JOIN products pr ON pr.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE l.dyehouse_id = %s AND l.stage = 'raw' AND l.status = 'active' "
        "AND l.kilos > 0 ORDER BY l.lot_no", (dyehouse_id,))
    return sent, received, pending


def customer_statement(customer_id):
    return db.query(
        "SELECT * FROM ("
        "  SELECT i.doc_date, i.sys_no, i.serial, i.payment, "
        "         COALESCE(r.name, '—') AS rep, i.status, "
        "         SUM(l.kilos) AS kilos, SUM(l.count_tops) AS count_tops, "
        "         i.total AS total, 1 AS ord "
        "  FROM sales_invoices i LEFT JOIN sales_invoice_lines l ON l.doc_id = i.id "
        "  LEFT JOIN sales_reps r ON r.id = i.sales_rep_id "
        "  WHERE i.customer_id = %s GROUP BY i.id, r.name "
        "  UNION ALL "
        "  SELECT rc.doc_date, rc.sys_no, rc.serial, 'return', "
        "         COALESCE(r2.name, '—'), rc.status, -SUM(rl.kilos), -SUM(rl.count_tops), "
        "         -rc.total, 2 "
        "  FROM returns_customer rc JOIN return_customer_lines rl ON rl.doc_id = rc.id "
        "  LEFT JOIN sales_reps r2 ON r2.id = rc.sales_rep_id "
        "  WHERE rc.customer_id = %s GROUP BY rc.id, r2.name "
        ") t ORDER BY doc_date, ord, sys_no", (customer_id, customer_id))


def rep_statement(rep_id):
    return db.query(
        "SELECT * FROM ("
        "  SELECT i.doc_date, i.sys_no, c.name AS customer, i.payment, i.status, "
        "         SUM(l.kilos) AS kilos, SUM(l.count_tops) AS count_tops, "
        "         i.total AS total, 1 AS ord "
        "  FROM sales_invoices i JOIN customers c ON c.id = i.customer_id "
        "  LEFT JOIN sales_invoice_lines l ON l.doc_id = i.id "
        "  WHERE i.sales_rep_id = %s GROUP BY i.id, c.name "
        "  UNION ALL "
        "  SELECT rc.doc_date, rc.sys_no, c2.name, 'return', rc.status, "
        "         -SUM(rl.kilos), -SUM(rl.count_tops), -rc.total, 2 "
        "  FROM returns_customer rc JOIN customers c2 ON c2.id = rc.customer_id "
        "  JOIN return_customer_lines rl ON rl.doc_id = rc.id "
        "  WHERE rc.sales_rep_id = %s GROUP BY rc.id, c2.name "
        ") t ORDER BY doc_date, ord, sys_no", (rep_id, rep_id))


def warehouse_movements(warehouse_id):
    return db.query(
        "SELECT * FROM ("
        "  SELECT p.doc_date AS doc_date, 'شراء جاهز' AS kind, p.sys_no AS sys_no, "
        "         l.lot_no, pr.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, p.status, "
        "         pl.kilos AS k_in, 0::numeric AS k_out, pl.count_tops AS t_in, "
        "         0 AS t_out, 1 AS ord "
        "  FROM purchases p JOIN purchase_lines pl ON pl.doc_id = p.id "
        "  JOIN lots l ON l.id = pl.lot_id JOIN products pr ON pr.id = pl.product_id "
        "  LEFT JOIN colors c ON c.id = pl.color_id "
        "  WHERE p.kind = 'ready' AND p.warehouse_id = %s "
        "  UNION ALL "
        "  SELECT r.doc_date, 'استلام مصبغة', r.sys_no, l.lot_no, pr.name, c.name, r.status, "
        "         rl.finished_kilos, 0::numeric, rl.count_tops, 0, 2 "
        "  FROM dye_receipts r JOIN dye_receipt_lines rl ON rl.doc_id = r.id "
        "  JOIN lots l ON l.id = rl.lot_id JOIN products pr ON pr.id = l.product_id "
        "  LEFT JOIN colors c ON c.id = l.color_id "
        "  WHERE r.warehouse_id = %s AND r.status = 'posted' "
        "  UNION ALL "
        "  SELECT i.doc_date, 'بيع', i.sys_no, l.lot_no, pr.name, c.name, i.status, "
        "         0::numeric, sl.kilos, 0, sl.count_tops, 3 "
        "  FROM sales_invoices i JOIN sales_invoice_lines sl ON sl.doc_id = i.id "
        "  JOIN lots l ON l.id = sl.lot_id JOIN products pr ON pr.id = l.product_id "
        "  LEFT JOIN colors c ON c.id = l.color_id "
        "  WHERE sl.warehouse_id = %s "
        "  UNION ALL "
        "  SELECT rs.doc_date, 'مرتجع مورد', rs.sys_no, l.lot_no, pr.name, c.name, rs.status, "
        "         0::numeric, rl.kilos, 0, rl.count_tops, 4 "
        "  FROM returns_supplier rs JOIN return_supplier_lines rl ON rl.doc_id = rs.id "
        "  JOIN lots l ON l.id = rl.lot_id JOIN products pr ON pr.id = l.product_id "
        "  LEFT JOIN colors c ON c.id = l.color_id "
        "  WHERE rs.kind = 'ready' AND rl.warehouse_id = %s "
        "  UNION ALL "
        "  SELECT rc.doc_date, 'مرتجع عميل', rc.sys_no, l.lot_no, pr.name, c.name, rc.status, "
        "         rl.kilos, 0::numeric, rl.count_tops, 0, 5 "
        "  FROM returns_customer rc JOIN return_customer_lines rl ON rl.doc_id = rc.id "
        "  JOIN lots l ON l.id = rl.lot_id JOIN products pr ON pr.id = l.product_id "
        "  LEFT JOIN colors c ON c.id = l.color_id "
        "  WHERE rl.warehouse_id = %s "
        "  UNION ALL "
        "  SELECT t.doc_date, 'تحويل خارج', t.sys_no, l.lot_no, pr.name, c.name, t.status, "
        "         0::numeric, tl.kilos, 0, tl.count_tops, 6 "
        "  FROM transfers t JOIN transfer_lines tl ON tl.doc_id = t.id "
        "  JOIN lots l ON l.id = tl.lot_id JOIN products pr ON pr.id = l.product_id "
        "  LEFT JOIN colors c ON c.id = l.color_id "
        "  WHERE t.from_warehouse_id = %s "
        "  UNION ALL "
        "  SELECT t.doc_date, 'تحويل داخل', t.sys_no, nl.lot_no, pr.name, c.name, t.status, "
        "         tl.kilos, 0::numeric, tl.count_tops, 0, 7 "
        "  FROM transfers t JOIN transfer_lines tl ON tl.doc_id = t.id "
        "  JOIN lots nl ON nl.id = tl.new_lot_id JOIN products pr ON pr.id = nl.product_id "
        "  LEFT JOIN colors c ON c.id = nl.color_id "
        "  WHERE t.to_warehouse_id = %s "
        ") m ORDER BY doc_date, ord, sys_no",
        (warehouse_id, warehouse_id, warehouse_id, warehouse_id, warehouse_id,
         warehouse_id, warehouse_id))


# ================= كشف الحساب من القيود =================
# الكشف القديم كان بيجمع المستندات (فواتير ومرتجعات) بس، فسندات التحصيل
# والسداد والأرصدة الافتتاحية ما كانتش بتبان، وعميل سدد بالكامل كان يظهر مدينًا.
# الكشف دلوقتي بيتقرا من قيود حساب الطرف نفسه — نفس مصدر دليل الحسابات.

PARTY_PARENT = {"customer": "1200", "supplier": "2100", "dyehouse": "2200",
                "partner": "3300"}


def party_account_code(party_type, party_id):
    return f"{PARTY_PARENT[party_type]}-{party_id}"


def party_ledger(party_type, party_id):
    """حركة حساب الطرف: كل سطر قيد لمس الحساب، بالمدين والدائن."""
    return db.query(
        "SELECT e.id AS entry_id, e.entry_date, e.description, e.source_type, "
        "       e.source_id, e.reverses_id, l.debit, l.credit "
        "FROM journal_lines l JOIN journal_entries e ON e.id = l.entry_id "
        "JOIN accounts a ON a.id = l.account_id "
        "WHERE a.code = %s AND e.status = 'posted' "
        "ORDER BY e.entry_date, e.id, l.id", (party_account_code(party_type, party_id),))
