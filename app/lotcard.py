"""كارت اللوط: تاريخ اللوط كامل بالترتيب من الشراء لآخر حركة.

كل حركة على اللوط بتظهر في سطر: الشراء (جاهز أو خام)، الاستلام من المصبغة،
التحويل بين المصابغ، البيع، مرتجع العميل، مرتجع المورد (جاهز أو خام)، والتحويل
بين المخازن (خارج أو داخل). الرصيد بيتحسب بالترتيب، والرصيد الحالي لكل مخزن
بيظهر في جدول لوحده، لأن اللوط ممكن يكون رصيده متوزع على أكتر من مخزن.
"""

from decimal import Decimal

from app import db
from app.erp import D


def lots_list():
    return db.query(
        "SELECT l.id, l.lot_no, p.name AS product, c.name AS color, l.stage, "
        "l.kilos_available, l.count_available "
        "FROM lots l JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id ORDER BY l.lot_no")


def lot_facts(lot_id):
    rows = db.query(
        "SELECT l.id, l.lot_no, l.stage, l.kilos, l.count_tops, l.kilos_available, "
        "l.count_available, l.cost_per_kg, l.received, l.created_at, "
        "p.name AS product, c.name AS color, s.name AS supplier, "
        "d.name AS dyehouse, w.name AS warehouse, "
        "pl.lot_no AS parent_lot "
        "FROM lots l JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "LEFT JOIN suppliers s ON s.id = l.supplier_id "
        "LEFT JOIN dyehouses d ON d.id = l.dyehouse_id "
        "LEFT JOIN warehouses w ON w.id = l.warehouse_id "
        "LEFT JOIN lots pl ON pl.id = l.parent_lot_id "
        "WHERE l.id = %s", (lot_id,))
    return rows[0] if rows else None


def lot_balances(lot_id):
    """رصيد اللوط في كل مخزن على حدة."""
    return db.query(
        "SELECT w.name AS warehouse, s.kilos, s.count_tops, "
        "s.kilos * l.cost_per_kg AS value "
        "FROM lot_stock s JOIN warehouses w ON w.id = s.warehouse_id "
        "JOIN lots l ON l.id = s.lot_id "
        "WHERE s.lot_id = %s AND (s.kilos <> 0 OR s.count_tops <> 0) "
        "ORDER BY w.name", (lot_id,))


