"""تسوية المخزون (شاشة 30): زيادة أو نقص بفرق الجرد.

• السبب إجباري (قايمة + نص حر) — بدون سبب التسوية بترفض.
• النقص مايزيدش عن المتاح، إلا لو المستخدم أدمن (صلاحية «تسوية بالزيادة على الرصيد»).
• التسوية على لوط مسعّر بتغيّر قيمة المخزون، فمحتاجة صلاحية الأسعار.
• الحركة في دفتر المخزون من نوع adjustment (بالسالب للنقص والموجب للزيادة).
• القيد: نقص → مدين 5150 تسويات مخزون / دائن 1300.
         زيادة → مدين 1300 / دائن 5150.
• الزيادة بتتقيّم بتكلفة اللوط نفسها (مش بتغيّر تكلفته). تغيير التكلفة له شاشة
  «إعادة تقييم المخزون» — كده قيمة المخزون في الدفاتر بتفضل مطابقة للرصيد بالظبط.
"""

from decimal import Decimal

from app import db
from app.errors import BusinessError, NotAllowed
from app.money import D, money, qty
from app.repos import docs
from app.services import accounting as acc
from app.services import stock_value as sv
from app.services import audit, context, lock, perm, stock

ACCT_ADJUST = "5150"

KIND_LABEL = {"increase": "زيادة", "decrease": "نقص"}

REASONS = [
    ("stocktake", "جرد فعلي"),
    ("damage", "تلف"),
    ("loss", "فقد / هالك"),
    ("weight", "فرق وزن"),
    ("entry", "خطأ إدخال"),
    ("other", "أخرى"),
]


def reasons():
    return [{"code": c, "label": l} for c, l in REASONS]


def reason_label(code):
    return dict(REASONS).get(code, code or "")


def lots_in_warehouse(warehouse_id):
    """اللوطات اللي ليها رصيد في المخزن — مدخلات التسوية."""
    if not warehouse_id:
        return []
    rows = db.query(
        "SELECT l.id, l.lot_no, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, sb.kilos, "
        "sb.count_tops, l.cost_per_kg FROM lots l "
        "JOIN stock_balances sb ON sb.lot_id = l.id "
        "JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE sb.warehouse_id = %s AND sb.kilos > 0 ORDER BY l.lot_no",
        (warehouse_id,))
    return perm.hide_money(rows)


