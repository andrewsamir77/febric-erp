"""الأرصدة الافتتاحية (§5.3): مخزون جاهز، خام عند المصابغ، أرصدة الأطراف والخزائن.

كل نوع بيتسجل مرة واحدة، وكل نوع بيولّد قيد افتتاحي متوازن، والفرق بيروح على
حساب رأس المال / أرصدة افتتاحية (3100).
"""

from app import db
from app.errors import BusinessError
from app.money import D, money
from app.repos import docs
from app.services.concurrency import friendly_concurrency
from app.services import lock, accounting as acc
from app.services import audit, lock, context, entries, perm, stock

KINDS = {
    "ready_stock": "مخزون جاهز في المخازن",
    "raw_stock": "خام في المخازن",
    "raw_at_dyers": "خام داخل المصابغ",
    "customers": "مديونية العملاء (فلوس لينا)",
    "suppliers": "مستحقات الموردين (فلوس علينا)",
    "dyehouses": "مستحقات المصابغ (فلوس علينا)",
    "treasuries": "أرصدة الخزائن",
    "partners": "أرصدة الشركاء",
}

# نوع الحساب اللي بيتخص بالمدين أو الدائن لكل نوع افتتاحي
PARTY = {"customers": ("customer", "customers", "debit"),
         "suppliers": ("supplier", "suppliers", "credit"),
         "dyehouses": ("dyehouse", "dyehouses", "credit"),
         "partners": ("partner", "partners", "credit")}


def _existing(kind):
    """الرصيد الأساسي الساري للنوع (مش الملغي، ومش إضافة لوط منسي)."""
    rows = db.query("SELECT id, sys_no, doc_date, status FROM opening_docs "
                    "WHERE kind = %s AND NOT is_addition "
                    "ORDER BY (status = 'posted') DESC, id DESC", (kind,))
    return rows[0] if rows else None


def _live(kind, is_addition=False):
    rows = db.query("SELECT id, sys_no, doc_date, status FROM opening_docs "
                    "WHERE kind = %s AND is_addition = %s AND status <> 'cancelled' "
                    "ORDER BY id DESC", (kind, is_addition))
    return rows[0] if rows else None


def additions(kind):
    """مستندات «لوط منسي» السارية للنوع ده."""
    return db.query("SELECT id, sys_no, doc_date, notes FROM opening_docs "
                    "WHERE kind = %s AND is_addition AND status <> 'cancelled' "
                    "ORDER BY id", (kind,))


def existing(kind):
    return _existing(kind)


# قرار العميل (25 ديسمبر): الخام ما يدخلش مخزن خالص — يا إما خام عند المصبغة
# يا إما منتج جاهز في المخزن. «raw_stock» فضل بس لقراءة المستندات القديمة.
REF_EXISTS = {
    "customers": "SELECT 1 FROM customers WHERE id = %s",
    "suppliers": "SELECT 1 FROM suppliers WHERE id = %s",
    "dyehouses": "SELECT 1 FROM dyehouses WHERE id = %s",
    "partners": "SELECT 1 FROM partners WHERE id = %s",
    "treasuries": "SELECT 1 FROM treasuries WHERE id = %s",
}

STOCK_KINDS = ("ready_stock", "raw_at_dyers")
LEGACY_STOCK_KINDS = ("ready_stock", "raw_stock", "raw_at_dyers")


