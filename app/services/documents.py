"""التعديل والإلغاء: مفيش حذف فعلي لأي مستند مرحّل.

• الإلغاء: المستند الأصلي بيفضل ظاهر بحالة «ملغي» مع السبب، وأثره على المخزون
  بيتعكس بحركات عكسية في الدفتر (append-only)، وبنسجل في سجل التدقيق.
• التعديل: بنحفظ نسخة المستند القديمة، وبنعكس أثرها، وبنرحّل الجديدة، في
  transaction واحدة. لو التعديل هيكسر مستندات لاحقة (الرصيد هيبقى أقل من صفر)
  بيترفض برسالة عربية واضحة.
• التحويلات بتغيّر خصائص اللوط نفسه (المخزن أو المصبغة)، فإلغاؤها بيرجّع الحركة
  للوط المصدر، وبيرفض لو الرصيد في الوجهة مش كافي (البضاعة اتحركت من هناك).
"""

from decimal import Decimal

from app import db
from app.errors import BusinessError, DocumentLocked, NotFound
from app.money import D, money, qty
from app.repos import docs as docs_repo, sales as sales_repo
from app.services.concurrency import friendly_concurrency
from app.services import audit, entries, perm, sales as sales_svc, stock

# أنواع الحركات اللي بيعكسها كل مستند
LEDGER_TYPES = {
    "purchases": ("purchase_ready",),
    "sales_invoices": ("sale",),
    "returns_customer": ("return_customer",),
    "returns_supplier": ("return_supplier_ready",),
    "dye_receipts": ("dye_receipt",),
    # سندات القبض والصرف مالهاش أثر على المخزون — القيد بس اللي بيتعكس
    "receipts": (),
    "payments": (),
}

# المستند بيرجع لأنھي شاشة (لصلاحية الإلغاء)
DOC_SCREENS = {
    "purchases": ("po_ready", "po_raw"),
    "sales_invoices": ("sales_invoice",),
    "returns_customer": ("ret_customer",),
    "returns_supplier": ("ret_supplier_ready", "ret_supplier_raw"),
    "dye_receipts": ("dye_receipt",),
    "receipts": ("receipts",),
    "payments": ("payments",),
    "transfers": ("transfer_wh",),
    "dye_transfers": ("transfer_dye",),
    "adjustments": ("stock_adjustment",),
    "revaluations": ("stock_revaluation",),
    "samples": ("samples",),
    "opening": ("opening",),
    "dye_updates": ("dye_update",),
    "cost_corrections": ("stock_revaluation",),
    "expenses": ("expenses",),
    "partner_withdrawals": ("partner_withdrawals",),
}


# كل جدول مستند بيمس لوط: (المفتاح، جدول السطور، أعمدة اللوط)
LOT_DOCS = (
    ("purchases", "purchase_lines", ("lot_id",)),
    ("dye_receipts", "dye_receipt_lines", ("lot_id",)),
    ("sales_invoices", "sales_invoice_lines", ("lot_id",)),
    ("returns_supplier", "return_supplier_lines", ("lot_id",)),
    ("returns_customer", "return_customer_lines", ("lot_id",)),
    ("transfers", "transfer_lines", ("lot_id", "new_lot_id")),
    ("dye_transfers", "dye_transfer_lines", ("lot_id",)),
    ("samples", "sample_lines", ("lot_id",)),
    ("adjustments", "adjustment_lines", ("lot_id",)),
    ("revaluations", "revaluation_lines", ("lot_id",)),
    ("opening", "opening_lines", ("lot_id",)),
    ("cost_corrections", "cost_correction_lines", ("lot_id",)),
)

DOC_TABLE = {"opening": "opening_docs"}


def _doc_lot_ids(cur, table, doc_id):
    """اللوطات اللي المستند ده لمسها."""
    lots = set()
    for key, line_tbl, cols in LOT_DOCS:
        if key != table:
            continue
        for col in cols:
            cur.execute("SELECT DISTINCT %s AS lot_id FROM %s WHERE doc_id = %%s"
                        % (col, line_tbl), (doc_id,))
            lots.update(r["lot_id"] for r in cur.fetchall() if r["lot_id"])
    if table == "dye_updates":
        cur.execute("SELECT DISTINCT l.lot_id FROM dye_receipt_lines l "
                    "JOIN dye_updates u ON u.receipt_id = l.doc_id WHERE u.id = %s",
                    (doc_id,))
        lots.update(r["lot_id"] for r in cur.fetchall() if r["lot_id"])
    return lots


def _lot_tree(cur, lot_ids):
    """اللوط نفسه + أصله + كل اللوطات الفرعية المتفرعة منه."""
    if not lot_ids:
        return []
    cur.execute(
        "WITH RECURSIVE up AS ("
        "  SELECT id, parent_lot_id FROM lots WHERE id = ANY(%s)"
        "  UNION"
        "  SELECT l.id, l.parent_lot_id FROM lots l JOIN up ON l.id = up.parent_lot_id"
        "), root AS (SELECT id FROM up WHERE parent_lot_id IS NULL),"
        "down AS ("
        "  SELECT id FROM root"
        "  UNION"
        "  SELECT l.id FROM lots l JOIN down d ON l.parent_lot_id = d.id"
        ") SELECT id FROM down", (list(lot_ids),))
    return [r["id"] for r in cur.fetchall()]


# المستندات اللي بتحدد تكلفة اللوط أو بتغيّرها — أي مستند بعدها اتحسب
# بتكلفتها، فلازم يتلغي الأول.
COST_CHANGING = ("purchases", "dye_receipts", "revaluations", "dye_updates",
                 "opening", "cost_corrections")


