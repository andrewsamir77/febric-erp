"""قايمة التسعير: كل المستندات المحفوظة بدون أسعار، من أي جهاز.

الموظف اللي بيكتب المستند بيسجل الحقائق بس (الصنف، الكمية، رقم الإذن، المورد،
المصبغة). موظف تاني — المحاسبة — بيفتح القايمة دي ويدخل الأسعار ويرحّل.
القايمة بتقرأ من قاعدة البيانات المشتركة، مش من حالة الشاشة.
"""

from app import db
from app.services import dye, perm, purchases

KINDS = {
    "raw": ("pricing_raw", "تسعير الخام"),
    "ready": ("pricing_ready", "تسعير الجاهز"),
    "dye": ("pricing_dye", "تسعير المصابغ"),
}

TITLES = {k: v[1] for k, v in KINDS.items()}


def screen_of(kind):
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
    out.sort(key=lambda r: r["sys_no"])
    return out


def lines(doc_type, doc_id):
    perm.require(screen_of(doc_type), "inquire")
    if doc_type in ("ready", "raw"):
        return purchases.lines_with_ids(doc_id)
    if doc_type == "dye":
        return dye.lines_with_ids(doc_id)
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
    raise ValueError("نوع مستند غير معروف")