_MOVES = """
SELECT p.doc_date, 1 AS ord, p.sys_no, p.serial, 'شراء جاهز' AS kind,
       s.name AS party, COALESCE(w.name, '—') AS place,
       pl.kilos AS kilos, pl.count_tops AS tops,
       pl.kilos AS k_in, 0::numeric AS k_out,
       pl.count_tops AS t_in, 0 AS t_out,
       COALESCE(p.notes, '') AS note
FROM purchase_lines pl
JOIN purchases p ON p.id = pl.doc_id
JOIN suppliers s ON s.id = p.supplier_id
LEFT JOIN warehouses w ON w.id = p.warehouse_id
WHERE pl.lot_id = %s AND p.kind = 'ready'

UNION ALL
SELECT p.doc_date, 2, p.sys_no, p.serial, 'شراء خام',
       s.name, COALESCE(d.name, '—'), pl.kilos, pl.count_tops,
       0::numeric, 0::numeric, 0, 0,
       'اتبعت للمصبغة ' || COALESCE(d.name, '') || ' — ' || pl.kilos || ' كيلو'
FROM purchase_lines pl
JOIN purchases p ON p.id = pl.doc_id
JOIN suppliers s ON s.id = p.supplier_id
LEFT JOIN dyehouses d ON d.id = p.dyehouse_id
WHERE pl.lot_id = %s AND p.kind = 'raw'

UNION ALL
SELECT r.doc_date, 3, r.sys_no, r.serial, 'استلام من المصبغة',
       d.name, w.name, rl.finished_kilos, rl.count_tops,
       rl.finished_kilos, 0::numeric, rl.count_tops, 0,
       'خام مستلم ' || rl.raw_kilos || ' كيلو — صباغة ' || rl.dye_price ||
       '/كيلو — تعبئة ' || rl.pack_price || '/توب — تكلفة الكيلو بعد الهدر ' ||
       round(rl.cost_per_kg, 2)
FROM dye_receipt_lines rl
JOIN dye_receipts r ON r.id = rl.doc_id
JOIN dyehouses d ON d.id = r.dyehouse_id
JOIN warehouses w ON w.id = r.warehouse_id
WHERE rl.lot_id = %s

UNION ALL
SELECT t.doc_date, 4, t.sys_no, t.serial, 'تحويل بين المصابغ',
       df.name, dt.name, tl.kilos, tl.count_tops,
       0::numeric, 0::numeric, 0, 0,
       'قبل الاستلام — ' || tl.kilos || ' كيلو بنفس التكلفة'
FROM dye_transfer_lines tl
JOIN dye_transfers t ON t.id = tl.doc_id
JOIN dyehouses df ON df.id = t.from_dyehouse_id
JOIN dyehouses dt ON dt.id = t.to_dyehouse_id
WHERE tl.lot_id = %s

UNION ALL
SELECT i.doc_date, 5, i.sys_no, i.serial, 'بيع',
       c.name, COALESCE(w.name, '—'), sl.kilos, sl.count_tops,
       0::numeric, sl.kilos, 0, sl.count_tops,
       'سعر ' || round(sl.price, 2) || ' — ' || COALESCE(rp.name, 'من غير مندوب') ||
       CASE i.payment WHEN 'cash' THEN ' — نقدي' ELSE ' — آجل' END
FROM sales_invoice_lines sl
JOIN sales_invoices i ON i.id = sl.doc_id
JOIN customers c ON c.id = i.customer_id
LEFT JOIN warehouses w ON w.id = sl.warehouse_id
LEFT JOIN sales_reps rp ON rp.id = i.sales_rep_id
WHERE sl.lot_id = %s

UNION ALL
SELECT rc.doc_date, 6, rc.sys_no, rc.serial, 'مرتجع من عميل',
       c.name, COALESCE(w.name, '—'), rl.kilos, rl.count_tops,
       rl.kilos, 0::numeric, rl.count_tops, 0,
       'سعر المرتجع ' || round(rl.price, 2)
FROM return_customer_lines rl
JOIN returns_customer rc ON rc.id = rl.doc_id
JOIN customers c ON c.id = rc.customer_id
LEFT JOIN warehouses w ON w.id = rl.warehouse_id
WHERE rl.lot_id = %s

UNION ALL
SELECT rs.doc_date, 7, rs.sys_no, rs.serial, 'مرتجع للمورد — جاهز',
       s.name, COALESCE(w.name, '—'), rl.kilos, rl.count_tops,
       0::numeric, rl.kilos, 0, rl.count_tops,
       'بتكلفة اللوط ' || round(rl.price, 2)
FROM return_supplier_lines rl
JOIN returns_supplier rs ON rs.id = rl.doc_id
JOIN suppliers s ON s.id = rs.supplier_id
LEFT JOIN warehouses w ON w.id = rl.warehouse_id
WHERE rl.lot_id = %s AND rs.kind = 'ready'

UNION ALL
SELECT rs.doc_date, 8, rs.sys_no, rs.serial, 'مرتجع للمورد — خام',
       s.name, COALESCE(d.name, '—'), rl.kilos, rl.count_tops,
       0::numeric, 0::numeric, 0, 0,
       'من الخام اللي عند المصبغة — ' || rl.kilos || ' كيلو'
FROM return_supplier_lines rl
JOIN returns_supplier rs ON rs.id = rl.doc_id
JOIN suppliers s ON s.id = rs.supplier_id
LEFT JOIN dyehouses d ON d.id = rs.dyehouse_id
WHERE rl.lot_id = %s AND rs.kind = 'raw'

UNION ALL
SELECT t.doc_date, 9, t.sys_no, t.serial, 'تحويل خارج',
       '—', wf.name, tl.kilos, tl.count_tops,
       0::numeric, tl.kilos, 0, tl.count_tops,
       'إلى ' || wt.name || ' — لوط ' || nl.lot_no
FROM transfer_lines tl
JOIN transfers t ON t.id = tl.doc_id
JOIN warehouses wf ON wf.id = t.from_warehouse_id
JOIN warehouses wt ON wt.id = t.to_warehouse_id
JOIN lots nl ON nl.id = tl.new_lot_id
WHERE tl.lot_id = %s AND tl.lot_id <> tl.new_lot_id

UNION ALL
SELECT t.doc_date, 10, t.sys_no, t.serial, 'تحويل داخل',
       '—', wt.name, tl.kilos, tl.count_tops,
       tl.kilos, 0::numeric, tl.count_tops, 0,
       'من ' || wf.name || ' — من لوط ' || sl.lot_no
FROM transfer_lines tl
JOIN transfers t ON t.id = tl.doc_id
JOIN warehouses wf ON wf.id = t.from_warehouse_id
JOIN warehouses wt ON wt.id = t.to_warehouse_id
JOIN lots sl ON sl.id = tl.lot_id
WHERE tl.new_lot_id = %s AND tl.lot_id <> tl.new_lot_id

UNION ALL
SELECT t.doc_date, 11, t.sys_no, t.serial, 'تحويل بين المخازن',
       '—', 'من ' || wf.name || ' إلى ' || wt.name, tl.kilos, tl.count_tops,
       0::numeric, 0::numeric, 0, 0,
       'اللوط كله اتنقل بنفس رقمه — ' || tl.kilos || ' كيلو'
FROM transfer_lines tl
JOIN transfers t ON t.id = tl.doc_id
JOIN warehouses wf ON wf.id = t.from_warehouse_id
JOIN warehouses wt ON wt.id = t.to_warehouse_id
WHERE tl.lot_id = %s AND tl.lot_id = tl.new_lot_id
"""


def lot_timeline(lot_id):
    """حركات اللوط بالترتيب مع رصيد جاري."""
    rows = db.query("SELECT * FROM (" + _MOVES + ") m "
                    "ORDER BY doc_date, ord, sys_no", (lot_id,) * 11)
    out, bk, bt = [], Decimal("0"), 0
    for r in rows:
        bk += D(r["k_in"]) - D(r["k_out"])
        bt += int(r["t_in"] or 0) - int(r["t_out"] or 0)
        r = dict(r)
        r["bal_k"] = bk
        r["bal_t"] = bt
        r["doc"] = (f"{r['sys_no']} / {r['serial']}" if r["serial"] else str(r["sys_no"]))
        out.append(r)
    return out