def _moved_part_tree(cur, doc_id):
    """الأجزاء اللي التحويل ده عملها وفروعها (من غير اللوط الأصلي وإخواتها)."""
    cur.execute("WITH RECURSIVE down(id) AS ("
                "  SELECT new_lot_id FROM transfer_lines "
                "  WHERE doc_id = %s AND new_lot_id <> lot_id"
                "  UNION SELECT l.id FROM lots l JOIN down d ON l.parent_lot_id = d.id"
                ") SELECT id FROM down", (doc_id,))
    return [r["id"] for r in cur.fetchall()]


def _later_live_doc(cur, table, doc_id, head):
    """أول مستند ساري اتعمل بعد المستند ده ومعتمد عليه فعلاً.

    القاعدة (مراجعة 26 ديسمبر، بعد التضييق): المستند ما يتلغيش لو اللي بعده
    معتمد عليه — إما لأنه غيّر تكلفة اللوط بعد ما اتحسبت، أو لأن الكمية اللي
    المستند دخلها اتصرفت بعده (وده بيمسكه فحص الرصيد السالب). البيع والمرتجع
    والعينة لوحدهم ما بيمنعوش إلغاء مستند تاني على نفس اللوط، لأنهم ما
    بيغيّروش تكلفة اللوط.
    """
    if table == "transfers":
        # التحويل بيمس الجزء اللي عمله بس — مستند على جزء شقيق ما بيمنعوش
        tree = _moved_part_tree(cur, doc_id)
    else:
        tree = _lot_tree(cur, _doc_lot_ids(cur, table, doc_id))
    if not tree:
        return None
    only_cost = table not in COST_CHANGING
    branches = []
    for key, line_tbl, cols in LOT_DOCS:
        # مرتجع الخام ملوش حركة مخزن، فلازم يمنع إلغاء تحويل المصابغ صراحةً
        consumed = table == "dye_transfers" and key == "returns_supplier"
        if only_cost and key not in COST_CHANGING and not consumed:
            continue
        tbl = DOC_TABLE.get(key, key)
        self_filter = "AND NOT (h.id = %(doc_id)s) " if key == table else ""
        for col in cols:
            branches.append(
                "SELECT '{key}' AS tbl, h.id, h.sys_no, h.doc_date, h.created_at "
                "FROM {tbl} h JOIN {line_tbl} l ON l.doc_id = h.id "
                "WHERE l.{col} = ANY(%(tree)s) AND h.status <> 'cancelled' {sf}"
                "AND (h.created_at, h.id) > (%(ts)s, %(doc_id)s)"
                .format(key=key, tbl=tbl, line_tbl=line_tbl, col=col, sf=self_filter))
    branches.append(
        "SELECT 'dye_updates' AS tbl, h.id, h.sys_no, h.doc_date, h.created_at "
        "FROM dye_updates h JOIN dye_receipt_lines l ON l.doc_id = h.receipt_id "
        "WHERE l.lot_id = ANY(%(tree)s) AND h.status <> 'cancelled' "
        "AND (h.created_at, h.id) > (%(ts)s, %(doc_id)s)")
    sql = ("SELECT tbl, id, sys_no, doc_date FROM (" + " UNION ALL ".join(branches)
           + ") x ORDER BY created_at, id LIMIT 1")
    cur.execute(sql, {"tree": tree, "ts": head["created_at"], "doc_id": doc_id})
    return cur.fetchone()


def _later_doc_on_moved_part(cur, doc_id, head):
    """أول مستند ساري على جزء اتعمل بالتحويل ده: الجزء مالوش وجود من غيره.

    إلغاء التحويل بيلغي اللوط الفرعي، فأي مستند عليه (تسوية، بيع، مرتجع، عينة)
    لازم يتلغي الأول، وإلا كميته بتختفي من المخزون.
    """
    # الأجزاء المحوّلة وفروعها بس — من غير اللوط الأصلي ومستنداته
    tree = _moved_part_tree(cur, doc_id)
    # تحويل اللوط كله: اللوط نفسه اتنقل، فأي مستند لاحق عليه معتمد على التحويل
    cur.execute("SELECT lot_id FROM transfer_lines "
                "WHERE doc_id = %s AND new_lot_id = lot_id", (doc_id,))
    tree += [r["lot_id"] for r in cur.fetchall()]
    if not tree:
        return None
    branches = []
    for key, line_tbl, cols in LOT_DOCS:
        if key == "transfers":
            column_list = ("lot_id",)
        else:
            column_list = cols
        for col in column_list:
            branches.append(
                "SELECT '{key}' AS tbl, h.id, h.sys_no, h.doc_date, h.created_at "
                "FROM {tbl} h JOIN {line_tbl} l ON l.doc_id = h.id "
                "WHERE l.{col} = ANY(%(tree)s) AND h.status <> 'cancelled'"
                .format(key=key, tbl=DOC_TABLE.get(key, key), line_tbl=line_tbl, col=col))
    cur.execute("SELECT tbl, id, sys_no, doc_date FROM (" + " UNION ALL ".join(branches)
                + ") x WHERE (created_at, id) > (%(ts)s, %(doc_id)s) "
                "ORDER BY created_at, id LIMIT 1",
                {"tree": tree, "ts": head["created_at"], "doc_id": doc_id})
    return cur.fetchone()


def _refuse_if_later(cur, table, doc_id, head):
    blocker = _later_live_doc(cur, table, doc_id, head)
    if not blocker and table == "transfers":
        blocker = _later_doc_on_moved_part(cur, doc_id, head)
    if blocker:
        raise BusinessError(
            f"مينفعش تلغي المستند: عليه مستند ساري بعده على نفس اللوط — "
            f"{docs_repo.label(blocker['tbl'])} رقم {blocker['sys_no']} "
            f"بتاريخ {blocker['doc_date']}. الغيه الأول، وبعدها ارجع الغِ "
            "المستند ده.")


