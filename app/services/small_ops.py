"""العمليات الصغيرة: تحديث الإضافات والتجهيز (35) وتحديث بيانات لوط (36).

• تحديث الإضافات: بيضيف بنود تكلفة (تعبئة/إضافات/تجهيز) على استلام مصبغة **اتسعّر
  خلاص**، بيعكس القيد القديم ويكتب قيد جديد بالتكلفة المعدلة في نفس المعاملة،
  والتكلفة الجديدة بتتوزع على كيلو اللوط.
• تحديث بيانات لوط: اللون والملاحظات والوصف الداخلي بس — ممنوع الكميات أو التكلفة،
  وكل تعديل بيتسجل في سجل التدقيق بالقديم والجديد.
"""

from decimal import Decimal

from app import db
from app.errors import BusinessError
from app.money import D, money, qty
from app.repos import docs
from app.services import accounting as acc
from app.services import audit, entries, lock, perm

PARTY_TYPES = [
    ("dyehouse", "مصبغة"),
    ("supplier", "مورد"),
    ("treasury", "خزينة"),
]

# شجرة اللوط: اللوط الأصلي وكل اللوطات الفرعية اللي طلعت منه بالتحويل
TREE_SQL = """
WITH RECURSIVE tree AS (
    SELECT id FROM lots WHERE id = %s
  UNION ALL
    SELECT l.id FROM lots l JOIN tree t ON l.parent_lot_id = t.id
)
"""


def _tree_ids(cur, lot_id):
    cur.execute(TREE_SQL + "SELECT t.id FROM tree t ORDER BY t.id", (lot_id,))
    return [r["id"] for r in cur.fetchall()]


def _sold_cogs(cur, lot_id, finished, new_cost, new_total, old_cost=None,
               allow_negative=False):
    """حصة الكيلو اللي اتباع خلاص من التكلفة المضافة.

    الكيلو المباع اتقيد بتكلفته وقت البيع، فالمطلوب دلوقتي الفرق بين تكلفته
    الجديدة والتكلفة اللي اتقيد بيها. الكيلو المباع بنجيبه من دفتر المخزون
    (بيع ناقص مرتجع عميل) والتكلفة اللي اتقيدت بنجيبها من سطور فواتير البيع.
    """
    cur.execute(TREE_SQL + """
        SELECT COALESCE(-sum(s.kilos), 0) AS sold
        FROM tree t JOIN stock_ledger s ON s.lot_id = t.id
        WHERE s.doc_type IN ('sale', 'sales_invoices_reverse', 'return_customer')""",
        (lot_id,))
    sold = D(cur.fetchone()["sold"])
    if sold < 0:
        sold = Decimal("0")
    if sold > D(finished):
        sold = D(finished)
    # الكيلو اللي خرج بتسوية أو عينة: اتقيد بتكلفة اللوط قبل الإضافة
    cur.execute(TREE_SQL + """
        SELECT COALESCE(-sum(s.kilos), 0) AS out_k
        FROM tree t JOIN stock_ledger s ON s.lot_id = t.id
        WHERE s.doc_type IN ('adjustment', 'adjustments_reverse',
                             'sample', 'samples_reverse')""",
        (lot_id,))
    out_k = D(cur.fetchone()["out_k"])
    if out_k < 0:
        out_k = Decimal("0")
    if sold <= 0 and out_k <= 0:
        return Decimal("0.00")
    cur.execute(TREE_SQL + """
        SELECT COALESCE(sum(l.kilos * l.cost_per_kg), 0) AS booked
        FROM tree t JOIN sales_invoice_lines l ON l.lot_id = t.id
        JOIN sales_invoices i ON i.id = l.doc_id
        WHERE i.status = 'posted'""", (lot_id,))
    booked = D(cur.fetchone()["booked"])
    cur.execute(TREE_SQL + """
        SELECT COALESCE(sum(l.kilos * COALESCE(l.cost_per_kg, lt.cost_per_kg)), 0) AS back
        FROM tree t JOIN return_customer_lines l ON l.lot_id = t.id
        JOIN lots lt ON lt.id = l.lot_id""", (lot_id,))
    booked -= D(cur.fetchone()["back"])
    cogs = money(sold * D(new_cost) - booked)
    if out_k > 0 and old_cost is not None:
        cogs = money(cogs + out_k * (D(new_cost) - D(old_cost)))
    if cogs < 0 and not allow_negative:
        # الإضافة عمرها ما تنقّص التكلفة؛ الإلغاء بس هو اللي بيرجّعها لتحت
        cogs = Decimal("0.00")
    if cogs > D(new_total):
        cogs = money(new_total)
    return cogs