@friendly_concurrency
def save_opening(kind, doc_date, lines, notes=""):
    """تسجيل رصيد افتتاحي لنوع واحد. التعديل بعد كده للأدمن بس وبيتسجل في التدقيق."""
    if kind not in KINDS:
        raise BusinessError("نوع الرصيد الافتتاحي مش معروف.")
    old = _live(kind)
    perm.require("opening", "edit" if old else "add")
    lock.check(doc_date)
    user = context.current_user()
    if old and not getattr(user, "is_admin", False):
        raise BusinessError("الرصيد الافتتاحي للنوع ده اتسجل قبل كده — التعديل للأدمن بس.")
    if old and kind in STOCK_KINDS:
        raise BusinessError(
            "أرصدة المخزون الافتتاحية مالهاش تعديل بعد التسجيل — "
            "سجّل تسوية مخزون بدل التعديل.")
    if not lines:
        raise BusinessError("مفيش سطور.")
    with db.transaction() as cur:
        if old:
            # بنعكس القيد القديم الأول وبعدين بنسجل الجديد (القيود إلحاقية)
            entries.reverse_for(cur, "opening", old["id"], doc_date, "تعديل رصيد افتتاحي")
            cur.execute("DELETE FROM opening_lines WHERE doc_id = %s", (old["id"],))
            doc_id = old["id"]
            cur.execute("UPDATE opening_docs SET doc_date = %s, notes = %s WHERE id = %s",
                        (doc_date, notes or "", doc_id))
            action = "edit"
        else:
            sys_no = docs.next_sys_no(cur, "opening")
            cur.execute(
                "INSERT INTO opening_docs(sys_no, kind, doc_date, notes) "
                "VALUES (%s,%s,%s,%s) RETURNING id",
                (sys_no, kind, doc_date, notes or ""))
            doc_id = cur.fetchone()["id"]
            action = "create"
        total = _save_lines(cur, kind, doc_id, doc_date, lines)
        audit.record(cur, action, "opening", doc_id, KINDS[kind], money(total))
    return {"doc_id": doc_id, "total": total}