def _require_any(table, action):
    """صلاحية على أي شاشة من شاشات المستند (أمر شراء جاهز أو خام مثلاً)."""
    from app.services import context
    user = context.current_user()
    if user is None:
        return
    keys = DOC_SCREENS.get(table, (table,))
    if any(user.can(k, action) for k in keys):
        return
    perm.require(keys[0], action)


def can(table, action):
    """هل المستخدم الحالي له الحق ده على نوع المستند؟

    مكان واحد بس بيسأل الصلاحيات لكل الشاشات اللي بتعرض المستند (أمر شراء جاهز
    أو خام، فاتورة بيع، مرتجع...)، فالواجهة ما بتقررش لوحدها. الحق نفسه هو
    حق الشاشة (استفسار/إضافة/تعديل/إلغاء) — مفيش حق مستعار من شاشة تانية.
    """
    from app.services import context
    user = context.current_user()
    if user is None:
        return True
    keys = DOC_SCREENS.get(table, (table,))
    return any(user.can(k, action) for k in keys)


def _doc_types(table):
    if table not in LEDGER_TYPES:
        raise NotFound("نوع المستند غير معروف.")
    return LEDGER_TYPES[table]


def _rows(cur, table, doc_id):
    """صافي حركة المستند على المخزون لكل (لوط، مخزن).

    الحركات العكسية القديمة بتتحسب مع الأصل، فالتعديل المتكرر بيعكس الصافي اللي
    لسه عمال على المخزن — مش كل حركة اتعملت قبل كده.
    """
    types = list(_doc_types(table)) + [f"{table}_reverse"]
    cur.execute(
        "SELECT lot_id, warehouse_id, SUM(kilos) AS kilos, "
        "SUM(count_tops) AS count_tops FROM stock_ledger "
        "WHERE doc_id = %s AND doc_type = ANY(%s) "
        "GROUP BY lot_id, warehouse_id "
        "HAVING SUM(kilos) <> 0 OR SUM(count_tops) <> 0 "
        "ORDER BY lot_id, warehouse_id", (doc_id, types))
    return cur.fetchall()


def _balance_map(cur, rows):
    seen = {}
    for r in rows:
        key = (r["lot_id"], r["warehouse_id"])
        if key in seen:
            continue
        cur.execute("SELECT kilos FROM stock_balances WHERE lot_id = %s AND warehouse_id = %s",
                    key)
        row = cur.fetchone()
        seen[key] = D(row["kilos"]) if row else Decimal("0")
    return seen


def _reverse(cur, table, doc_id, reason, doc_date=None):
    """يعكس أثر المستند على المخزون، وبيرفض لو هيكسر مستندات لاحقة."""
    rows = _rows(cur, table, doc_id)
    if not rows:
        return 0
    before = _balance_map(cur, rows)
    for r in rows:
        stock.post(cur, f"{table}_reverse", doc_id, r["lot_id"], r["warehouse_id"],
                   -D(r["kilos"]), -int(r["count_tops"]),
                   note=f"عكس أثر مستند: {reason}"[:200], doc_date=doc_date)
    for (lot_id, warehouse_id), old in before.items():
        cur.execute("SELECT b.kilos, l.lot_no FROM stock_balances b "
                    "JOIN lots l ON l.id = b.lot_id "
                    "WHERE b.lot_id = %s AND b.warehouse_id = %s", (lot_id, warehouse_id))
        now = cur.fetchone()
        new_k = D(now["kilos"]) if now else Decimal("0")
        if new_k < 0 and old >= 0:
            raise DocumentLocked(
                f"مينفعش نعمل الحركة دي: رصيد اللوط {now['lot_no']} هيبقى سالب "
                f"({qty(new_k)} كيلو) بعد العكس. فيه مستندات لاحقة اتعملت على اللوط ده، "
                "الغِها أو عدّلها الأول.")
    return len(rows)


def _refuse_if_returned(cur, doc_id):
    """فاتورة عليها مرتجع مرحّل ما تتلغيش ولا تتعدل: المرتجع مربوط بسطرها."""
    cur.execute(
        "SELECT r.sys_no FROM return_customer_lines l "
        "JOIN returns_customer r ON r.id = l.doc_id "
        "JOIN sales_invoice_lines s ON s.id = l.sale_line_id "
        "WHERE s.doc_id = %s AND r.status = 'posted' LIMIT 1", (doc_id,))
    row = cur.fetchone()
    if row:
        raise BusinessError(
            f"على الفاتورة دي مرتجع مرحّل (مرتجع {row['sys_no']}) — الغِ المرتجع الأول، "
            "لأن سطور المرتجع مربوطة بسطور الفاتورة.")


def _check_dye_receipt_cancel(cur, doc_id):
    """إلغاء إذن الاستلام ممكن بس لو اللوط ما اتحركش بعده."""
    cur.execute(
        "SELECT l.lot_id, lt.lot_no, "
        "  (SELECT count(*) FROM stock_ledger s WHERE s.lot_id = l.lot_id "
        "     AND s.doc_type NOT IN ('dye_receipt', 'dye_receipts_reverse')) AS moved, "
        "  (SELECT count(*) FROM dye_updates u WHERE u.receipt_id = l.doc_id) AS adds "
        "FROM dye_receipt_lines l JOIN lots lt ON lt.id = l.lot_id "
        "WHERE l.doc_id = %s ORDER BY l.id", (doc_id,))
    for r in cur.fetchall():
        if int(r["moved"] or 0) > 0:
            raise BusinessError(
                f"اللوط {r['lot_no']} اتحرك بعد الاستلام (بيع أو تحويل أو تسوية) — "
                "إذن الاستلام ما ينفعش يتلغي بعد كده.")
        if int(r["adds"] or 0) > 0:
            raise BusinessError(
                "فيه تكاليف مضافة على إذن الاستلام — إلغاء الإذن مش ممكن بعد الإضافات.")