def _party(doc, party_type, party_id):
    """الطرف اللي التكلفة المضافة بتتحمل عليه: مصبغة أو مورد أو خزينة."""
    if not party_type:
        party_type = "dyehouse"
    if party_type not in dict(PARTY_TYPES):
        raise BusinessError("الطرف المستحق لازم يكون مصبغة أو مورد أو خزينة.")
    if party_type == "dyehouse" and not party_id:
        party_id = doc["dyehouse_id"]
    if not party_id:
        raise BusinessError("اختار الطرف المستحق اللي التكلفة تتحمل عليه.")
    return party_type, int(party_id)


ITEM_KINDS = [
    ("packing", "تعبئة"),
    ("additions", "إضافات"),
    ("finishing", "تجهيز"),
]


def kind_label(code):
    return dict(ITEM_KINDS).get(code, code or "")


# ================= 35: تحديث الإضافات والتجهيز =================
def priced_receipts(limit=100):
    return db.query(
        "SELECT r.id, r.sys_no, r.serial, r.doc_date, r.dyehouse_id, "
        "d.name AS dyehouse, "
        "COALESCE(sum(l.finished_kilos), 0) AS kilos, "
        "COALESCE(sum(l.total_cost), 0) AS total "
        "FROM dye_receipts r JOIN dyehouses d ON d.id = r.dyehouse_id "
        "LEFT JOIN dye_receipt_lines l ON l.doc_id = r.id "
        "WHERE r.priced AND r.status = 'posted' "
        "GROUP BY r.id, d.name ORDER BY r.id DESC LIMIT %s", (limit,))


def receipt_lines(receipt_id):
    return db.query(
        "SELECT l.id, l.lot_id, lt.lot_no, p.name AS product, l.raw_kilos, "
        "l.finished_kilos, l.count_tops, l.dye_price, l.pack_price, l.total_cost, "
        "l.cost_per_kg FROM dye_receipt_lines l JOIN lots lt ON lt.id = l.lot_id "
        "JOIN products p ON p.id = lt.product_id WHERE l.doc_id = %s ORDER BY l.id",
        (receipt_id,))