def create(doc_date, warehouse_id, kind, reason_code, reason_text, notes, lines):
    perm.require("stock_adjustment", "add")
    lock.check(doc_date)
    if not warehouse_id:
        raise BusinessError("اختار المخزن اللي التسوية عليه.")
    if kind not in KIND_LABEL:
        raise BusinessError("اختار نوع التسوية: زيادة ولا نقص.")
    if not reason_code:
        raise BusinessError("سبب التسوية إجباري — اختار السبب من القايمة.")
    if reason_code not in dict(REASONS):
        raise BusinessError("سبب التسوية مش في القايمة.")
    reason_text = (reason_text or "").strip()
    if reason_code == "other" and not reason_text:
        raise BusinessError("اكتب سبب التسوية في خانة النص (اخترت «أخرى»).")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل.")

    sign = 1 if kind == "increase" else -1
    user = context.current_user()
    admin = bool(getattr(user, "is_admin", False)) if user else False
    see_prices = perm.can_see_prices()

    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "adjustments")
        cur.execute(
            "INSERT INTO adjustments(sys_no, doc_date, warehouse_id, kind, reason_code, "
            "reason_text, notes) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, doc_date, warehouse_id, kind, reason_code, reason_text, notes or ""))
        doc_id = cur.fetchone()["id"]
        total = D(0)
        total_k = D(0)
        for i, ln in enumerate(lines, 1):
            k = D(ln.get("kilos") or 0)
            if k <= 0:
                raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر.")
            count = int(ln.get("count_tops") or 0)
            if count < 0:
                raise BusinessError(f"سطر {i}: العدد مش ينفع يكون سالب.")
            cur.execute("SELECT * FROM lots WHERE id = %s FOR UPDATE",
                        (ln.get("lot_id"),))
            lot = cur.fetchone()
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود.")
            lot_cost = D(lot["cost_per_kg"])
            if lot_cost > 0 and not see_prices:
                raise NotAllowed(
                    "التسوية على لوط مسعّر بتغيّر قيمة المخزون، ومحتاجة صلاحية "
                    "«يشوف الأسعار».")
            if kind == "increase":
                cost = lot_cost
                raw = ln.get("cost_per_kg")
                if raw not in (None, "") and D(raw) > 0 and D(raw) != lot_cost:
                    raise BusinessError(
                        f"سطر {i}: الزيادة بتتقيّم بتكلفة اللوط "
                        f"({money(lot_cost)} للكيلو). لو عايز تغيّر تكلفة اللوط "
                        "استخدم «إعادة تقييم المخزون».")
                if cost <= 0:
                    raise BusinessError(
                        f"سطر {i}: اللوط لسه من غير تكلفة — سعّره الأول.")
            else:
                cost = lot_cost
            value = money(k * cost)
            if kind == "decrease":
                # النقص ما يتعداش المتاح لأي حد — حتى المدير: التسوية بتصحح
                # الجرد، مش بتخلي المخزون بالسالب.
                stock.check_available(cur, lot["id"], warehouse_id, k, count,
                                      lot["lot_no"])
            cur.execute(
                "INSERT INTO adjustment_lines(doc_id, lot_id, product_id, color_id, "
                "kilos, count_tops, cost_per_kg, value) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                (doc_id, lot["id"], lot["product_id"], lot["color_id"], k, count,
                 cost, value))
            line_id = cur.fetchone()["id"]
            stock.post(cur, "adjustment", doc_id, lot["id"], warehouse_id,
                       sign * k, sign * count, doc_line_id=line_id,
                       note=f"{KIND_LABEL[kind]} جرد {sys_no}", doc_date=doc_date)
            total += D(value)
            total_k += k
        # القيمة = تغيّر قيمة اللوط المقرّبة من حركة المخزن نفسها
        total = abs(sv.movement_value(cur, "adjustment", doc_id))
        cur.execute("UPDATE adjustments SET total_value = %s WHERE id = %s",
                    (total, doc_id))
        if total > 0:
            inv = acc.account(acc.INVENTORY)["id"]
            adj = acc.account(ACCT_ADJUST)["id"]
            if kind == "decrease":
                entry = [(adj, total, 0, "نقص جرد على المخزون"),
                         (inv, 0, total, "نقص مخزون")]
            else:
                entry = [(inv, total, 0, "زيادة مخزون"),
                         (adj, 0, total, "زيادة جرد على المخزون")]
            acc.post_entry(cur, doc_date,
                           f"تسوية مخزون {sys_no} — {KIND_LABEL[kind]}",
                           entry, source_type="adjustments", source_id=doc_id)
        audit.record(cur, "create", "adjustments", doc_id, str(sys_no),
                     f"{KIND_LABEL[kind]} — {reason_label(reason_code)} — "
                     f"{qty(total_k)} كيلو")
    return {"sys_no": sys_no, "doc_id": doc_id, "value": total, "kilos": total_k}


def documents(limit=200):
    return perm.hide_money(db.query(
        "SELECT a.id, a.sys_no, a.doc_date, w.name AS warehouse, a.kind, "
        "a.reason_code, a.reason_text, a.notes, a.total_value, a.status, "
        "COALESCE(sum(l.kilos), 0) AS kilos, "
        "COALESCE(sum(l.count_tops), 0) AS count_tops "
        "FROM adjustments a JOIN warehouses w ON w.id = a.warehouse_id "
        "LEFT JOIN adjustment_lines l ON l.doc_id = a.id "
        "GROUP BY a.id, w.name ORDER BY a.id DESC LIMIT %s", (limit,)))


def lines(doc_id):
    return perm.hide_money(db.query(
        "SELECT l.id, lt.lot_no, p.name AS product, CASE WHEN lt.stage = 'raw' THEN NULL ELSE c.name END AS color, l.kilos, "
        "l.count_tops, l.cost_per_kg, l.value FROM adjustment_lines l "
        "JOIN lots lt ON lt.id = l.lot_id JOIN products p ON p.id = lt.product_id "
        "LEFT JOIN colors c ON c.id = lt.color_id WHERE l.doc_id = %s ORDER BY l.id",
        (doc_id,)))