def _restore_raw_kilos(cur, doc_id):
    """مرتجع المورد الخام بينقص كيلو اللوط؛ الإلغاء بيرجّعهم تاني."""
    cur.execute(
        "SELECT l.lot_id, l.kilos, l.count_tops FROM return_supplier_lines l "
        "JOIN returns_supplier r ON r.id = l.doc_id "
        "WHERE l.doc_id = %s AND r.kind = 'raw'", (doc_id,))
    for r in cur.fetchall():
        cur.execute("UPDATE lots SET kilos = kilos + %s, count_tops = count_tops + %s "
                    "WHERE id = %s", (D(r["kilos"]), int(r["count_tops"]), r["lot_id"]))


def _restore_dye_lots(cur, doc_id):
    """بيرجّع اللوط لحالته قبل الاستلام: خام عند المصبغة بتكلفة الشراء."""
    cur.execute(
        "SELECT l.lot_id, l.sent_kilos, l.sent_count, l.raw_price, l.remainder_lot_id, "
        "lt.dyehouse_id FROM dye_receipt_lines l JOIN lots lt ON lt.id = l.lot_id "
        "WHERE l.doc_id = %s ORDER BY l.id", (doc_id,))
    for r in cur.fetchall():
        if r["remainder_lot_id"]:
            cur.execute("UPDATE lots SET status = 'void', kilos = 0, count_tops = 0 "
                        "WHERE id = %s", (r["remainder_lot_id"],))
        # تكلفة الإذن غير المسعّر ما بتتسجلش على السطر (raw_price = NULL)، واللوط
        # بيفضل بتكلفة الشراء اللي اتحددت بعد كده. إرجاع التكلفة لـNULL بيمسح
        # قيمة الخام من التقارير والحساب 1310 بيفضل فيه — فبنحتفظ بالتكلفة
        # الحالية لو مفيش تكلفة محفوظة على السطر.
        cur.execute(
            "UPDATE lots SET stage = 'raw', received = FALSE, warehouse_id = NULL, "
            "kilos = %s, count_tops = %s, cost_per_kg = COALESCE(%s, cost_per_kg), "
            "color_id = NULL WHERE id = %s",
            (D(r["sent_kilos"]), int(r["sent_count"]),
             D(r["raw_price"]) if r["raw_price"] is not None else None, r["lot_id"]))


def _reval_uplift(cur, doc_id, doc_date, label):
    """فرق التقييم للبضاعة اللي رجعت للمخزن بعد إلغاء/تعديل فاتورة.

    البضاعة بترجع بتكلفة اللوط الحالية، لكن قيد التكلفة اللي بيتعكس هو
    التكلفة اللي اتقيدت وقت البيع. لو اللوط اتقيّم في الوقت اللي بينهم،
    الفرق بيفضل عايم في 1300 — فبنسجله على حساب فروق إعادة التقييم 5160.
    """
    from app.services import accounting as acc
    from app.services.revaluation import ACCT_REVALUATION
    cur.execute("SELECT l.lot_id, l.kilos, l.cost_per_kg, "
                "lt.cost_per_kg AS now_cost, lt.lot_no "
                "FROM sales_invoice_lines l JOIN lots lt ON lt.id = l.lot_id "
                "WHERE l.doc_id = %s", (doc_id,))
    total = Decimal("0")
    for r in cur.fetchall():
        now = D(r["now_cost"] or 0)
        old = D(r["cost_per_kg"] or 0)
        if now != old:
            total += money(D(r["kilos"]) * (now - old))
    if total == 0:
        return Decimal("0")
    inv = acc.account(acc.INVENTORY)["id"]
    rev = acc.account(ACCT_REVALUATION)["id"]
    value = total if total > 0 else -total
    if total > 0:
        entry = [(inv, value, 0, "فرق تقييم بضاعة رجعت"),
                 (rev, 0, value, "فرق إعادة تقييم")]
    else:
        entry = [(rev, value, 0, "فرق إعادة تقييم"),
                 (inv, 0, value, "فرق تقييم بضاعة رجعت")]
    acc.post_entry(cur, doc_date, f"فرق تقييم بضاعة رجعت {label}", entry,
                   source_type="sales_invoices", source_id=doc_id)
    return total


# المستندات اللي مالهاش قيد خاص بيها في LEDGER_TYPES لكن ليها أثر بيتعكس.
# entry: نوع القيد في دفتر اليومية (None = مفيش قيد)
# stock: أنواع حركات المخزن اللي المستند عملها (فاضية = مفيش مخزون)
EXTRA_SOURCES = {
    "expenses": {"entry": "expenses", "stock": ()},
    "partner_withdrawals": {"entry": "partner_withdrawals", "stock": ()},
    "adjustments": {"entry": "adjustments", "stock": ("adjustment",)},
    "samples": {"entry": "samples", "stock": ("sample",)},
    "revaluations": {"entry": "revaluations", "stock": ()},
    "opening": {"entry": "opening", "stock": ("opening",)},
    "transfers": {"entry": None, "stock": ("transfer_out", "transfer_in")},
    "dye_transfers": {"entry": None, "stock": ()},
    "dye_updates": {"entry": None, "stock": ()},
    "cost_corrections": {"entry": "cost_corrections", "stock": ()},
}

