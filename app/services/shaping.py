"""التشكيل ومتابعته (شاشات 28 → 29).

• إرسال قماش جاهز لجهة تشكيل: خروج من المخزن لعهدة المشكّل، **بدون قيد**
  (القماش بيفضل على 1300 مخزون جاهز لأنه ما زال ملكنا).
• الاستلام: الراجع مايزيدش عن المرسل، والهالك = المرسل − الراجع وبيتحمل على
  تكلفة الراجع، والقيد: مدين 1300 مخزون جاهز / دائن 2130 (أجرة التشكيل).
  لو القماش كان متقيّد على 1330 (خام/خيوط تحت التصنيع) بنقله على 1300 وقت الإرسال
  بقيد تحويل، وبعدها القيد النهائي زي التصنيع.
• الاستلام غير المسعّر ما بيدخلش المخزن ولا بيكتب قيد.
"""

from decimal import Decimal

from app import db
from app.errors import BusinessError, NotAllowed
from app.money import D, money, qty
from app.repos import docs
from app.services import accounting as acc
from app.services import audit, lock, perm, stock

ACCT_FACTORY = "2130"


def _factory(cur, factory_id, kind="shaping"):
    cur.execute("SELECT id, name, kind, active FROM factories WHERE id = %s",
                (factory_id,))
    row = cur.fetchone()
    if row is None:
        raise BusinessError("جهة التشكيل مش موجودة.")
    if not row["active"]:
        raise BusinessError(f"{row['name']} موقوفة — مش ينفع في مستند جديد.")
    return row


def shaping_factories():
    return db.query("SELECT id, name FROM factories WHERE active AND kind IN "
                    "('shaping','finishing') ORDER BY name")