def add_costs(doc_date, receipt_id, notes, items, party_type="dyehouse", party_id=None):
    perm.require("dye_update", "add")
    lock.check(doc_date)
    if not receipt_id:
        raise BusinessError("اختار إذن الاستلام اللي عايز تحدّثه.")
    if not items:
        raise BusinessError("ضيف بند تكلفة واحد على الأقل.")
    added = Decimal("0")
    for i, it in enumerate(items, 1):
        if it.get("kind") not in dict(ITEM_KINDS):
            raise BusinessError(f"بند {i}: اختار نوع التكلفة.")
        amount = D(it.get("amount"))
        if amount <= 0:
            raise BusinessError(f"بند {i}: المبلغ لازم يكون أكبر من صفر.")
        added += money(amount)
    if added <= 0:
        raise BusinessError("إجمالي البنود صفر.")

    with db.transaction() as cur:
        cur.execute("SELECT * FROM dye_receipts WHERE id = %s FOR UPDATE", (receipt_id,))
        doc = cur.fetchone()
        if doc is None:
            raise BusinessError("إذن الاستلام مش موجود.")
        if doc.get("status") == "cancelled":
            # إضافة تكلفة على إذن ملغي بتعيد كتابة قيده وتخرب المخزون (1310)
            raise BusinessError(
                "إذن الاستلام ده ملغي — مينفعش تضيف عليه تكاليف. لو محتاج "
                "التكلفة، سجّل إذن استلام جديد أو رجّع الإذن الأول.")
        if not doc["priced"]:
            raise BusinessError("الإذن ده لسه ما اتسعّرش — سعّره الأول من شاشة تسعير المصابغ.")
        cur.execute(
            "SELECT l.*, lt.lot_no, "
            "COALESCE(l.raw_price, "
            "         (SELECT pl.price FROM purchase_lines pl "
            "          WHERE pl.lot_id = l.lot_id ORDER BY pl.id LIMIT 1), 0) AS raw_price "
            "FROM dye_receipt_lines l JOIN lots lt ON lt.id = l.lot_id "
            "WHERE l.doc_id = %s ORDER BY l.id", (receipt_id,))
        rows = cur.fetchall()
        if not rows:
            raise BusinessError("الإذن ده مفيش فيه سطور.")
        total_fin = sum((D(r["finished_kilos"]) for r in rows), Decimal("0"))
        if total_fin <= 0:
            raise BusinessError("الإذن ده مفيش فيه كيلو مستلم.")

        # إعادة تقييم بعد الاستلام بتغيّر أساس التكلفة: أي إضافة بعدها بتعيد كتابة
        # قيد الإذن بتكلفة جديدة وتكسر مطابقة 1300 لقيمة المخزون. فبنرفض وبنقول
        # الخطوة الصح بدل ما نبوّظ الأرقام.
        _refuse_if_revalued_after(cur, rows, doc)
        ptype, pid = _party(doc, party_type, party_id)
        # بصمة التحديث: نفس الإذن ونفس البنود ونفس التاريخ = نفس التحديث.
        # بتمنع تسجيل التكلفة مرتين لو اتحفظ مرتين أو اتنين حفظوا في نفس اللحظة.
        import hashlib
        sig_src = "|".join([str(receipt_id), str(doc_date), str(ptype), str(pid)] + [
            "%s:%s:%s" % (it.get("kind"), money(D(it.get("amount"))),
                          D(it.get("kilos") or 0)) for it in items])
        sig = hashlib.sha256(sig_src.encode("utf-8")).hexdigest()
        cur.execute("SELECT 1 FROM dye_updates WHERE sig = %s AND status <> 'cancelled'",
                    (sig,))
        if cur.fetchone():
            raise BusinessError(
                "التحديث ده اتسجل قبل كده على نفس الإذن بنفس البنود — "
                "لو محتاج تضيف تكلفة تانية غيّر المبلغ أو البند.")
        sys_no = docs.next_sys_no(cur, "dye_updates")
        cur.execute("INSERT INTO dye_updates(sys_no, doc_date, receipt_id, notes, "
                    "added_total, party_type, party_id, sig) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                    (sys_no, doc_date, receipt_id, notes or "", money(added),
                     ptype, pid, sig))
        doc_id = cur.fetchone()["id"]
        for it in items:
            cur.execute("INSERT INTO dye_update_items(doc_id, kind, amount, kilos) "
                        "VALUES (%s,%s,%s,%s)",
                        (doc_id, it["kind"], money(D(it.get("amount"))),
                         D(it.get("kilos") or 0)))

        _post_receipt_cost(cur, doc, receipt_id, doc_date, added, rows,
                           f"{doc['sys_no']} (تحديث {sys_no})", party=(ptype, pid))
        audit.record(cur, "update", "dye_receipts", receipt_id, str(doc["sys_no"]),
                     f"إضافات {money(added)} — {len(items)} بند — "
                     f"على {dict(PARTY_TYPES)[ptype]}")
    return {"sys_no": sys_no, "doc_id": doc_id, "added": money(added),
            "party_type": ptype, "party_id": pid}


def _refuse_if_revalued_after(cur, rows, doc):
    """بيرفض التحديث لو اللوط اتقيّم من جديد أو اتصححت تكلفته بعد إذن الاستلام."""
    from app.services import cost_correction
    cost_correction.refuse_if_corrected_after(
        cur, [r["lot_id"] for r in rows], doc["created_at"])
    cur.execute(
        "SELECT r.sys_no, r.doc_date FROM revaluations r "
        "JOIN revaluation_lines l ON l.doc_id = r.id "
        "WHERE l.lot_id = ANY(%s) AND r.status <> 'cancelled' AND r.created_at > %s "
        "ORDER BY r.created_at LIMIT 1",
        (cost_correction.with_transferred_parts(cur, [r["lot_id"] for r in rows]),
         doc["created_at"]))
    rv = cur.fetchone()
    if rv:
        raise BusinessError(
            f"اللوط ده اتقيّم من جديد بعد إذن الاستلام (إعادة تقييم رقم {rv['sys_no']} "
            f"بتاريخ {rv['doc_date']}) — التكلفة المضافة بعد التقييم بتكسر مطابقة "
            "المخزون. الغي إعادة التقييم الأول، وبعدها ضيف التكلفة، وبعدها قيّم تاني.")