SHORT_STOCK = (
    "مينفعش يتلغي: رصيد اللوط {lot} هيبقى سالب ({kilos} كيلو) — البضاعة اتحركت "
    "من المخزن اللي استلمها. رجّعها الأول، أو الغِ المستند اللي بعديه.")


def _reverse_stock(cur, doc_types, reverse_type, doc_id, doc_date, note, short_msg=None):
    """حركات مخزن عكسية لنفس المستند، وبيترفض لو هتخلي رصيد أي لوط سالب."""
    cur.execute(
        "SELECT lot_id, warehouse_id, SUM(kilos) AS kilos, "
        "SUM(count_tops) AS count_tops FROM stock_ledger "
        "WHERE doc_id = %s AND doc_type = ANY(%s) "
        "GROUP BY lot_id, warehouse_id "
        "HAVING SUM(kilos) <> 0 OR SUM(count_tops) <> 0", (doc_id, list(doc_types)))
    rows = cur.fetchall()
    if not rows:
        return 0
    before = _balance_map(cur, rows)
    for r in rows:
        stock.post(cur, reverse_type, doc_id, r["lot_id"], r["warehouse_id"],
                   -D(r["kilos"]), -int(r["count_tops"]),
                   note=note[:200], doc_date=doc_date)
    for (lot_id, warehouse_id), old in before.items():
        cur.execute("SELECT b.kilos, l.lot_no FROM stock_balances b "
                    "JOIN lots l ON l.id = b.lot_id "
                    "WHERE b.lot_id = %s AND b.warehouse_id = %s", (lot_id, warehouse_id))
        now = cur.fetchone()
        new_k = D(now["kilos"]) if now else Decimal("0")
        if new_k < 0 and old >= 0:
            msg = short_msg or SHORT_STOCK
            raise DocumentLocked(msg.format(lot=now["lot_no"], kilos=qty(new_k)))
    return len(rows)


def _untransfer(cur, doc_id):
    """تحويل المخازن: اللوط اللي اتنقل كله بيرجع لمخزنه، واللوط الفرعي بيتلغي."""
    cur.execute(
        "SELECT l.lot_id, l.new_lot_id, l.kilos, l.count_tops, "
        "t.from_warehouse_id, t.to_warehouse_id "
        "FROM transfer_lines l JOIN transfers t ON t.id = l.doc_id "
        "WHERE l.doc_id = %s ORDER BY l.id", (doc_id,))
    for r in cur.fetchall():
        if r["new_lot_id"] == r["lot_id"]:
            cur.execute("UPDATE lots SET warehouse_id = %s WHERE id = %s",
                        (r["from_warehouse_id"], r["lot_id"]))
        else:
            # اللوط الفرعي اللي اتعمل في التحويل بيتشال من الرصيد
            cur.execute("UPDATE lots SET status = 'void', kilos = 0, count_tops = 0 "
                        "WHERE id = %s", (r["new_lot_id"],))


def _transfer_merge_value(cur, doc_id, doc_date):
    """إلغاء تحويل مخازن بيرجّع اللوط الفرعي جوه الأصل.

    لو الأصل اتغيّرت تكلفته بعد التحويل (إعادة تقييم)، الكيلو الراجع بياخد تكلفة
    الأصل، فيبقى في الدفاتر أغلى من اللي اتحرك بيه. الفرق بيتسجل على 1300 مقابل
    حساب فروق إعادة التقييم، وإلا الحساب يفضل أقل من قيمة المخزون في التقارير.
    """
    from app.services import accounting as acc
    from app.services.revaluation import ACCT_REVALUATION
    cur.execute(
        "SELECT l.kilos, lt.cost_per_kg AS sub_cost, parent.cost_per_kg AS parent_cost "
        "FROM transfer_lines l JOIN lots lt ON lt.id = l.new_lot_id "
        "JOIN lots parent ON parent.id = l.lot_id "
        "WHERE l.doc_id = %s AND l.new_lot_id <> l.lot_id", (doc_id,))
    total = D(0)
    for r in cur.fetchall():
        if r["sub_cost"] is None or r["parent_cost"] is None:
            continue
        total += money(D(r["kilos"]) * (D(r["parent_cost"]) - D(r["sub_cost"])))
    if total == 0:
        return
    inv = acc.account(acc.INVENTORY)["id"]
    rev = acc.account(ACCT_REVALUATION)["id"]
    value = total if total > 0 else -total
    if total > 0:
        entry = [(inv, value, 0, "فرق تقييم كيلو راجع من تحويل ملغي"),
                 (rev, 0, value, "فرق إعادة تقييم")]
    else:
        entry = [(rev, value, 0, "فرق إعادة تقييم"),
                 (inv, 0, value, "فرق تقييم كيلو راجع من تحويل ملغي")]
    acc.post_entry(cur, doc_date, "إلغاء تحويل — فرق تقييم الكيلو الراجع", entry,
                   source_type="transfers_merge", source_id=doc_id)


