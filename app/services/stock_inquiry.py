"""استعلام المخزون (بدل الجرد): فلتر بالصنف/اللون/المخزن، كيلو وعدد وقيمة.

القيمة بتظهر للي معاه صلاحية الأسعار بس، والبضاعة غير المسعّرة مش موجودة هنا
أصلاً لأنها مش داخلة المخزن.
"""

from decimal import Decimal

from app import db
from app.money import D
from app.services import perm

BASE_SQL = (
    "SELECT p.name AS product, COALESCE(c.name, '—') AS color, l.lot_no, "
    "w.name AS warehouse, b.kilos, b.count_tops, l.cost_per_kg, "
    "b.kilos * l.cost_per_kg AS value "
    "FROM stock_balances b JOIN lots l ON l.id = b.lot_id "
    "JOIN products p ON p.id = l.product_id "
    "LEFT JOIN colors c ON c.id = l.color_id "
    "JOIN warehouses w ON w.id = b.warehouse_id "
    "WHERE l.status = 'active' AND (b.kilos <> 0 OR b.count_tops <> 0)"
)


def inquiry(product_id=None, color_id=None, warehouse_id=None):
    """بيرجع (السطور, الإجماليات). الإجمالي: كيلو، عدد، وقيمة (أو None لو مخفية)."""
    sql = BASE_SQL
    params = []
    if product_id:
        sql += " AND p.id = %s"
        params.append(product_id)
    if color_id:
        sql += " AND c.id = %s"
        params.append(color_id)
    if warehouse_id:
        sql += " AND b.warehouse_id = %s"
        params.append(warehouse_id)
    sql += " ORDER BY p.name, c.name, l.lot_no, w.name"
    rows = perm.hide_money(db.query(sql, tuple(params)))
    kilos = sum((D(r["kilos"]) for r in rows), Decimal("0"))
    count = sum((int(r["count_tops"] or 0) for r in rows), 0)
    value = None
    if perm.can_see_prices():
        value = sum((D(r["value"] or 0) for r in rows), Decimal("0"))
    return rows, {"kilos": kilos, "count_tops": count, "value": value}


def filters():
    """قوايم الفلتر: أصناف، ألوان، مخازن."""
    return {
        "products": db.query("SELECT id, name FROM products WHERE active ORDER BY name"),
        "colors": db.query("SELECT id, name FROM colors WHERE active ORDER BY name"),
        "warehouses": db.query("SELECT id, name FROM warehouses WHERE active ORDER BY name"),
    }