def _post_receipt_cost(cur, doc, receipt_id, doc_date, added, rows, label,
                       party_rows=None, party=None, allow_negative=False):
    """يعيد كتابة قيد الإذن بتكلفة الإضافات السارية، ويكتب التكلفة على اللوطات.

    added: التغيّر في إجمالي تكلفة السطور (موجب للإضافة، سالب للإلغاء).
    party_rows: صفوف الإضافات السارية اللي بتتحمل على الأطراف.
    """
    # مدين 1300 في القيد الساري القديم — القيد الجديد لازم يكمّل عليه
    cur.execute(
        "SELECT e.id FROM journal_entries e WHERE e.source_type = 'dye_receipts' "
        "AND e.source_id = %s AND e.status = 'posted' AND e.reverses_id IS NULL "
        "AND NOT EXISTS (SELECT 1 FROM journal_entries r WHERE r.reverses_id = e.id)",
        (receipt_id,))
    _row = cur.fetchone()
    prev_inv = Decimal("0")
    if _row:
        cur.execute("SELECT COALESCE(sum(l.debit), 0) AS d FROM journal_lines l "
                    "JOIN accounts a ON a.id = l.account_id "
                    "WHERE l.entry_id = %s AND a.code = '1300'", (_row["id"],))
        prev_inv = D(cur.fetchone()["d"])
    _reverse_current(cur, receipt_id, doc_date, label)
    # كل الإضافات السابقة والجديدة على الإذن ده — علشان القيد اللي بيتكتب
    # من الأول يوزّعها على الأطراف اللي اتحملت عليها فعلاً.
    if party_rows is None:
        cur.execute("SELECT party_type, party_id, added_total FROM dye_updates "
                    "WHERE receipt_id = %s AND status <> 'cancelled' ORDER BY id",
                    (receipt_id,))
        party_rows = cur.fetchall()
    per_party = [((u["party_type"], u["party_id"]), D(u["added_total"]))
                 for u in party_rows]
    line_fees = [{} for _ in rows]
    for (key, amt) in per_party:
        done = Decimal("0")
        for idx, r in enumerate(rows):
            fin = D(r["finished_kilos"])
            if idx == len(rows) - 1:
                part = money(amt) - done
            else:
                part = money(money(amt) * fin / total_fin)
                done += part
            line_fees[idx][key] = line_fees[idx].get(key, Decimal("0")) + part
    parts = []
    allocated = Decimal("0")
    inv_total = Decimal("0")
    for idx, r in enumerate(rows):
        fin = D(r["finished_kilos"])
        if idx == len(rows) - 1:
            share = money(added) - allocated
        else:
            share = money(money(added) * fin / total_fin)
            allocated += share
        old_total = D(r["total_cost"])
        raw_cost = money(D(r["raw_kilos"]) * D(r["raw_price"] or 0))
        new_total = money(old_total + share)
        new_cost = (new_total / fin).quantize(Decimal("0.0001"))
        cur.execute("UPDATE dye_receipt_lines SET total_cost = %s, cost_per_kg = %s "
                    "WHERE id = %s", (new_total, new_cost, r["id"]))
        # التكلفة الجديدة لازم توصل لكل اللوطات الفرعية كمان — ما عدا
        # الباقي الخام اللي لسه عند المصبغة: ده بيتقيّم بسعر شراء الخام
        # (قرار العميل 25 ديسمبر)، مش بتكلفة اللوط بعد الصباغة.
        cur.execute(TREE_SQL + "UPDATE lots SET cost_per_kg = %s "
                    "WHERE id IN (SELECT id FROM tree) AND stage <> 'raw' "
                    "AND id NOT IN (SELECT lot_id FROM dye_receipt_lines "
                    "WHERE doc_id <> %s)",
                    (r["lot_id"], new_cost, receipt_id))
        # قيمة اللي فضل في المخزن بعد التكلفة الجديدة — بنفس تقريب التقرير
        # (ROUND لكل لوط)، والفرق كله بيتحمل على تكلفة المبيعات. كده 1300
        # بيساوي تقرير المخزون بالقرش بعد كل إضافة.
        cur.execute(TREE_SQL + """
            SELECT b.kilos, l.cost_per_kg AS new_cost
            FROM tree t
            JOIN stock_balances b ON b.lot_id = t.id
            JOIN lots l ON l.id = t.id
            WHERE l.stage <> 'raw' AND b.kilos <> 0
            AND l.id NOT IN (SELECT lot_id FROM dye_receipt_lines
                             WHERE doc_id <> %s)""", (r["lot_id"], receipt_id))
        old_c = D(r["cost_per_kg"] or 0)
        inv_share = sum((money(D(x["kilos"]) * D(x["new_cost"]))
                         - money(D(x["kilos"]) * old_c)
                         for x in cur.fetchall()), Decimal("0"))
        inv_total += inv_share
        # حصة الكيلو اللي اتباع خلاص بتتحمل على تكلفة المبيعات، مش المخزون
        sold_share = _sold_cogs(cur, r["lot_id"], fin, new_cost, new_total,
                                old_cost=r["cost_per_kg"],
                                allow_negative=allow_negative)
        parts.append((new_total, raw_cost, new_total - raw_cost, sold_share,
                      line_fees[idx]))
    want_inv = money(prev_inv + inv_total)
    got_inv = money(sum((p[0] for p in parts), Decimal("0"))
                    - sum((p[3] for p in parts), Decimal("0")))
    diff = want_inv - got_inv
    if diff and parts:
        last = parts[-1]
        parts[-1] = (last[0], last[1], last[2], money(last[3] - diff), last[4])
    entries.dye_receipt(cur, receipt_id, doc_date, doc["dyehouse_id"], parts,
                        label, backdated_ok=True, party=party)