def _undye_transfer(cur, doc_id):
    """تحويل المصابغ: اللوط بيرجع للمصبغة اللي منه، والجزء المحوّل بيرجع لأصله."""
    cur.execute(
        "SELECT l.lot_id, l.kilos, l.count_tops, l.parent_lot_id, "
        "t.from_dyehouse_id, t.to_dyehouse_id, lt.dyehouse_id AS now_dh, "
        "lt.received FROM dye_transfer_lines l "
        "JOIN dye_transfers t ON t.id = l.doc_id JOIN lots lt ON lt.id = l.lot_id "
        "WHERE l.doc_id = %s ORDER BY l.id", (doc_id,))
    for r in cur.fetchall():
        if r["parent_lot_id"]:
            cur.execute("SELECT 1 FROM dye_receipt_lines WHERE lot_id = %s LIMIT 1",
                        (r["lot_id"],))
            if cur.fetchone() or r["received"]:
                raise BusinessError(
                    "الجزء اللي اتحول اتستلم في المصبغة بعد كده — الغِ إذن "
                    "الاستلام الأول، وبعدها الغِ التحويل.")
            cur.execute("UPDATE lots SET status = 'void', kilos = 0, count_tops = 0 "
                        "WHERE id = %s", (r["lot_id"],))
            cur.execute("UPDATE lots SET kilos = kilos + %s, count_tops = count_tops + %s "
                        "WHERE id = %s",
                        (D(r["kilos"]), int(r["count_tops"]), r["parent_lot_id"]))
        else:
            cur.execute("SELECT kilos, count_tops FROM lots WHERE id = %s",
                        (r["lot_id"],))
            now = cur.fetchone()
            if now and (D(now["kilos"]) != D(r["kilos"])
                        or int(now["count_tops"]) != int(r["count_tops"])):
                raise BusinessError(
                    "الكمية اللي اتحولت اتصرفت بعد كده (مرتجع أو استلام أو تحويل "
                    "تاني) — الغي الحركة اللي بعدها الأول، وبعدها الغِ التحويل.")
            if r["received"] or r["now_dh"] != r["to_dyehouse_id"]:
                raise BusinessError(
                    "اللوط اتحرك من المصبغة اللي اتحول إليها بعد كده (استلام أو "
                    "تحويل تاني) — الغِ الحركة الأخيرة الأول، وبعدها الغِ التحويل.")
            cur.execute("UPDATE lots SET dyehouse_id = %s WHERE id = %s",
                        (r["from_dyehouse_id"], r["lot_id"]))


def _restore_revaluation(cur, doc_id):
    """إعادة التقييم: تكلفة اللوط بترجع زي ما كانت قبل المستند."""
    cur.execute("SELECT lot_id, old_cost FROM revaluation_lines WHERE doc_id = %s",
                (doc_id,))
    for r in cur.fetchall():
        cur.execute("UPDATE lots SET cost_per_kg = %s WHERE id = %s",
                    (r["old_cost"], r["lot_id"]))


def _void_opening_lots(cur, doc_id):
    """الرصيد الافتتاحي: اللوطات اللي اتفتحت بيه بتتلغي لو ما اتحركتش."""
    cur.execute("SELECT lot_id FROM opening_lines WHERE doc_id = %s "
                "AND lot_id IS NOT NULL", (doc_id,))
    for r in cur.fetchall():
        cur.execute("SELECT lot_no FROM lots WHERE id = %s", (r["lot_id"],))
        lot = cur.fetchone()
        cur.execute(
            "SELECT 1 FROM stock_ledger WHERE lot_id = %s "
            "AND doc_type NOT IN ('opening', 'opening_reverse') LIMIT 1",
            (r["lot_id"],))
        moved = cur.fetchone()
        if not moved:
            cur.execute("SELECT 1 FROM dye_receipt_lines WHERE lot_id = %s LIMIT 1",
                        (r["lot_id"],))
            moved = cur.fetchone()
        if moved:
            raise BusinessError(
                f"اللوط {lot['lot_no']} اتحرك بعد الرصيد الافتتاحي (بيع أو صباغة "
                "أو تحويل) — ما ينفعش الرصيد يتلغي بعد كده.")
        cur.execute("UPDATE lots SET status = 'void', kilos = 0, count_tops = 0 "
                    "WHERE id = %s", (r["lot_id"],))


def _check_extra_deps(cur, table, doc_id, head):
    """الاعتماديات اللي بتمنع الإلغاء لكل نوع."""
    if table == "transfers":
        # إلغاء التحويل بيرجّع الكيلو جوه الأصل بتكلفة الأصل الحالية. لو الأصل
        # اتقيّم بعد التحويل، إعادة التقييم بقت معتمدة على حالة ما بعد التحويل
        # وما ينفعش تتلغي بعد إلغائه — فالترتيب الصح: إعادة التقييم الأول.
        cur.execute(
            "SELECT r.id, r.sys_no, lt.lot_no FROM revaluations r "
            "JOIN revaluation_lines rl ON rl.doc_id = r.id "
            "JOIN lots lt ON lt.id = rl.lot_id "
            "WHERE r.status = 'posted' "
            "AND rl.lot_id IN (SELECT lot_id FROM transfer_lines WHERE doc_id = %s) "
            "AND r.created_at > %s ORDER BY r.id LIMIT 1",
            (doc_id, head["created_at"]))
        r = cur.fetchone()
        if r:
            raise BusinessError(
                f"اللوط {r['lot_no']} اتعملّه إعادة تقييم بعد التحويل "
                f"(مستند {r['sys_no']}) — الغِ إعادة التقييم الأول وبعدها الغِ التحويل.")
    if table == "revaluations":
        cur.execute(
            "SELECT lt.lot_no FROM revaluation_lines l JOIN lots lt ON lt.id = l.lot_id "
            "WHERE l.doc_id = %s AND EXISTS (SELECT 1 FROM stock_ledger s "
            "WHERE s.lot_id = l.lot_id AND s.ts > %s) LIMIT 1",
            (doc_id, head["created_at"]))
        r = cur.fetchone()
        if r:
            raise BusinessError(
                f"اللوط {r['lot_no']} اتحرك بعد إعادة التقييم (بيع أو تحويل أو "
                "تسوية) — الغِ الحركة اللي بعده الأول.")
    return True


