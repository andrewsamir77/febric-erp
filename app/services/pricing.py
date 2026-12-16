"""قايمة التسعير: كل المستندات المحفوظة بدون أسعار، من أي جهاز.

الموظف اللي بيكتب المستند بيسجل الحقائق بس (الصنف، الكمية، رقم الإذن، المورد،
المصبغة). موظف تاني — المحاسبة — بيفتح القايمة دي ويدخل الأسعار ويرحّل.
القايمة بتقرأ من قاعدة البيانات المشتركة، مش من حالة الشاشة.
"""

from app.services import dye, perm, purchases

KINDS = {
    "ready": ("po_ready", "أمر شراء منتج جاهز"),
    "raw": ("po_raw", "أمر شراء خام"),
    "dye": ("dye_receipt", "استلام من المصبغة"),
}

SCREEN = "pricing_queue"


def queue(kind=None):
    """كل المستندات الناقصة سعر، مع نوعها. kind: ready | raw | dye أو None للكل."""
    perm.require(SCREEN, "inquire")
    out = []
    if kind in (None, "ready", "raw"):
        for k in (("ready", "raw") if kind is None else (kind,)):
            for row in purchases.unpriced_docs(k):
                d = dict(row)
                d["doc_type"] = k
                d["type_label"] = KINDS[k][1]
                d["doc_id"] = d["id"]
                out.append(d)
    if kind in (None, "dye"):
        for row in dye.unpriced_docs():
            d = dict(row)
            d["doc_type"] = "dye"
            d["type_label"] = KINDS["dye"][1]
            d["doc_id"] = d["id"]
            out.append(d)
    out.sort(key=lambda r: (r["doc_type"], r["sys_no"]))
    return out


def lines(doc_type, doc_id):
    perm.require(SCREEN, "inquire")
    if doc_type in ("ready", "raw"):
        return purchases.lines_with_ids(doc_id)
    if doc_type == "dye":
        return dye.lines_with_ids(doc_id)
    raise ValueError("نوع مستند غير معروف")


def set_prices(doc_type, doc_id, prices):
    """بيرحّل الأسعار للنوع الصح. prices: {line_id: price} أو
    {line_id: {"dye_price": .., "pack_price": ..}} لاستلام المصبغة."""
    perm.require(SCREEN, "add")
    if doc_type in ("ready", "raw"):
        return purchases.set_prices(doc_id, prices)
    if doc_type == "dye":
        return dye.set_dye_prices(doc_id, prices)
    raise ValueError("نوع مستند غير معروف")