def _reverse_current(cur, receipt_id, doc_date, reason):
    """بيعكس القيد الساري بس (اللي لسه ما اتعكسش) — مش كل قيود المستند."""
    cur.execute(
        "SELECT e.id FROM journal_entries e WHERE e.source_type = 'dye_receipts' "
        "AND e.source_id = %s AND e.status = 'posted' AND e.reverses_id IS NULL "
        "AND NOT EXISTS (SELECT 1 FROM journal_entries r WHERE r.reverses_id = e.id) "
        "ORDER BY e.id", (receipt_id,))
    for row in cur.fetchall():
        acc.reverse_entry(cur, row["id"], doc_date, reason)


def cancel_update_in_tx(cur, doc_id, doc_date, label):
    """إلغاء تحديث إضافات: تكلفة الإذن بترجع زي ما كانت قبل التحديث ده.

    بيتنفّذ جوه ترانزاكشن الإلغاء (المستند بيفضل في السجل بحالة ملغي)، وبيعيد
    كتابة قيد الإذن بتكلفة الإضافات السارية بس.
    """
    cur.execute("SELECT * FROM dye_updates WHERE id = %s FOR UPDATE", (doc_id,))
    u = cur.fetchone()
    if u is None:
        raise BusinessError("التحديث مش موجود.")
    if u.get("status") == "cancelled":
        raise BusinessError("التحديث ملغي قبل كده.")
    receipt_id = u["receipt_id"]
    cur.execute("SELECT * FROM dye_receipts WHERE id = %s FOR UPDATE", (receipt_id,))
    doc = cur.fetchone()
    if doc is None:
        raise BusinessError("إذن الاستلام مش موجود.")
    if doc.get("status") == "cancelled":
        raise BusinessError(
            "إذن الاستلام ده ملغي — التحديث اللي عليه ما يتلغيش، لأن الإذن نفسه "
            "اتعكس والقيد بتاعه اتشال.")
    cur.execute(
        "SELECT l.*, lt.lot_no, "
        "COALESCE(l.raw_price, "
        "         (SELECT pl.price FROM purchase_lines pl "
        "          WHERE pl.lot_id = l.lot_id ORDER BY pl.id LIMIT 1), 0) AS raw_price "
        "FROM dye_receipt_lines l JOIN lots lt ON lt.id = l.lot_id "
        "WHERE l.doc_id = %s ORDER BY l.id", (receipt_id,))
    rows = cur.fetchall()
    if not rows:
        raise BusinessError("الإذن ده مفيش فيه سطور.")
    _refuse_if_revalued_after(cur, rows, doc)
    cur.execute("SELECT party_type, party_id, added_total FROM dye_updates "
                "WHERE receipt_id = %s AND id <> %s AND status <> 'cancelled' "
                "ORDER BY id", (receipt_id, doc_id))
    party_rows = cur.fetchall()
    _post_receipt_cost(cur, doc, receipt_id, doc_date, -D(u["added_total"]), rows,
                       label, party_rows=party_rows,
                       party=(u["party_type"], u["party_id"]), allow_negative=True)
    return {"added": money(D(u["added_total"]))}