def _cancel_extra(table, doc_id, reason, in_open_month=False):
    """إلغاء بعكس للمستندات اللي كانت بترفض «نوع المستند غير معروف».

    نفس قاعدة الفواتير: المستند بيفضل في السجل بحالة ملغي، وأثره بيتعكس في
    نفس تاريخه — إلا لو الشهر مقفول وقرر المدير، فالعكس بيروح للشهر المفتوح.
    """
    from app.services import context
    from app.services import lock as lock_svc
    spec = EXTRA_SOURCES[table]
    with db.transaction() as cur:
        head = docs_repo.header(cur, table, doc_id)
        if head["status"] == "cancelled":
            raise BusinessError("المستند ملغي قبل كده.")
        if in_open_month and lock_svc.is_locked(head["doc_date"]):
            user = context.current_user()
            if user is None or not user.is_admin:
                raise BusinessError(
                    f"المستند {head['doc_date']} جوه شهر مقفول — إلغاؤه صلاحية "
                    "المدير بس، وهو اللي يحوّل القيد العكسي للشهر المفتوح. "
                    "كلّم المدير لو لازم يتلغي.")
            reversal_date = lock_svc.first_open_date()
        else:
            lock_svc.check(head["doc_date"])
            reversal_date = head["doc_date"]
        _refuse_if_later(cur, table, doc_id, head)
        _check_extra_deps(cur, table, doc_id, head)
        if spec["stock"]:
            _reverse_stock(cur, spec["stock"], f"{table}_reverse", doc_id,
                           reversal_date, f"عكس أثر مستند: {reason}",
                           SHORT_STOCK if table == "transfers" else None)
        if table == "transfers":
            _untransfer(cur, doc_id)
            _transfer_merge_value(cur, doc_id, reversal_date)
        elif table == "dye_transfers":
            _undye_transfer(cur, doc_id)
        elif table == "revaluations":
            _restore_revaluation(cur, doc_id)
        elif table == "opening":
            _void_opening_lots(cur, doc_id)
        elif table == "cost_corrections":
            from app.services import cost_correction
            cost_correction.restore_costs(cur, doc_id)
        elif table == "dye_updates":
            from app.services import small_ops
            small_ops.cancel_update_in_tx(cur, doc_id, reversal_date,
                                          f"إلغاء — {reason}")
        if spec["entry"]:
            entries.reverse_for(cur, spec["entry"], doc_id, reversal_date,
                                f"إلغاء — {reason}")
        docs_repo.set_status(cur, table, doc_id, "cancelled", reason, _user_id())
        audit.record(cur, "cancel", table, doc_id, str(head.get("sys_no") or doc_id),
                     f"إلغاء — {reason}")
    return {"doc_id": doc_id, "reversed_on": str(reversal_date)}


def cancel_document(table, doc_id, reason, in_open_month=False):
    """إلغاء مستند: الأصل بيفضل بحالة ملغي، وأثره بيتعكس.

    مستند جوه شهر مقفول ما يتلغيش افتراضيًا. لو الإدارة قررت تلغيه رغم كده،
    in_open_month=True بيحوّل القيود العكسية للشهر المفتوح الأول، فأرقام الشهر
    المقفول اللي اتقدمت للمحاسب أو الضرايب ما بتتغيرش.
    """
    _require_any(table, "cancel")
    reason = (reason or "").strip()
    if not reason:
        raise BusinessError("اكتب سبب الإلغاء.")
    if table in EXTRA_SOURCES:
        return _cancel_extra(table, doc_id, reason, in_open_month)
    _doc_types(table)
    with db.transaction() as cur:
        head = docs_repo.header(cur, table, doc_id)
        if head["status"] == "cancelled":
            raise BusinessError("المستند ملغي قبل كده.")
        from app.services import context
        from app.services import lock as lock_svc
        if in_open_month and lock_svc.is_locked(head["doc_date"]):
            # قرار الإدارة (26 ديسمبر): إلغاء مستند جوه شهر مقفول صلاحية مدير —
            # المستخدم العادي بيترفض برسالة واضحة، والمدير بيحوّل العكس للشهر
            # المفتوح الأول. ده استثناء مُصرّح به، مش السلوك الافتراضي.
            user = context.current_user()
            if user is None or not user.is_admin:
                raise BusinessError(
                    f"المستند {head['doc_date']} جوه شهر مقفول — إلغاؤه صلاحية "
                    "المدير بس، وهو اللي يحوّل القيد العكسي للشهر المفتوح. "
                    "كلّم المدير لو لازم يتلغي.")
            reversal_date = lock_svc.first_open_date()
        else:
            lock_svc.check(head["doc_date"])
            reversal_date = head["doc_date"]
        _refuse_if_later(cur, table, doc_id, head)
        if table == "sales_invoices":
            _refuse_if_returned(cur, doc_id)
        if table == "purchases":
            from app.services import purchases as purchases_svc
            cur.execute("SELECT lot_id, lot_no FROM purchase_lines l "
                        "JOIN lots ON lots.id = l.lot_id WHERE l.doc_id = %s", (doc_id,))
            for row in cur.fetchall():
                if row["lot_id"] and purchases_svc.lot_moved(cur, row["lot_id"], doc_id):
                    raise BusinessError(
                        f"اللوط {row['lot_no']} اتحرك بعد الشراء (بيع أو صباغة أو "
                        "تحويل) — أمر الشراء ما ينفعش يتلغي بعد كده.")
        if table in docs_repo.LINE_TABLES:
            docs_repo.save_version(cur, table, doc_id, head["version"],
                                   docs_repo.snapshot(cur, table, doc_id))
        if table == "dye_receipts":
            _check_dye_receipt_cancel(cur, doc_id)
        _reverse(cur, table, doc_id, f"إلغاء — {reason}", reversal_date)
        entries.reverse_for(cur, table, doc_id, reversal_date, f"إلغاء — {reason}")
        if table == "sales_invoices":
            _reval_uplift(cur, doc_id, reversal_date, f"إلغاء — {reason}")
        if table == "dye_receipts":
            _restore_dye_lots(cur, doc_id)
        if table == "returns_supplier":
            _restore_raw_kilos(cur, doc_id)
        docs_repo.set_status(cur, table, doc_id, "cancelled", reason,
                             _user_id())
        docs_repo.bump_version(cur, table, doc_id)
        if table == "purchases":
            cur.execute("UPDATE lots SET status = 'void' WHERE id IN "
                        "(SELECT lot_id FROM purchase_lines WHERE doc_id = %s)", (doc_id,))
        audit.record(cur, "cancel", table, doc_id, f"{head['sys_no']}/{head['serial']}",
                     f"إلغاء: {reason}")
    return {"doc_id": doc_id, "status": "cancelled"}


