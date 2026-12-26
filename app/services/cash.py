"""السندات والخزينة والمصروفات وسحب الشركاء والشيكات (§5، §5.1، §8.3)."""

from app import db
from app.errors import BusinessError
from app.money import D, money
from app.repos import docs
from app.services.concurrency import friendly_concurrency
from app.services import accounting as acc
from app.services import lock
from app.services import audit, lock, entries, perm

PARTY_SCREENS = {"supplier": "payments", "dyehouse": "payments", "partner": "payments"}


NAME_SQL = {
    "customers": "SELECT name FROM customers WHERE id = %s",
    "suppliers": "SELECT name FROM suppliers WHERE id = %s",
    "dyehouses": "SELECT name FROM dyehouses WHERE id = %s",
    "partners": "SELECT name FROM partners WHERE id = %s",
    "expense_types": "SELECT name FROM expense_types WHERE id = %s",
}


def _name(table, row_id):
    """اسم الطرف من جدوله (استعلام ثابت لكل جدول — مفيش تجميع SQL)."""
    query = NAME_SQL.get(table)
    if not query:
        return ""
    rows = db.query(query, (row_id,))
    return rows[0]["name"] if rows else ""


# ================= سند قبض =================
def create_receipt(doc_date, customer_id, amount, method, treasury_id, rep_id=None,
                   notes="", cheque=None):
    perm.require("receipts", "add")
    lock.check(doc_date)
    amount = money(amount)
    if not customer_id:
        raise BusinessError("اختار العميل.")
    if amount <= 0:
        raise BusinessError("المبلغ لازم يكون أكبر من صفر.")
    if method == "cash" and not treasury_id:
        raise BusinessError("اختار الخزينة اللي الفلوس دخلتها.")
    if method == "cheque":
        cheque = cheque or {}
        for key, msg in (("cheque_no", "اكتب رقم الشيك"), ("due_on", "اكتب تاريخ الاستحقاق")):
            if not cheque.get(key):
                raise BusinessError(msg)
    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "receipts")
        cur.execute(
            "INSERT INTO receipts(sys_no, doc_date, customer_id, amount, method, "
            "treasury_id, rep_id, notes) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, doc_date, customer_id, amount, method, treasury_id, rep_id or None,
             notes or ""))
        doc_id = cur.fetchone()["id"]
        cheque_id = None
        if method == "cheque":
            cheque_id = _insert_cheque(cur, customer_id, cheque, treasury_id)
            entries.receipt_cheque(cur, doc_id, doc_date, customer_id, amount,
                                   f"{sys_no}", _name("customers", customer_id))
        else:
            entries.receipt_cash(cur, doc_id, doc_date, customer_id, amount, treasury_id,
                                 f"{sys_no}", _name("customers", customer_id))
        audit.record(cur, "create", "receipts", doc_id, str(sys_no),
                     f"{money(amount)} — {method}")
    return {"sys_no": sys_no, "doc_id": doc_id, "cheque_id": cheque_id}


def _insert_cheque(cur, customer_id, cheque, treasury_id):
    sys_no = docs.next_sys_no(cur, "cheques")
    cur.execute(
        "INSERT INTO cheques(sys_no, customer_id, cheque_no, bank, received_on, due_on, "
        "amount, status, treasury_id, notes) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,'in_treasury',%s,%s) RETURNING id",
        (sys_no, customer_id, str(cheque.get("cheque_no") or ""),
         str(cheque.get("bank") or ""), cheque.get("received_on"),
         cheque.get("due_on"), money(cheque.get("amount")),
         treasury_id or None, str(cheque.get("notes") or "")))
    return cur.fetchone()["id"]


# ================= الشيكات =================
def cheque_row(cheque_id, cur=None):
    q = ("SELECT ch.*, c.name AS customer, s.name AS supplier, w.name AS treasury "
         "FROM cheques ch JOIN customers c ON c.id = ch.customer_id "
         "LEFT JOIN suppliers s ON s.id = ch.supplier_id "
         "LEFT JOIN treasuries w ON w.id = ch.treasury_id WHERE ch.id = %s")
    rows = (cur.execute(q, (cheque_id,)) or cur.fetchall()) if cur else db.query(q, (cheque_id,))
    return rows[0] if rows else None


CHEQUES_SELECT = (
    "SELECT ch.id, ch.sys_no, ch.cheque_no, ch.bank, ch.received_on, ch.due_on, "
    "ch.amount, ch.status, c.name AS customer, s.name AS supplier "
    "FROM cheques ch JOIN customers c ON c.id = ch.customer_id "
    "LEFT JOIN suppliers s ON s.id = ch.supplier_id ")


def cheques_list(status=None, limit=300):
    if status:
        return db.query(CHEQUES_SELECT + "WHERE ch.status = %s "
                        "ORDER BY ch.due_on, ch.id LIMIT %s", (status, limit))
    return db.query(CHEQUES_SELECT + "ORDER BY ch.due_on, ch.id LIMIT %s", (limit,))