def updates(limit=100):
    return db.query(
        "SELECT u.id, u.sys_no, u.doc_date, r.sys_no AS receipt_no, d.name AS dyehouse, "
        "u.added_total, u.notes, u.status, count(i.id) AS items "
        "FROM dye_updates u JOIN dye_receipts r ON r.id = u.receipt_id "
        "JOIN dyehouses d ON d.id = r.dyehouse_id "
        "LEFT JOIN dye_update_items i ON i.doc_id = u.id "
        "GROUP BY u.id, r.sys_no, d.name ORDER BY u.id DESC LIMIT %s", (limit,))


def update_items(doc_id):
    return db.query(
        "SELECT id, kind, amount, kilos FROM dye_update_items WHERE doc_id = %s "
        "ORDER BY id", (doc_id,))


# ================= 36: تحديث بيانات لوط =================
def lots_for_edit(search="", limit=300):
    sql = ("SELECT l.id, l.lot_no, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, l.color_id, "
           "l.notes, l.internal_desc, l.stage, l.status FROM lots l "
           "JOIN products p ON p.id = l.product_id "
           "LEFT JOIN colors c ON c.id = l.color_id WHERE l.status = 'active'")
    args = []
    if search:
        sql += " AND l.lot_no ILIKE %s"
        args.append(f"%{search.strip()}%")
    sql += " ORDER BY l.lot_no LIMIT %s"
    args.append(limit)
    return db.query(sql, tuple(args))


def update_lot(lot_id, color_id, notes, internal_desc):
    perm.require("lot_edit", "edit")
    if not lot_id:
        raise BusinessError("اختار اللوط.")
    with db.transaction() as cur:
        cur.execute("SELECT * FROM lots WHERE id = %s FOR UPDATE", (lot_id,))
        lot = cur.fetchone()
        if lot is None:
            raise BusinessError("اللوط مش موجود.")
        color_name = _color_name(cur, lot["color_id"])
        new_color = color_id or None
        if new_color and lot["stage"] == "raw" and not lot["received"]:
            raise BusinessError(
                f"اللوط {lot['lot_no']} لسه خام عند المصبغة — لونه بيتحدد في "
                "استلام المصبغة، مش من هنا.")
        changes = []
        if (lot["color_id"] or None) != new_color:
            changes.append(f"اللون: {color_name} → {_color_name(cur, new_color)}")
        if (lot["notes"] or "") != (notes or ""):
            changes.append(f"الملاحظات: «{lot['notes'] or ''}» → «{notes or ''}»")
        if (lot["internal_desc"] or "") != (internal_desc or ""):
            changes.append(f"الوصف الداخلي: «{lot['internal_desc'] or ''}» → "
                           f"«{internal_desc or ''}»")
        if not changes:
            raise BusinessError("مفيش أي تغيير في بيانات اللوط.")
        cur.execute("UPDATE lots SET color_id = %s, notes = %s, internal_desc = %s "
                    "WHERE id = %s",
                    (new_color, notes or "", internal_desc or "", lot_id))
        audit.record(cur, "update", "lots", lot_id, lot["lot_no"], " | ".join(changes))
    return {"lot_no": lot["lot_no"], "changes": changes}


def _color_name(cur, color_id):
    if not color_id:
        return "—"
    cur.execute("SELECT name FROM colors WHERE id = %s", (color_id,))
    row = cur.fetchone()
    return row["name"] if row else "—"