# ================= إرسال (شاشة 28) =================
def create_send(doc_date, factory_id, warehouse_id, notes, lines):
    perm.require("shaping_send", "add")
    lock.check(doc_date)
    if not factory_id:
        raise BusinessError("اختار جهة التشكيل.")
    if not warehouse_id:
        raise BusinessError("اختار المخزن اللي هيخرج منه.")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل.")
    with db.transaction() as cur:
        factory = _factory(cur, factory_id)
        sys_no = docs.next_sys_no(cur, "shaping_sends")
        cur.execute(
            "INSERT INTO shaping_sends(sys_no, doc_date, factory_id, warehouse_id, notes) "
            "VALUES (%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, doc_date, factory_id, warehouse_id, notes or ""))
        doc_id = cur.fetchone()["id"]
        total = D(0)
        for i, ln in enumerate(lines, 1):
            k = D(ln.get("kilos") or 0)
            count = int(ln.get("count_tops") or 0)
            if k <= 0:
                raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر.")
            cur.execute("SELECT * FROM lots WHERE id = %s", (ln.get("lot_id"),))
            lot = cur.fetchone()
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود.")
            stock.check_available(cur, lot["id"], warehouse_id, k, count, lot["lot_no"])
            cost = D(lot["cost_per_kg"])
            value = money(k * cost)
            total += value
            cur.execute(
                "INSERT INTO shaping_send_lines(doc_id, lot_id, kilos, count_tops, "
                "cost_per_kg, value) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                (doc_id, lot["id"], k, count, cost, value))
            line_id = cur.fetchone()["id"]
            stock.post(cur, "shaping_send", doc_id, lot["id"], warehouse_id, -k, -count,
                       doc_line_id=line_id, note=f"إرسال تشكيل {sys_no}")
            cur.execute(
                "INSERT INTO shaping_custody(send_id, line_id, factory_id, lot_id, kilos, "
                "count_tops, cost_per_kg) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (doc_id, line_id, factory_id, lot["id"], k, count, cost))
        audit.record(cur, "create", "shaping_sends", doc_id, str(sys_no),
                     f"{len(lines)} سطر — {factory['name']}")
    return {"sys_no": sys_no, "doc_id": doc_id, "value": total}


def sends(limit=200):
    return perm.hide_money(db.query(
        "SELECT s.id, s.sys_no, s.doc_date, f.name AS factory, w.name AS warehouse, "
        "s.status, COALESCE(sum(l.kilos), 0) AS kilos, COALESCE(sum(l.value), 0) AS value, "
        "COALESCE((SELECT sum(c.kilos) FROM shaping_custody c WHERE c.send_id = s.id), 0) "
        "AS custody_kilos "
        "FROM shaping_sends s JOIN factories f ON f.id = s.factory_id "
        "JOIN warehouses w ON w.id = s.warehouse_id "
        "LEFT JOIN shaping_send_lines l ON l.doc_id = s.id "
        "GROUP BY s.id, s.sys_no, s.doc_date, f.name, w.name, s.status "
        "ORDER BY s.id DESC LIMIT %s", (limit,)))


def send_lines(doc_id):
    return perm.hide_money(db.query(
        "SELECT l.id, lt.lot_no, p.name AS product, l.kilos, l.count_tops, "
        "l.cost_per_kg, l.value FROM shaping_send_lines l "
        "JOIN lots lt ON lt.id = l.lot_id JOIN products p ON p.id = lt.product_id "
        "WHERE l.doc_id = %s ORDER BY l.id", (doc_id,)))


def send_custody(doc_id):
    return db.query(
        "SELECT c.id, lt.lot_no, c.kilos, c.count_tops FROM shaping_custody c "
        "JOIN lots lt ON lt.id = c.lot_id WHERE c.send_id = %s AND c.kilos > 0 "
        "ORDER BY c.id", (doc_id,))


def open_sends(factory_id=None):
    sql = ("SELECT s.id, s.sys_no, f.name AS factory, "
           "COALESCE((SELECT sum(c.kilos) FROM shaping_custody c WHERE c.send_id = s.id), 0)"
           " AS custody FROM shaping_sends s JOIN factories f ON f.id = s.factory_id "
           "WHERE s.status = 'posted'")
    args = []
    if factory_id:
        sql += " AND s.factory_id = %s"
        args.append(factory_id)
    sql += " ORDER BY s.id DESC"
    return [r for r in db.query(sql, tuple(args)) if D(r["custody"]) > 0]


def close_send(send_id, cancel=False):
    """إقفال ناقص أو إلغاء: العهدة الباقية ترجع للمخزن (بدون قيد)."""
    perm.require("shaping_send", "edit")
    with db.transaction() as cur:
        cur.execute("SELECT * FROM shaping_sends WHERE id = %s FOR UPDATE", (send_id,))
        row = cur.fetchone()
        if row is None:
            raise BusinessError("إذن التشكيل مش موجود.")
        if row["status"] != "posted":
            raise BusinessError("الإذن مقفول أو ملغي خلاص.")
        cur.execute("SELECT * FROM shaping_custody WHERE send_id = %s AND kilos > 0",
                    (send_id,))
        back = cur.fetchall()
        total = D(0)
        for c in back:
            stock.post(cur, "shaping_send_return", send_id, c["lot_id"], row["warehouse_id"],
                       D(c["kilos"]), int(c["count_tops"]), doc_line_id=c["id"],
                       note="إرجاع من التشكيل")
            total += D(c["kilos"])
            cur.execute("UPDATE shaping_custody SET kilos = 0, count_tops = 0 WHERE id = %s",
                        (c["id"],))
        status = "cancelled" if cancel else "closed"
        cur.execute("UPDATE shaping_sends SET status = %s WHERE id = %s", (status, send_id))
        audit.record(cur, "cancel" if cancel else "close", "shaping_sends", send_id,
                     str(row["sys_no"]), f"رجّع {qty(total)} كيلو")
    return {"status": status, "returned_kilos": total}


# ================= استلام (شاشة 29) =================
def create_receipt(doc_date, factory_id, send_id, warehouse_id, serial, notes, lines):
    perm.require("shaping_receipt", "add")
    lock.check(doc_date)
    if not factory_id:
        raise BusinessError("اختار جهة التشكيل.")
    if not send_id:
        raise BusinessError("اختار إذن التشكيل اللي الشغل جاي منه.")
    if not warehouse_id:
        raise BusinessError("اختار المخزن اللي هيستلم.")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل.")
    with db.transaction() as cur:
        factory = _factory(cur, factory_id)
        cur.execute("SELECT * FROM shaping_sends WHERE id = %s FOR UPDATE", (send_id,))
        send = cur.fetchone()
        if send is None:
            raise BusinessError("إذن التشكيل مش موجود.")
        if send["factory_id"] != factory_id:
            raise BusinessError("الإذن ده لجهة تشكيل تانية.")
        if send["status"] != "posted":
            raise BusinessError("الإذن مقفول أو ملغي.")
        cur.execute("SELECT * FROM shaping_custody WHERE send_id = %s AND kilos > 0",
                    (send_id,))
        custody = cur.fetchall()
        if not custody:
            raise BusinessError("مفيش عهدة متبقية على الإذن ده.")
        sent_kilos = sum((D(c["kilos"]) for c in custody), D(0))
        sent_value = money(sum((D(c["kilos"]) * D(c["cost_per_kg"]) for c in custody),
                               D(0)))

        out = D(0)
        for i, ln in enumerate(lines, 1):
            k = D(ln.get("kilos") or 0)
            if k <= 0:
                raise BusinessError(f"سطر {i}: الكيلو الراجع لازم يكون أكبر من صفر.")
            if not ln.get("lot_id"):
                raise BusinessError(f"سطر {i}: اختار اللوط.")
            out += k
        if out > sent_kilos:
            raise BusinessError(
                f"الكيلو الراجع ({qty(out)}) أكبر من المرسل ({qty(sent_kilos)}).")

        priced = all(ln.get("shape_price") not in (None, "") for ln in lines)
        sys_no = docs.next_sys_no(cur, "shaping_receipts")
        cur.execute(
            "INSERT INTO shaping_receipts(sys_no, serial, doc_date, factory_id, send_id, "
            "warehouse_id, notes, priced, sent_kilos, sent_value) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, serial or "", doc_date, factory_id, send_id, warehouse_id,
             notes or "", priced, sent_kilos, sent_value))
        doc_id = cur.fetchone()["id"]
        for ln in lines:
            cur.execute("SELECT * FROM lots WHERE id = %s", (ln["lot_id"],))
            lot = cur.fetchone()
            cur.execute(
                "INSERT INTO shaping_receipt_lines(doc_id, lot_id, product_id, color_id, "
                "kilos, count_tops, shape_price, posted) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,FALSE)",
                (doc_id, lot["id"], lot["product_id"], lot["color_id"], D(ln["kilos"]),
                 int(ln.get("count_tops") or 0),
                 None if ln.get("shape_price") in (None, "") else D(ln["shape_price"])))
        cur.execute("UPDATE shaping_custody SET kilos = 0, count_tops = 0 WHERE send_id = %s",
                    (send_id,))
        if priced:
            _post_receipt(cur, doc_id)
        audit.record(cur, "create", "shaping_receipts", doc_id, str(sys_no),
                     f"{len(lines)} سطر — {factory['name']}")
    return {"sys_no": sys_no, "doc_id": doc_id, "priced": priced}


def _post_receipt(cur, doc_id):
    """يرحّل الاستلام: التكلفة على الكيلو الراجع + دخول المخزن + القيد."""
    cur.execute("SELECT * FROM shaping_receipts WHERE id = %s FOR UPDATE", (doc_id,))
    doc = cur.fetchone()
    cur.execute("SELECT * FROM shaping_receipt_lines WHERE doc_id = %s ORDER BY id",
                (doc_id,))
    rows = cur.fetchall()
    out_kilos = sum((D(r["kilos"]) for r in rows), D(0))
    if out_kilos <= 0:
        raise BusinessError("الاستلام من غير كيلو راجع.")
    sent_value = money(doc["sent_value"])
    fee = money(sum((D(doc["sent_kilos"]) * D(r["shape_price"] or 0) *
                     (D(r["kilos"]) / out_kilos) for r in rows), D(0)))
    total = money(sent_value + fee)

    posted = D(0)
    reval = D(0)
    for idx, r in enumerate(rows):
        share = money(total * (D(r["kilos"]) / out_kilos))
        if idx == len(rows) - 1:
            share = money(total - posted)
        posted += share
        per_kg = (D(share) / D(r["kilos"])).quantize(Decimal("0.0001"))
        # لو اللوط فيه كيلو تاني مش داخل الاستلام ده، تغيير التكلفة بيمسّه كمان،
        # فلازم يتقيد فرق التقييم علشان قيمة المخزون تفضل مطابقة للدفاتر
        cur.execute("SELECT cost_per_kg FROM lots WHERE id = %s", (r["lot_id"],))
        old_cost = D(cur.fetchone()["cost_per_kg"])
        cur.execute("SELECT COALESCE(sum(kilos), 0) AS k FROM stock_balances "
                    "WHERE lot_id = %s", (r["lot_id"],))
        remaining = D(cur.fetchone()["k"])
        if remaining > 0 and per_kg != old_cost:
            reval += money(remaining * (per_kg - old_cost))
        cur.execute("UPDATE shaping_receipt_lines SET total_cost = %s, cost_per_kg = %s, "
                    "posted = TRUE WHERE id = %s", (share, per_kg, r["id"]))
        cur.execute("UPDATE lots SET cost_per_kg = %s WHERE id = %s", (per_kg, r["lot_id"]))
        stock.post(cur, "shaping_receipt", doc_id, r["lot_id"], doc["warehouse_id"],
                   D(r["kilos"]), int(r["count_tops"]), doc_line_id=r["id"],
                   note=f"استلام تشكيل {doc['sys_no']}")

    entry = []
    if fee:
        factory_acc = acc.party_account(cur, "factory", doc["factory_id"])
        entry = [(acc.account(acc.INVENTORY)["id"], fee, 0, "أجرة تشكيل على المخزون"),
                 (factory_acc, 0, fee, "مستحق جهة التشكيل")]
        acc.post_entry(cur, doc["doc_date"], f"استلام تشكيل {doc['sys_no']}", entry,
                       source_type="shaping_receipts", source_id=doc_id)
    if reval:
        inv = acc.account(acc.INVENTORY)["id"]
        rev = acc.account("5160")["id"]
        value = reval if reval > 0 else -reval
        lines = ([(inv, value, 0, "فرق تقييم الباقي من اللوط"),
                  (rev, 0, value, "فرق إعادة تقييم")]
                 if reval > 0 else
                 [(rev, value, 0, "فرق إعادة تقييم"),
                  (inv, 0, value, "فرق تقييم الباقي من اللوط")])
        acc.post_entry(cur, doc["doc_date"],
                       f"فرق تقييم باقي اللوط — استلام تشكيل {doc['sys_no']}", lines,
                       source_type="shaping_receipts", source_id=doc_id)
    cur.execute("UPDATE shaping_receipts SET priced = TRUE WHERE id = %s", (doc_id,))
    cur.execute("UPDATE shaping_sends SET status = 'closed' WHERE id = %s",
                (doc["send_id"],))
    return total


def set_prices(doc_id, prices):
    perm.require("shaping_pricing", "add")
    if not perm.can_see_prices():
        raise NotAllowed("تسعير التشكيل محتاج صلاحية «يشوف الأسعار».")
    if not prices:
        raise BusinessError("مفيش أسعار اتكتبت.")
    with db.transaction() as cur:
        cur.execute("SELECT * FROM shaping_receipts WHERE id = %s FOR UPDATE", (doc_id,))
        doc = cur.fetchone()
        if doc is None:
            raise BusinessError("إذن الاستلام مش موجود.")
        if doc["priced"]:
            raise BusinessError("الإذن ده اتسعّر قبل كده.")
        for line_id, value in prices.items():
            if value in (None, ""):
                continue
            cur.execute("UPDATE shaping_receipt_lines SET shape_price = %s WHERE id = %s "
                        "AND doc_id = %s", (D(value), line_id, doc_id))
        left = db.query("SELECT count(*) AS n FROM shaping_receipt_lines WHERE doc_id = %s "
                        "AND shape_price IS NULL", (doc_id,))[0]["n"]
        total = D(0)
        if left == 0:
            total = _post_receipt(cur, doc_id)
        audit.record(cur, "price", "shaping_receipts", doc_id, str(doc["sys_no"]),
                     f"تسعير — فاضل {left} سطر")
    return {"doc_id": doc_id, "unpriced": left, "total": total}


def unpriced_receipts(limit=200):
    return perm.hide_money(db.query(
        "SELECT r.id, r.sys_no, r.serial, r.doc_date, f.name AS factory, "
        "count(l.id) FILTER (WHERE l.shape_price IS NULL) AS unpriced_lines, "
        "count(l.id) AS lines, COALESCE(sum(l.kilos), 0) AS kilos "
        "FROM shaping_receipts r JOIN factories f ON f.id = r.factory_id "
        "JOIN shaping_receipt_lines l ON l.doc_id = r.id "
        "WHERE r.priced = FALSE GROUP BY r.id, r.sys_no, r.serial, r.doc_date, f.name "
        "ORDER BY r.id DESC LIMIT %s", (limit,)))


def receipts(limit=200):
    return perm.hide_money(db.query(
        "SELECT r.id, r.sys_no, r.serial, r.doc_date, f.name AS factory, "
        "w.name AS warehouse, s.sys_no AS send_no, r.priced, r.sent_kilos, "
        "COALESCE(sum(l.kilos), 0) AS kilos, COALESCE(sum(l.total_cost), 0) AS value "
        "FROM shaping_receipts r JOIN factories f ON f.id = r.factory_id "
        "JOIN warehouses w ON w.id = r.warehouse_id "
        "LEFT JOIN shaping_sends s ON s.id = r.send_id "
        "LEFT JOIN shaping_receipt_lines l ON l.doc_id = r.id "
        "GROUP BY r.id, r.sys_no, r.serial, r.doc_date, f.name, w.name, s.sys_no, "
        "r.priced, r.sent_kilos ORDER BY r.id DESC LIMIT %s", (limit,)))


def receipt_lines(doc_id):
    return perm.hide_money(db.query(
        "SELECT l.id, lt.lot_no, p.name AS product, c.name AS color, l.kilos, "
        "l.count_tops, l.shape_price, l.total_cost, l.cost_per_kg "
        "FROM shaping_receipt_lines l JOIN lots lt ON lt.id = l.lot_id "
        "JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id WHERE l.doc_id = %s ORDER BY l.id",
        (doc_id,)))