@friendly_concurrency
def edit_sales_invoice(doc_id, doc_date, customer_id, sales_rep_id, payment, serial,
                       notes, lines, warehouse_id=None, treasury_id=None, discount=0):
    """تعديل فاتورة بيع: نسخة قديمة محفوظة + عكس الأثر القديم + ترحيل الجديد."""
    _require_any("sales_invoices", "edit")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")
    with db.transaction() as cur:
        # قفل رأس الفاتورة: مرتجع بيتعمل في نفس اللحظة بيقفل الفواتير اللي
        # بيرجع عليها، فالتعديل ما بيعديش قبل ما يشوف المرتجع الجديد.
        cur.execute("SELECT id FROM sales_invoices WHERE id = %s FOR UPDATE", (doc_id,))
        if cur.fetchone() is None:
            raise BusinessError("الفاتورة مش موجودة.")
        head = docs_repo.header(cur, "sales_invoices", doc_id)
        if head["status"] != "posted":
            raise BusinessError("الفاتورة ملغية، مينفعش تتعدل.")
        _refuse_if_returned(cur, doc_id)
        from app.services import lock as lock_svc
        lock_svc.check(doc_date)
        docs_repo.save_version(cur, "sales_invoices", doc_id, head["version"],
                               docs_repo.snapshot(cur, "sales_invoices", doc_id))
        # تكلفة السطور القديمة بتتحفظ قبل الحذف: تعديل الملاحظات بس ما
        # يغيّرش تكلفة اتقيدت يوم البيع.
        cur.execute("SELECT lot_id, cost_per_kg FROM sales_invoice_lines "
                    "WHERE doc_id = %s", (doc_id,))
        old_cost = {}
        for r in cur.fetchall():
            if r["cost_per_kg"] is not None:
                old_cost.setdefault(r["lot_id"], D(r["cost_per_kg"]))
        entries.reverse_for(cur, "sales_invoices", doc_id, head["doc_date"],
                            "تعديل الفاتورة")
        _reverse(cur, "sales_invoices", doc_id, "تعديل الفاتورة", head["doc_date"])
        _reval_uplift(cur, doc_id, head["doc_date"], "تعديل الفاتورة")
        # مرتجع ملغي لسه بيشاور على سطر الفاتورة القديم — نفك الربط قبل مسح السطور
        cur.execute(
            "UPDATE return_customer_lines SET sale_line_id = NULL "
            "WHERE sale_line_id IN (SELECT id FROM sales_invoice_lines WHERE doc_id = %s) "
            "AND doc_id IN (SELECT id FROM returns_customer WHERE status = 'cancelled')",
            (doc_id,))
        sales_repo.delete_lines(cur, doc_id)
        sales_repo.update_header(cur, doc_id, doc_date, customer_id, sales_rep_id,
                                 warehouse_id, payment, serial, notes, treasury_id)
        gross = sales_svc.post_lines(cur, doc_id, lines, warehouse_id, doc_date)
        disc = money(D(discount or 0))
        if disc < 0:
            raise BusinessError("الخصم ما ينفعش يكون سالب.")
        if disc > gross:
            raise BusinessError("الخصم أكبر من إجمالي الفاتورة.")
        total = money(gross - disc)
        sales_svc.check_discount_floor(cur, doc_id, disc, warehouse_id)
        cur.execute("UPDATE sales_invoices SET gross_total = %s, discount = %s "
                    "WHERE id = %s", (gross, disc, doc_id))
        if old_cost:
            for lot_id, cost in old_cost.items():
                cur.execute("UPDATE sales_invoice_lines SET cost_per_kg = %s "
                            "WHERE doc_id = %s AND lot_id = %s",
                            (cost, doc_id, lot_id))
        sales_repo.set_total(cur, doc_id, total)
        entries.sale(cur, doc_id, doc_date, payment, customer_id, total,
                     sales_svc.doc_cost(cur, doc_id), f"{head['sys_no']}/{serial}",
                     treasury_id, gross=gross, discount=disc)
        docs_repo.bump_version(cur, "sales_invoices", doc_id)
        audit.record(cur, "edit", "sales_invoices", doc_id, f"{head['sys_no']}/{serial}",
                     f"تعديل — الإجمالي الجديد {money(total)}")
    return {"doc_id": doc_id, "total": total}


def versions(table, doc_id):
    return docs_repo.versions(table, doc_id)


def _user_id():
    from app.services import context
    return context.user_id()