def _save_lines(cur, kind, doc_id, doc_date, lines):
    """بيرجع إجمالي الطرف (مدين للعملاء، دائن للموردين/المصابغ/الشركاء)."""
    total = D(0)
    if kind in LEGACY_STOCK_KINDS:
        if kind == "raw_stock":
            raise BusinessError(
                "الخام ما ينفعش يتسجل في مخزن — سجّله «خام داخل المصابغ» "
                "واختار المصبغة اللي هو عندها.")
        for i, ln in enumerate(lines, 1):
            lot_no = str(ln.get("lot_no") or "").strip()
            if not lot_no:
                raise BusinessError(f"سطر {i}: اكتب رقم اللوط.")
            kilos = D(ln.get("kilos") or 0)
            count = int(ln.get("count_tops") or 0)
            cost = D(ln.get("cost_per_kg") or 0)
            if kilos <= 0:
                raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر.")
            if cost < 0:
                raise BusinessError(f"سطر {i}: التكلفة مش ممكن تكون سالبة.")
            cur.execute("SELECT 1 FROM lots WHERE lot_no = %s", (lot_no,))
            if cur.fetchone():
                raise BusinessError(f"سطر {i}: رقم اللوط {lot_no} موجود قبل كده.")
            stage = "ready" if kind == "ready_stock" else "raw"
            warehouse = ln.get("warehouse_id") or None
            dyehouse = ln.get("dyehouse_id") or None
            if kind in ("ready_stock", "raw_stock") and not warehouse:
                raise BusinessError(f"سطر {i}: اختار المخزن.")
            if kind == "raw_at_dyers" and not dyehouse:
                raise BusinessError(f"سطر {i}: اختار المصبغة.")
            cur.execute(
                # خام المصابغ الافتتاحي لسه عند المصبغة: received = FALSE
                # علشان يظهر في شاشة الاستلام ويتحول، مش «مستلم» من الأول.
                "INSERT INTO lots(lot_no, product_id, color_id, stage, supplier_id, "
                "dyehouse_id, warehouse_id, kilos, count_tops, kilos_available, "
                "count_available, cost_per_kg, received) "
                "VALUES (%s,%s,%s,%s,NULL,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                (lot_no, ln.get("product_id"),
                 None if stage == "raw" else (ln.get("color_id") or None), stage,
                 dyehouse, warehouse, kilos, count, kilos, count, cost,
                 kind != "raw_at_dyers"))
            lot_id = cur.fetchone()["id"]
            if kind in ("ready_stock", "raw_stock"):
                stock.post(cur, "opening", doc_id, lot_id, warehouse, kilos, count,
                           doc_line_id=lot_id, doc_date=doc_date)
            # الخام عند المصبغة بيتعرف من اللوط نفسه (stage = raw + dyehouse_id)
            value = kilos * cost
            total += value
            cur.execute(
                "INSERT INTO opening_lines(doc_id, ref_id, lot_id, kilos, count_tops, "
                "cost_per_kg, amount) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (doc_id, lot_id, lot_id, kilos, count, cost, value))
    else:
        for i, ln in enumerate(lines, 1):
            amount = money(ln.get("amount") or 0)
            if amount <= 0:
                raise BusinessError(f"سطر {i}: المبلغ لازم يكون أكبر من صفر.")
            ref = ln.get("ref_id")
            if not ref:
                raise BusinessError(f"سطر {i}: اختار الطرف.")
            # الكود لازم يكون موجود فعلًا: رصيد افتتاحي على كود مش موجود
            # كان بيتسجل ويطلع قيد على حساب طرف وهمي.
            cur.execute(REF_EXISTS[PARTY.get(kind, (None, kind, None))[1]], (ref,))
            if cur.fetchone() is None:
                raise BusinessError(
                    f"سطر {i}: الكود {ref} مش موجود في {KINDS[kind]}.")
            total += amount
            cur.execute(
                "INSERT INTO opening_lines(doc_id, ref_id, amount) VALUES (%s,%s,%s)",
                (doc_id, ref, amount))
    _post_entry(cur, kind, doc_id, doc_date, lines, total)
    return total


def _post_entry(cur, kind, doc_id, doc_date, lines, total):
    """قيد افتتاحي متوازن: الأصول مدين، الخصوم دائن، والفرق على رأس المال 3100."""
    if total <= 0:
        return None
    capital = acc.account(acc.CAPITAL)["id"]
    title = f"رصيد افتتاحي — {KINDS[kind]}"
    if kind in ("ready_stock", "raw_stock"):
        label = "مخزون جاهز افتتاحي" if kind == "ready_stock" else "خام افتتاحي في المخزن"
        return acc.post_entry(cur, doc_date, title, [
            (acc.account(acc.INVENTORY)["id"], total, 0, label),
            (capital, 0, total, "رصيد افتتاحي"),
        ], source_type="opening", source_id=doc_id)
    if kind == "raw_at_dyers":
        return acc.post_entry(cur, doc_date, title, [
            (acc.account(acc.RAW_AT_DYERS)["id"], total, 0, "خام عند المصابغ"),
            (capital, 0, total, "رصيد افتتاحي"),
        ], source_type="opening", source_id=doc_id)
    if kind == "treasuries":
        debit_lines = []
        for ln in lines:
            debit_lines.append((acc.treasury_account(cur, ln["ref_id"]),
                                money(ln["amount"]), 0, "رصيد افتتاحي خزينة"))
        debit_lines.append((capital, 0, total, "رصيد افتتاحي"))
        return acc.post_entry(cur, doc_date, title, debit_lines,
                              source_type="opening", source_id=doc_id)
    party_type = PARTY[kind][0]
    side = PARTY[kind][2]
    lines_out = []
    for ln in lines:
        amount = money(ln["amount"])
        acc_id = acc.party_account(cur, party_type, ln["ref_id"])
        if side == "debit":
            lines_out.append((acc_id, amount, 0, "مديونية افتتاحية"))
        else:
            lines_out.append((acc_id, 0, amount, "مستحق افتتاحي"))
    lines_out.append((capital, 0, total, "رصيد افتتاحي") if side == "debit"
                     else (capital, total, 0, "رصيد افتتاحي"))
    return acc.post_entry(cur, doc_date, title, lines_out,
                          source_type="opening", source_id=doc_id)


def raw_in_warehouses():
    """لوطات خام اتسجلت زمان في مخزن (قبل قرار 25 ديسمبر) ولسه ما اتحولتش لمصبغة."""
    return db.query(
        "SELECT l.id, l.lot_no, l.kilos, l.cost_per_kg, l.warehouse_id, "
        "w.name AS warehouse FROM lots l JOIN warehouses w ON w.id = l.warehouse_id "
        "WHERE l.stage = 'raw' AND l.dyehouse_id IS NULL ORDER BY l.id")


def move_raw_to_dyehouse(dyehouse_id):
    """بينقل خام المخازن القديم لمصبغة مختارة، بنفس أرقام اللوطات وتكلفتها."""
    perm.require("opening", "edit")
    if not dyehouse_id:
        raise BusinessError("اختار المصبغة اللي الخام هيتحول لها.")
    rows = raw_in_warehouses()
    if not rows:
        return {"moved": 0, "dyehouse_id": dyehouse_id}
    with db.transaction() as cur:
        for r in rows:
            cur.execute("SELECT warehouse_id, kilos, count_tops FROM stock_balances "
                        "WHERE lot_id = %s AND kilos <> 0", (r["id"],))
            for b in cur.fetchall():
                stock.post(cur, "raw_move_to_dyer", r["id"], r["id"],
                           b["warehouse_id"], -D(b["kilos"]),
                           -int(b["count_tops"]))
            cur.execute(
                "UPDATE lots SET dyehouse_id = %s, warehouse_id = NULL, "
                "received = FALSE WHERE id = %s", (dyehouse_id, r["id"]))
        audit.record(cur, "update", "lots", None, "خام المخازن",
                     f"تحويل {len(rows)} لوط خام لمصبغة رقم {dyehouse_id}")
    return {"moved": len(rows), "dyehouse_id": dyehouse_id}


def opening_summary():
    """الأنواع المسجلة وإجمالياتها (للعرض في الشاشة)."""
    return db.query(
        "SELECT d.kind, d.sys_no, d.doc_date, d.is_addition, d.status, "
        "COALESCE(SUM(l.amount), 0) AS total, count(l.id) AS rows "
        "FROM opening_docs d LEFT JOIN opening_lines l ON l.doc_id = d.id "
        "GROUP BY d.kind, d.sys_no, d.doc_date, d.is_addition, d.status "
        "ORDER BY d.id")


def opening_lines(kind):
    """سطور الرصيد الأساسي + كل الإضافات السارية (الملغي ما بيظهرش)."""
    return db.query(
        "SELECT l.*, lt.lot_no, d.sys_no, d.doc_date, d.is_addition "
        "FROM opening_lines l JOIN opening_docs d ON d.id = l.doc_id "
        "LEFT JOIN lots lt ON lt.id = l.lot_id "
        "WHERE d.kind = %s AND d.status <> 'cancelled' ORDER BY l.id", (kind,))


@friendly_concurrency
def add_forgotten_lots(kind, doc_date, lines, notes=""):
    """إضافة لوط منسي: مستند افتتاحي مستقل بيضيف لوطات جديدة على نفس النوع.

    الرصيد الأساسي واحد بس لكل نوع، لكن اللوط المنسي مش تصحيح للرصيد —
    فهو مستند إضافي بقيده، والاتنين بيفضلوا في السجل.
    """
    if kind not in STOCK_KINDS:
        raise BusinessError("إضافة لوط منسي للأرصدة الافتتاحية للمخزون بس.")
    perm.require("opening", "add")
    lock.check(doc_date)
    if not lines:
        raise BusinessError("مفيش سطور — ضيف اللوط المنسي الأول.")
    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "opening")
        cur.execute(
            "INSERT INTO opening_docs(sys_no, kind, doc_date, notes, is_addition) "
            "VALUES (%s,%s,%s,%s,TRUE) RETURNING id",
            (sys_no, kind, doc_date, notes or "لوط منسي"))
        doc_id = cur.fetchone()["id"]
        total = _save_lines(cur, kind, doc_id, doc_date, lines)
        audit.record(cur, "create", "opening", doc_id, KINDS[kind],
                     f"إضافة لوط منسي — {money(total)}")
    return {"doc_id": doc_id, "total": total, "sys_no": sys_no}