def collect_cheque(cheque_id, treasury_id, doc_date):
    """تحصيل شيك: الخزينة/البنك ← الشيكات تحت التحصيل."""
    perm.require("cheques", "edit")
    lock.check(doc_date)
    lock.check(doc_date)
    with db.transaction() as cur:
        ch = _lock_cheque(cur, cheque_id)
        if ch["status"] != "in_treasury":
            raise BusinessError("الشيك ده مش في الخزينة — اتعمل عليه إجراء قبل كده.")
        acc.treasury_account(cur, treasury_id)
        cur.execute("UPDATE cheques SET status = 'collected', collected_treasury_id = %s "
                    "WHERE id = %s", (treasury_id, cheque_id))
        entries.collect_cheque(cur, cheque_id, doc_date, treasury_id, D(ch["amount"]),
                               f"{ch['sys_no']}/{ch['cheque_no']}")
        audit.record(cur, "edit", "cheques", cheque_id, ch["cheque_no"], "تحصيل")
    return {"cheque_id": cheque_id, "status": "collected"}


def endorse_cheque(cheque_id, supplier_id, doc_date):
    """تظهير شيك لمورد: الموردين ← الشيكات تحت التحصيل."""
    perm.require("cheques", "edit")
    lock.check(doc_date)
    with db.transaction() as cur:
        ch = _lock_cheque(cur, cheque_id)
        if ch["status"] != "in_treasury":
            raise BusinessError("الشيك ده مش في الخزينة — اتعمل عليه إجراء قبل كده.")
        cur.execute("UPDATE cheques SET status = 'endorsed', supplier_id = %s WHERE id = %s",
                    (supplier_id, cheque_id))
        entries.endorse_cheque(cur, cheque_id, doc_date, supplier_id, D(ch["amount"]),
                               f"{ch['sys_no']}/{ch['cheque_no']}",
                               _name("suppliers", supplier_id))
        audit.record(cur, "edit", "cheques", cheque_id, ch["cheque_no"],
                     f"تظهير للمورد {supplier_id}")
    return {"cheque_id": cheque_id, "status": "endorsed"}


def bounce_cheque(cheque_id, doc_date):
    """شيك مرتد: المديونية ترجع على العميل، ولو كان مظهَّر يتلغي أثر الدفعة للمورد."""
    perm.require("cheques", "edit")
    lock.check(doc_date)
    with db.transaction() as cur:
        ch = _lock_cheque(cur, cheque_id)
        if ch["status"] not in ("in_treasury", "endorsed"):
            raise BusinessError("الشيك ده اتحصّل خلاص أو ارتد قبل كده.")
        if ch["status"] == "endorsed" and ch["supplier_id"]:
            entries.reverse_endorsement(cur, cheque_id, doc_date, ch["supplier_id"],
                                        D(ch["amount"]), f"{ch['sys_no']}/{ch['cheque_no']}")
        cur.execute("UPDATE cheques SET status = 'bounced' WHERE id = %s", (cheque_id,))
        entries.bounce_cheque(cur, cheque_id, doc_date, ch["customer_id"], D(ch["amount"]),
                              f"{ch['sys_no']}/{ch['cheque_no']}",
                              _name("customers", ch["customer_id"]))
        audit.record(cur, "edit", "cheques", cheque_id, ch["cheque_no"], "ارتداد")
    return {"cheque_id": cheque_id, "status": "bounced"}


def _lock_cheque(cur, cheque_id):
    cur.execute("SELECT * FROM cheques WHERE id = %s FOR UPDATE", (cheque_id,))
    ch = cur.fetchone()
    if ch is None:
        raise BusinessError("الشيك مش موجود.")
    return ch


def cheques_due(days=3):
    """شيكات في الخزينة استحقاقها خلال عدد أيام (للتنبيه في الشاشة الرئيسية)."""
    return db.query(
        "SELECT id, cheque_no, due_on, amount, status FROM cheques "
        "WHERE status = 'in_treasury' AND due_on <= CURRENT_DATE + %s::int "
        "ORDER BY due_on", (days,))


