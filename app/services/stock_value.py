"""قيمة المخزون: كل لوط بتكلفته، وحركة تكلفته (من فين جت الـ200 جنيه).

التكلفة مش بتظهر في شاشة البيع — بتظهر هنا بس. الضغط على لوط بيوريك من أين
جت تكلفته: الشراء، استلام المصبغة، أو إعادة التقييم.
"""

from decimal import Decimal

from app import db
from app.money import D, money
from app.services import perm


def lots_with_cost(warehouse_id=None, stage=None):
    """كل لوط ليه رصيد، بتكلفته وقيمته (كيلو × تكلفة الكيلو).

    stage: None = الكل، 'ready' = الجاهز والمصبوغ، 'raw' = الخام (في المخزن
    أو عند المصبغة).
    """
    if stage == "raw":
        return _raw_with_cost(warehouse_id)
    sql = (
        "SELECT l.id, l.lot_no, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, l.stage, "
        "w.name AS warehouse, b.kilos, b.count_tops, l.cost_per_kg, "
        "ROUND(b.kilos * COALESCE(l.cost_per_kg, 0), 2) AS value "
        "FROM stock_balances b JOIN lots l ON l.id = b.lot_id "
        "JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "LEFT JOIN warehouses w ON w.id = b.warehouse_id "
        "WHERE l.status = 'active' AND (b.kilos <> 0 OR b.count_tops <> 0) ")
    params = []
    if stage == "ready":
        sql += "AND l.stage IN ('ready', 'dyed') "
    if warehouse_id:
        sql += "AND b.warehouse_id = %s "
        params.append(warehouse_id)
    sql += "ORDER BY l.lot_no"
    return db.query(sql, tuple(params))


def _raw_with_cost(warehouse_id=None):
    """الخام: اللي في المخزن + اللي لسه عند المصبغة (بكيلوه عند المصبغة)."""
    sql = (
        "SELECT l.id, l.lot_no, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, l.stage, "
        "w.name AS warehouse, b.kilos, b.count_tops, l.cost_per_kg, "
        "ROUND(b.kilos * COALESCE(l.cost_per_kg, 0), 2) AS value "
        "FROM stock_balances b JOIN lots l ON l.id = b.lot_id "
        "JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "LEFT JOIN warehouses w ON w.id = b.warehouse_id "
        "WHERE l.status = 'active' AND l.stage = 'raw' "
        "AND (b.kilos <> 0 OR b.count_tops <> 0) ")
    params = []
    if warehouse_id:
        sql += "AND b.warehouse_id = %s "
        params.append(warehouse_id)
    rows = list(db.query(sql, tuple(params)))
    dyeh = db.query(
        "SELECT l.id, l.lot_no, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, l.stage, "
        "('مصبغة: ' || d.name) AS warehouse, l.kilos, l.count_tops, "
        "l.cost_per_kg, ROUND(l.kilos * COALESCE(l.cost_per_kg, 0), 2) AS value "
        "FROM lots l JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "JOIN dyehouses d ON d.id = l.dyehouse_id "
        "WHERE l.status = 'active' AND l.stage = 'raw' AND l.received = FALSE "
        "AND l.kilos > 0")
    rows += list(dyeh)
    rows.sort(key=lambda r: str(r["lot_no"]))
    return perm.hide_money(rows)


def movement_value(cur, doc_type, doc_id):
    """قيمة تغيّر المخزون الناتجة عن حركات مستند، لوط لوط.

    بتتحسب بنفس تقريب تقرير المخزون (ROUND لكل لوط)، مش تقريب واحد على
    مستوى المستند — علشان رصيد 1300 يفضل مساوي للتقرير بالقرش.
    """
    cur.execute(
        "SELECT lot_id, warehouse_id, min(id) AS first_id, sum(kilos) AS dk "
        "FROM stock_ledger WHERE doc_type = %s AND doc_id = %s "
        "GROUP BY lot_id, warehouse_id", (doc_type, doc_id))
    total = Decimal("0")
    for r in cur.fetchall():
        cur.execute(
            "SELECT COALESCE(sum(kilos), 0) AS k FROM stock_ledger "
            "WHERE lot_id = %s AND warehouse_id = %s AND id < %s",
            (r["lot_id"], r["warehouse_id"], r["first_id"]))
        before = D(cur.fetchone()["k"])
        after = before + D(r["dk"])
        cur.execute("SELECT cost_per_kg FROM lots WHERE id = %s", (r["lot_id"],))
        cost = D(cur.fetchone()["cost_per_kg"] or 0)
        total += money(after * cost) - money(before * cost)
    return total


def total_value(rows):
    return sum((D(r["value"] or 0) for r in rows), Decimal("0"))


def cost_movements(lot_id):
    """حركة تكلفة اللوط: كل حدث غيّر تكلفة الكيلو، بالترتيب الزمني."""
    rows = []

    # 1) الشراء: سعر الكيلو اللي اتحدد في التسعير
    for r in db.query(
            "SELECT p.doc_date, p.sys_no, p.serial, pl.price, pl.kilos "
            "FROM purchase_lines pl JOIN purchases p ON p.id = pl.doc_id "
            "WHERE pl.lot_id = %s AND pl.price IS NOT NULL", (lot_id,)):
        rows.append({
            "date": r["doc_date"], "source": "شراء",
            "doc": f"{r['sys_no']} / {r['serial']}" if r["serial"] else str(r["sys_no"]),
            "kilos": r["kilos"], "cost": r["price"],
            "note": "سعر كيلو الخام من أمر الشراء"})

    # 2) استلام المصبغة: التكلفة بعد الصباغة والهدر
    for r in db.query(
            "SELECT d.doc_date, d.sys_no, d.serial, l.raw_kilos, l.finished_kilos, "
            "l.dye_price, l.pack_price, l.total_cost, l.cost_per_kg "
            "FROM dye_receipt_lines l JOIN dye_receipts d ON d.id = l.doc_id "
            "WHERE l.lot_id = %s AND l.cost_per_kg IS NOT NULL "
            "AND d.status <> 'cancelled'", (lot_id,)):
        rows.append({
            "date": r["doc_date"], "source": "استلام مصبغة",
            "doc": f"{r['sys_no']} / {r['serial']}" if r["serial"] else str(r["sys_no"]),
            "kilos": r["finished_kilos"], "cost": r["cost_per_kg"],
            "note": (f"خام {r['raw_kilos']} كيلو، صباغة {r['dye_price'] or 0}/كيلو، "
                     f"تعبئة {r['pack_price'] or 0}/توب، الإجمالي {r['total_cost']}")})

    # 3) إعادة التقييم
    for r in db.query(
            "SELECT d.doc_date, d.sys_no, l.kilos, l.old_cost, l.new_cost, "
            "l.diff_value "
            "FROM revaluation_lines l JOIN revaluations d ON d.id = l.doc_id "
            "WHERE l.lot_id = %s", (lot_id,)):
        rows.append({
            "date": r["doc_date"], "source": "إعادة تقييم", "doc": str(r["sys_no"]),
            "kilos": r["kilos"], "cost": r["new_cost"],
            "note": f"من {r['old_cost']} إلى {r['new_cost']} — الفرق {r['diff_value']}"})

    rows.sort(key=lambda x: (str(x["date"]), str(x["source"])))
    return perm.hide_money(rows)


def warehouses():
    return db.query("SELECT id, name FROM warehouses ORDER BY id")
