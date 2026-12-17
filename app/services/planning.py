"""وحدة التخطيط (شاشة 27): أوامر تخطيط تنظيمية — بدون أثر مخزني أو محاسبي.

• أمر التخطيط بيسجل المطلوب من العميل وتاريخ التسليم والحالة، وما بيحجزش مخزون.
• الأمر الملغي ما بيتحوّلش لفاتورة بيع.
• التحويل لفاتورة بيع بيفتح شاشة البيع ومعاها بيانات الأمر (العميل والسطور).
"""

from app import db
from app.errors import BusinessError
from app.money import D, qty
from app.repos import docs
from app.services import audit, lock, perm

STATUS_LABEL = {"open": "مفتوح", "running": "تحت التنفيذ", "done": "خلص",
                "cancelled": "ملغي"}


def create_order(doc_date, customer_id, due_date, notes, lines):
    perm.require("plan_orders", "add")
    lock.check(doc_date)
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل.")
    for i, ln in enumerate(lines, 1):
        if not ln.get("product_id"):
            raise BusinessError(f"سطر {i}: اختار الصنف.")
        if D(ln.get("kilos") or 0) <= 0:
            raise BusinessError(f"سطر {i}: الكيلو المطلوب لازم يكون أكبر من صفر.")
    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "plan_orders")
        cur.execute(
            "INSERT INTO plan_orders(sys_no, doc_date, customer_id, due_date, notes) "
            "VALUES (%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, doc_date, customer_id, due_date, notes or ""))
        doc_id = cur.fetchone()["id"]
        for ln in lines:
            cur.execute(
                "INSERT INTO plan_order_lines(doc_id, product_id, color_id, kilos, "
                "count_tops, mfg_order_id) VALUES (%s,%s,%s,%s,%s,%s)",
                (doc_id, ln["product_id"], ln.get("color_id"), D(ln["kilos"]),
                 int(ln.get("count_tops") or 0), ln.get("mfg_order_id")))
        audit.record(cur, "create", "plan_orders", doc_id, str(sys_no),
                     f"{len(lines)} سطر")
    return {"sys_no": sys_no, "doc_id": doc_id}


def orders(limit=200):
    return db.query(
        "SELECT o.id, o.sys_no, o.doc_date, c.name AS customer, o.due_date, "
        "o.status, COALESCE(sum(l.kilos), 0) AS kilos, "
        "COALESCE(sum(l.count_tops), 0) AS count_tops "
        "FROM plan_orders o LEFT JOIN customers c ON c.id = o.customer_id "
        "LEFT JOIN plan_order_lines l ON l.doc_id = o.id "
        "GROUP BY o.id, o.sys_no, o.doc_date, c.name, o.due_date, o.status "
        "ORDER BY o.id DESC LIMIT %s", (limit,))


def order_lines(doc_id):
    return db.query(
        "SELECT l.id, p.name AS product, co.name AS color, l.kilos, l.count_tops, "
        "m.sys_no AS mfg_order FROM plan_order_lines l "
        "JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors co ON co.id = l.color_id "
        "LEFT JOIN manufacturing_orders m ON m.id = l.mfg_order_id "
        "WHERE l.doc_id = %s ORDER BY l.id", (doc_id,))


def header(doc_id):
    rows = db.query(
        "SELECT o.*, c.name AS customer FROM plan_orders o "
        "LEFT JOIN customers c ON c.id = o.customer_id WHERE o.id = %s", (doc_id,))
    if not rows:
        raise BusinessError("أمر التخطيط مش موجود.")
    return rows[0]


def set_status(doc_id, status):
    if status not in STATUS_LABEL:
        raise BusinessError("حالة غير معروفة.")
    perm.require("plan_orders", "edit")
    with db.transaction() as cur:
        cur.execute("SELECT * FROM plan_orders WHERE id = %s FOR UPDATE", (doc_id,))
        row = cur.fetchone()
        if row is None:
            raise BusinessError("أمر التخطيط مش موجود.")
        cur.execute("UPDATE plan_orders SET status = %s WHERE id = %s", (status, doc_id))
        audit.record(cur, "edit", "plan_orders", doc_id, str(row["sys_no"]),
                     f"الحالة: {STATUS_LABEL[status]}")
    return {"status": status, "label": STATUS_LABEL[status]}


def to_invoice(doc_id):
    """بيانات الأمر اللي شاشة البيع هتفتح بيها. الملغي مايتحوّلش."""
    order = header(doc_id)
    if order["status"] == "cancelled":
        raise BusinessError("أمر التخطيط ملغي — مش ينفع يتحوّل لفاتورة.")
    if order["status"] == "done":
        raise BusinessError("الأمر اتنفّذ خلاص — الفاتورة اتكتبت.")
    lines = order_lines(doc_id)
    return {"order": order, "lines": lines,
            "hint": f"طلب {order['sys_no']} — {order['customer'] or 'بدون عميل'}: " +
                    " + ".join(f"{l['product']} {l['color'] or ''} {qty(l['kilos'])} كجم"
                               for l in lines)}


def mark_invoiced(doc_id):
    """بعد كتابة الفاتورة: الأمر يبقى «خلص»."""
    return set_status(doc_id, "done")