# ================= سند صرف =================
def create_payment(doc_date, party_type, party_id, amount, method, treasury_id=None,
                   notes=""):
    perm.require("payments", "add")
    lock.check(doc_date)
    amount = money(amount)
    if party_type not in ("supplier", "dyehouse", "partner", "customer"):
        raise BusinessError("اختار نوع الطرف.")
    if not party_id:
        raise BusinessError("اختار الطرف.")
    if amount <= 0:
        raise BusinessError("المبلغ لازم يكون أكبر من صفر.")
    if method == "discount" and party_type != "supplier":
        raise BusinessError("الخصم المكتسب بيبقى من مورد بس — للعميل استخدم نقدي.")
    if method == "cash" and not treasury_id:
        raise BusinessError("اختار الخزينة اللي هتدفع منها.")
    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "payments")
        cur.execute(
            "INSERT INTO payments(sys_no, doc_date, party_type, party_id, amount, method, "
            "treasury_id, notes) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, doc_date, party_type, party_id, amount, method, treasury_id or None,
             notes or ""))
        doc_id = cur.fetchone()["id"]
        entries.payment(cur, doc_id, doc_date, party_type, party_id, amount, method,
                        treasury_id, f"{sys_no}")
        audit.record(cur, "create", "payments", doc_id, str(sys_no),
                     f"{money(amount)} — {party_type}/{method}")
    return {"sys_no": sys_no, "doc_id": doc_id}


# ================= مصروف =================
@friendly_concurrency
def create_expense(doc_date, expense_type_id, treasury_id, amount, notes=""):
    perm.require("expenses", "add")
    lock.check(doc_date)
    amount = money(amount)
    if not expense_type_id:
        raise BusinessError("اختار نوع المصروف.")
    if not treasury_id:
        raise BusinessError("اختار الخزينة.")
    if amount <= 0:
        raise BusinessError("المبلغ لازم يكون أكبر من صفر.")
    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "expenses")
        cur.execute(
            "INSERT INTO expenses(sys_no, doc_date, expense_type_id, treasury_id, amount, "
            "notes) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, doc_date, expense_type_id, treasury_id, amount, notes or ""))
        doc_id = cur.fetchone()["id"]
        entries.expense(cur, doc_id, doc_date, expense_type_id, treasury_id, amount,
                        f"{sys_no}", _name("expense_types", expense_type_id))
        audit.record(cur, "create", "expenses", doc_id, str(sys_no), money(amount))
    return {"sys_no": sys_no, "doc_id": doc_id}


# ================= سحب شريك =================
def create_partner_withdrawal(doc_date, partner_id, treasury_id, amount, notes=""):
    perm.require("partner_withdrawals", "add")
    lock.check(doc_date)
    amount = money(amount)
    if not partner_id:
        raise BusinessError("اختار الشريك.")
    if not treasury_id:
        raise BusinessError("اختار الخزينة.")
    if amount <= 0:
        raise BusinessError("المبلغ لازم يكون أكبر من صفر.")
    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "partner_withdrawals")
        cur.execute(
            "INSERT INTO partner_withdrawals(sys_no, doc_date, partner_id, treasury_id, "
            "amount, notes) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, doc_date, partner_id, treasury_id, amount, notes or ""))
        doc_id = cur.fetchone()["id"]
        entries.partner_withdrawal(cur, doc_id, doc_date, partner_id, treasury_id, amount,
                                   f"{sys_no}", _name("partners", partner_id))
        audit.record(cur, "create", "partner_withdrawals", doc_id, str(sys_no),
                     money(amount))
    return {"sys_no": sys_no, "doc_id": doc_id}


# ================= كشوف =================
def receipts_list(limit=200):
    return db.query(
        "SELECT r.id, r.sys_no, r.doc_date, c.name AS party, r.amount, r.method, "
        "r.status, COALESCE(w.name, '—') AS treasury, COALESCE(rp.name, '—') AS rep "
        "FROM receipts r JOIN customers c ON c.id = r.customer_id "
        "LEFT JOIN treasuries w ON w.id = r.treasury_id "
        "LEFT JOIN sales_reps rp ON rp.id = r.rep_id ORDER BY r.id DESC LIMIT %s",
        (limit,))


def payments_list(limit=200):
    return db.query(
        "SELECT p.id, p.sys_no, p.doc_date, p.party_type, p.amount, p.method, p.status, "
        "COALESCE(w.name, '—') AS treasury, p.party_id FROM payments p "
        "LEFT JOIN treasuries w ON w.id = p.treasury_id ORDER BY p.id DESC LIMIT %s",
        (limit,))


def expenses_list(limit=200):
    return db.query(
        "SELECT e.id, e.sys_no, e.doc_date, t.name AS expense_type, w.name AS treasury, "
        "e.amount, e.notes, e.status FROM expenses e "
        "JOIN expense_types t ON t.id = e.expense_type_id "
        "JOIN treasuries w ON w.id = e.treasury_id ORDER BY e.id DESC LIMIT %s", (limit,))


def partner_withdrawals_list(limit=200):
    return db.query(
        "SELECT pw.id, pw.sys_no, pw.doc_date, p.name AS partner, w.name AS treasury, "
        "pw.amount, pw.status FROM partner_withdrawals pw "
        "JOIN partners p ON p.id = pw.partner_id "
        "JOIN treasuries w ON w.id = pw.treasury_id ORDER BY pw.id DESC LIMIT %s", (limit,))
