"""قايمة التسعير: كل المستندات المحفوظة بدون أسعار، من أي جهاز.

الموظف اللي بيكتب المستند بيسجل الحقائق بس (الصنف، الكمية، رقم الإذن، المورد،
المصبغة). موظف تاني — المحاسبة — بيفتح القايمة دي ويدخل الأسعار ويرحّل.
القايمة بتقرأ من قاعدة البيانات المشتركة، مش من حالة الشاشة.
"""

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
    if kind in ("ready", "raw"):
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


def set_prices(doc_type, doc_id, prices):
    """بيرحّل الأسعار للنوع الصح. prices: {line_id: price} أو
    {line_id: {"dye_price": .., "pack_price": ..}} لاستلام المصبغة."""
    perm.require(screen_of(doc_type), "add")
    if doc_type in ("ready", "raw"):
        return purchases.set_prices(doc_id, prices)
    if doc_type == "dye":
        return dye.set_dye_prices(doc_id, prices)
    raise ValueError("نوع مستند غير معروف")
