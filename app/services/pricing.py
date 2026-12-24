"""قايمة التسعير: كل المستندات المحفوظة بدون أسعار، من أي جهاز.

الموظف اللي بيكتب المستند بيسجل الحقائق بس (الصنف، الكمية، رقم الإذن، المورد،
المصبغة). موظف تاني — المحاسبة — بيفتح القايمة دي ويدخل الأسعار ويرحّل.
القايمة بتقرأ من قاعدة البيانات المشتركة، مش من حالة الشاشة.
"""

from app import db
from app.errors import BusinessError, NotFound
from app.services import dye, perm, purchases

KINDS = {
    "raw": ("pricing_raw", "تسعير الخام"),
    "ready": ("pricing_ready", "تسعير الجاهز"),
    "dye": ("pricing_dye", "تسعير المصابغ"),
}

TITLES = {k: v[1] for k, v in KINDS.items()}


EXTRA_SCREENS = {"lot": "pricing_ready"}


def screen_of(kind):
    if kind in EXTRA_SCREENS:
        return EXTRA_SCREENS[kind]
    if kind not in KINDS:
        raise ValueError("نوع تسعير غير معروف")
    return KINDS[kind][0]


def queue(kind):
    """مستندات نوع واحد لسه بدون سعر. kind: raw | ready | dye."""
    perm.require(screen_of(kind), "inquire")
    out = []
    if kind == "ready":
        seen = set()
        rows = list(purchases.unpriced_docs("ready"))
        rows += list(db.query(
            "SELECT DISTINCT p.id, p.sys_no, p.serial, p.doc_date, "
            "COALESCE(s.name, '—') AS party, COALESCE(w.name, '—') AS dest, "
            "COALESCE(SUM(l.kilos), 0) AS kilos, "
            "COALESCE(SUM(l.count_tops), 0) AS count_tops "
            "FROM purchases p JOIN purchase_lines l ON l.doc_id = p.id "
            "JOIN lots lt ON lt.id = l.lot_id "
            "LEFT JOIN suppliers s ON s.id = p.supplier_id "
            "LEFT JOIN warehouses w ON w.id = p.warehouse_id "
            "WHERE p.kind = 'ready' AND p.status = 'posted' AND lt.sale_price IS NULL "
            "GROUP BY p.id, p.sys_no, p.serial, p.doc_date, s.name, w.name"))
        for row in rows:
            if row["id"] in seen:
                continue
            seen.add(row["id"])
            d = dict(row)
            d["doc_type"] = "ready"
            d["type_label"] = KINDS["ready"][1]
            d["doc_id"] = d["id"]
            out.append(d)
        # اللوطات اللي جت من الصباغة أو من رصيد افتتاحي مالهاش أمر شراء جاهز،
        # فما كانتش بتظهر في القايمة خالص — وبالتالي عمرها ما اتحدد لها سعر بيع.
        for row in db.query(
                "SELECT l.id, l.lot_no, l.created_at::date AS doc_date, "
                "       pr.name AS product, COALESCE(w.name, '—') AS dest, "
                "       l.kilos_available AS kilos, l.count_available AS count_tops, "
                "       l.cost_per_kg "
                "FROM lots l JOIN products pr ON pr.id = l.product_id "
                "LEFT JOIN warehouses w ON w.id = l.warehouse_id "
                "WHERE l.stage IN ('ready','dyed') AND l.status = 'active' "
                "AND l.sale_price IS NULL AND l.cost_per_kg IS NOT NULL "
                "AND l.kilos_available > 0 "
                "AND NOT EXISTS (SELECT 1 FROM purchase_lines pl "
                "                JOIN purchases pu ON pu.id = pl.doc_id "
                "                WHERE pl.lot_id = l.id AND pu.kind = 'ready') "
                "ORDER BY l.lot_no"):
            d = dict(row)
            d["sys_no"] = d["lot_no"]
            d["serial"] = ""
            d["party"] = d["product"]
            d["doc_type"] = "lot"
            d["type_label"] = "لوط جاهز — سعر بيع"
            d["doc_id"] = d["id"]
            out.append(d)
    elif kind == "raw":
        for row in purchases.unpriced_docs(kind):
            d = dict(row)
            d["doc_type"] = kind
            d["type_label"] = KINDS[kind][1]
            d["doc_id"] = d["id"]
            out.append(d)
    else:
        for row in dye.unpriced_docs():
            d = dict(row)
            d["doc_type"] = "dye"
            d["type_label"] = KINDS["dye"][1]
            d["doc_id"] = d["id"]
            out.append(d)
    out.sort(key=lambda r: str(r["sys_no"]))
    return out


def lines(doc_type, doc_id):
    perm.require(screen_of(doc_type), "inquire")
    if doc_type in ("ready", "raw"):
        return purchases.lines_with_ids(doc_id)
    if doc_type == "dye":
        return dye.lines_with_ids(doc_id)
    if doc_type == "lot":
        rows = db.query(
            "SELECT l.id, l.lot_no, l.kilos_available AS kilos, "
            "       l.count_available AS count_tops, l.cost_per_kg, l.sale_price, "
            "       pr.name AS product "
            "FROM lots l JOIN products pr ON pr.id = l.product_id WHERE l.id = %s",
            (doc_id,))
        for r in rows:
            r["price"] = r["cost_per_kg"]
        return rows
    raise ValueError("نوع مستند غير معروف")


def set_prices(doc_type, doc_id, prices, sale_prices=None):
    """بيرحّل الأسعار للنوع الصح. prices: {line_id: price} أو
    {line_id: {"dye_price": .., "pack_price": ..}} لاستلام المصبغة."""
    perm.require(screen_of(doc_type), "add")
    if doc_type == "ready":
        return purchases.set_prices(doc_id, prices, sale_prices)
    if doc_type == "raw":
        return purchases.set_prices(doc_id, prices)
    if doc_type == "dye":
        return dye.set_dye_prices(doc_id, prices)
    if doc_type == "lot":
        return set_lot_sale_price(doc_id, (sale_prices or {}).get(doc_id))
    raise ValueError("نوع مستند غير معروف")


def set_lot_sale_price(lot_id, sale_price):
    """سعر بيع لوط جاهز أو مصبوغ (اللي جاي من الصباغة أو من رصيد افتتاحي)."""
    if sale_price in (None, ""):
        raise BusinessError("اكتب سعر البيع.")
    from app.money import price as price_of
    value = price_of(sale_price)
    if value <= 0:
        raise BusinessError("سعر البيع لازم يكون أكبر من صفر.")
    with db.transaction() as cur:
        cur.execute("SELECT l.id, l.lot_no, l.stage, l.status, l.sale_price "
                    "FROM lots l WHERE l.id = %s FOR UPDATE", (lot_id,))
        lot = cur.fetchone()
        if lot is None:
            raise NotFound("اللوط مش موجود.")
        if lot["stage"] not in ("ready", "dyed"):
            raise BusinessError(f"اللوط {lot['lot_no']} خام — البيع للمنتج الجاهز بس.")
        if lot["status"] != "active":
            raise BusinessError(f"اللوط {lot['lot_no']} ملغي.")
        cur.execute("UPDATE lots SET sale_price = %s WHERE id = %s", (value, lot_id))
        from app.services import audit
        audit.record(cur, "price", "lots", lot_id, lot["lot_no"],
                     f"سعر البيع {value}")
    return {"lot_id": lot_id, "sale_price": value}
