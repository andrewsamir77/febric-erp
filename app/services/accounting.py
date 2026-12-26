"""المحاسبة: قيود يومية مزدوجة تلقائية.

• كل مستند مرحَّل بيولّد قيد متوازن (مدين = دائن)، وإلا المعاملة كلها ترجع.
• المستخدم ما بيشوفش «مدين/دائن» إلا لو دخل شاشة المحاسبة.
• حسابات الأطراف تفصيلية تحت حساب رئيسي (مورد تحت 2100، عميل تحت 1200،
  مصبغة تحت 2200)، ومجموعها لازم يساوي الرئيسي.
• القيود المرحّلة إلحاقية: التصحيح بقيد عكسي مش بتعديل.
"""

from decimal import Decimal

from app import db
from app.errors import BusinessError, NotFound, ValidationError
from app.money import D, money
from app.services import context

# أكواد دليل الحسابات المستخدمة في القيود التلقائية
TREASURY = "1100"
BANK = "1110"
CHEQUES = "1120"
CUSTOMERS = "1200"
INVENTORY = "1300"
RAW_AT_DYERS = "1310"
SUPPLIERS = "2100"
DYERS = "2200"
CAPITAL = "3100"
SALES_REVENUE = "4100"
SALES_RETURNS = "4200"
DISCOUNT_ALLOWED = "4300"
DISCOUNT_EARNED = "4400"
COGS = "5100"
COST_DIFF = "5200"
SAMPLES = "5300"
EXPENSES = "5400"

PARTY_PARENT = {
    "supplier": SUPPLIERS,
    "customer": CUSTOMERS,
    "dyehouse": DYERS,
    "treasury": TREASURY,
    "partner": "3300",
}

# استعلام كامل لكل نوع طرف (مفيش تجميع SQL بالنص)
PARTY_NAME_SQL = {
    "supplier": "SELECT name FROM suppliers WHERE id = %s",
    "customer": "SELECT name FROM customers WHERE id = %s",
    "dyehouse": "SELECT name FROM dyehouses WHERE id = %s",
}


def account(code):
    rows = db.query("SELECT id, code, name, kind, parent_code, party_type, party_id, "
                    "is_group, active FROM accounts WHERE code = %s", (str(code),))
    if not rows:
        raise NotFound(f"حساب بكود {code} مش موجود في دليل الحسابات.")
    return rows[0]


def party_account(cur, party_type, party_id, name=None):
    """بيرجع حساب الطرف التفصيلي، وبيعملة أول مرة تحت الحساب الرئيسي."""
    if party_type not in PARTY_PARENT:
        raise BusinessError(f"نوع طرف غير معروف: {party_type}")
    if party_type == "treasury":
        # الخزينة ليها حساب بحسب نوعها: نقدية 1100، بنك 1110، شيكات 1120.
        # من غير ده الفرق كان بيتقيّد على 1100-رقم حتى لو الخزينة بنك.
        return treasury_account(cur, party_id)
    parent = PARTY_PARENT[party_type]
    code = f"{parent}-{party_id}"
    cur.execute("SELECT id FROM accounts WHERE code = %s", (code,))
    row = cur.fetchone()
    if row:
        return row["id"]
    if name is None:
        sql = PARTY_NAME_SQL.get(party_type)
        if sql:
            cur.execute(sql, (party_id,))
            found = cur.fetchone()
            name = found["name"] if found else f"{party_type} {party_id}"
        else:
            name = f"{party_type} {party_id}"
    cur.execute("SELECT kind FROM accounts WHERE code = %s", (parent,))
    parent_row = cur.fetchone()
    if not parent_row:
        raise NotFound(f"الحساب الرئيسي {parent} مش موجود في دليل الحسابات.")
    # نفس السبب: طرفين في نفس اللحظة ما يعملوش خطأ قاعدة خام على الحساب
    cur.execute(
        "INSERT INTO accounts(code, name, kind, parent_code, party_type, party_id) "
        "VALUES (%s,%s,%s,%s,%s,%s) "
        "ON CONFLICT (code) DO UPDATE SET code = accounts.code RETURNING id",
        (code, name, parent_row["kind"], parent, party_type, party_id))
    return cur.fetchone()["id"]


def _next_sys_no(cur):
    cur.execute("SELECT nextval('seq_journal_entries') AS n")
    return cur.fetchone()["n"]


def post_entry(cur, entry_date, description, lines, source_type="", source_id=None,
               reverses_id=None, backdated_ok=False):
    """بيسجل قيد متوازن. lines: [(account_id, debit, credit, note)] — المدين
    لازم يساوي الدائن بالظبط، وإلا BusinessError والمعاملة ترجع.

    بيرجع رقم القيد (id).
    """
    # القفل بيتفحص هنا كمان، مش في الشاشات بس: أي قيد بتاريخ مقفول بيترفض.
    # المستندات القديمة اللي بتتسعر بعد القفل (backdated_ok) بتتقيّد في أول يوم
    # مفتوح، وتاريخ المستند نفسه ما بيتغيرش.
    from app.services import lock as lock_svc
    if lock_svc.is_locked(entry_date):
        if not backdated_ok:
            lock_svc.check(entry_date)
        entry_date = lock_svc.first_open_date()
    if not lines:
        raise BusinessError("القيد من غير سطور.")
    if len(lines) < 2:
        raise BusinessError("القيد لازم سطرين على الأقل (مدين ودائن).")
    total_d = total_c = Decimal("0")
    clean = []
    for i, ln in enumerate(lines, 1):
        account_id, debit, credit = ln[0], D(ln[1] or 0), D(ln[2] or 0)
        note = ln[3] if len(ln) > 3 else ""
        debit, credit = money(debit), money(credit)
        if debit < 0 or credit < 0:
            raise BusinessError(f"سطر {i}: المدين والدائن ما ينفعش يكونوا سالبين.")
        if debit > 0 and credit > 0:
            raise BusinessError(f"سطر {i}: السطر إما مدين أو دائن، مش الاتنين.")
        if debit == 0 and credit == 0:
            continue
        cur.execute("SELECT code, name, is_group, active FROM accounts WHERE id = %s",
                    (account_id,))
        acc = cur.fetchone()
        if not acc:
            raise BusinessError(f"سطر {i}: الحساب مش موجود.")
        if acc["is_group"]:
            raise BusinessError(
                f"سطر {i}: «{acc['name']}» حساب رئيسي، التقييد على حساب تفصيلي.")
        if not acc["active"]:
            raise BusinessError(f"سطر {i}: حساب «{acc['name']}» موقوف.")
        clean.append((account_id, debit, credit, note))
        total_d += debit
        total_c += credit
    if not clean:
        raise BusinessError("القيد كله أصفار.")
    if total_d != total_c:
        raise BusinessError(f"القيد مش متوازن: المدين {total_d} والدائن {total_c}.")
    sys_no = _next_sys_no(cur)
    cur.execute(
        "INSERT INTO journal_entries(sys_no, entry_date, description, source_type, "
        "source_id, reverses_id, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        (sys_no, entry_date, description or "", source_type or "", source_id,
         reverses_id, context.user_id()))
    entry_id = cur.fetchone()["id"]
    for account_id, debit, credit, note in clean:
        cur.execute(
            "INSERT INTO journal_lines(entry_id, account_id, debit, credit, note) "
            "VALUES (%s,%s,%s,%s,%s)", (entry_id, account_id, debit, credit, note or ""))
    return entry_id


def reverse_entry(cur, entry_id, entry_date, reason=""):
    """قيد عكسي كامل للقيد الأصلي (القيود إلحاقية، مفيش تعديل ولا حذف)."""
    cur.execute("SELECT * FROM journal_lines WHERE entry_id = %s ORDER BY id", (entry_id,))
    lines = cur.fetchall()
    if not lines:
        raise NotFound("القيد الأصلي مش موجود أو مفيش فيه سطور.")
    mirrored = [(r["account_id"], r["credit"], r["debit"], ("عكس: " + reason).strip())
                for r in lines]
    cur.execute("SELECT description, source_type, source_id FROM journal_entries "
                "WHERE id = %s", (entry_id,))
    head = cur.fetchone()
    desc = f"عكس قيد {entry_id}" + (f" — {reason}" if reason else "")
    if head and head["description"]:
        desc += f" ({head['description']})"
    # القيد العكسي بيفضل مربوط بالمستند الأصلي + reverses_id
    return post_entry(cur, entry_date, desc, mirrored,
                      source_type=head["source_type"] if head else "",
                      source_id=head["source_id"] if head else None,
                      reverses_id=entry_id)


def entries(source_type=None, source_id=None, limit=200):
    sql = ("SELECT e.*, (SELECT SUM(debit) FROM journal_lines l WHERE l.entry_id = e.id) "
           "AS total FROM journal_entries e WHERE 1 = 1")
    params = []
    if source_type:
        sql += " AND e.source_type = %s"
        params.append(source_type)
    if source_id is not None:
        sql += " AND e.source_id = %s"
        params.append(source_id)
    sql += " ORDER BY e.sys_no DESC LIMIT %s"
    params.append(limit)
    return db.query(sql, tuple(params))


def lines(entry_id):
    return db.query(
        "SELECT l.debit, l.credit, l.note, a.code, a.name FROM journal_lines l "
        "JOIN accounts a ON a.id = l.account_id WHERE l.entry_id = %s ORDER BY l.id",
        (entry_id,))


def trial_balance():
    """مجموع المدين والدائن لكل حساب — ولازم يتساووا."""
    return db.query(
        "SELECT a.code, a.name, a.kind, COALESCE(SUM(l.debit), 0) AS debit, "
        "COALESCE(SUM(l.credit), 0) AS credit "
        "FROM accounts a LEFT JOIN journal_lines l ON l.account_id = a.id "
        "GROUP BY a.code, a.name, a.kind ORDER BY a.code")


def totals():
    row = db.query("SELECT COALESCE(SUM(debit), 0) AS d, COALESCE(SUM(credit), 0) AS c "
                   "FROM journal_lines")[0]
    return D(row["d"]), D(row["c"])


def account_balance(code):
    rows = db.query(
        "SELECT COALESCE(SUM(l.debit), 0) - COALESCE(SUM(l.credit), 0) AS bal "
        "FROM journal_lines l JOIN accounts a ON a.id = l.account_id WHERE a.code = %s",
        (str(code),))
    return D(rows[0]["bal"]) if rows else Decimal("0")


def children_total(parent_code):
    """مجموع أرصدة الحسابات التفصيلية تحت حساب رئيسي (لازم يساوي الرئيسي)."""
    rows = db.query(
        "SELECT COALESCE(SUM(l.debit), 0) - COALESCE(SUM(l.credit), 0) AS bal "
        "FROM journal_lines l JOIN accounts a ON a.id = l.account_id "
        "WHERE a.parent_code = %s", (str(parent_code),))
    return D(rows[0]["bal"]) if rows else Decimal("0")


def treasury_account(cur, treasury_id):
    """حساب كل خزينة: نقدية تحت 1100، بنك تحت 1110، وشيكات على 1120."""
    if not treasury_id:
        raise ValidationError("اختار الخزينة.")
    cur.execute("SELECT id, name, kind FROM treasuries WHERE id = %s", (treasury_id,))
    t = cur.fetchone()
    if t is None:
        raise ValidationError("الخزينة مش موجودة.")
    if t["kind"] == "cheques":
        return account(CHEQUES)["id"]
    parent = account(TREASURY if t["kind"] == "cash" else BANK)
    code = f"{parent['code']}-{t['id']}"
    cur.execute("SELECT id FROM accounts WHERE code = %s", (code,))
    row = cur.fetchone()
    if row:
        return row["id"]
    # مستخدمين في نفس اللحظة بيحتاجوا نفس الحساب: ON CONFLICT بيمنع خطأ
    # «duplicate key» الخام وياخد الحساب اللي التاني عمله.
    cur.execute(
        "INSERT INTO accounts(code, name, kind, parent_code, party_type, party_id) "
        "VALUES (%s,%s,'asset',%s,'treasury',%s) "
        "ON CONFLICT (code) DO UPDATE SET code = accounts.code RETURNING id",
        (code, f"{parent['name']} — {t['name']}", parent["code"], t["id"]))
    return cur.fetchone()["id"]


def expense_account(cur, type_id, type_name):
    """حساب نوع المصروف تحت 5400 (بيتعمل أول مرة لوحده)."""
    parent = account(EXPENSES)
    code = f"{EXPENSES}-{type_id}"
    cur.execute("SELECT id FROM accounts WHERE code = %s", (code,))
    row = cur.fetchone()
    if row:
        return row["id"]
    cur.execute(
        "INSERT INTO accounts(code, name, kind, parent_code) "
        "VALUES (%s,%s,'expense',%s) RETURNING id",
        (code, type_name, parent["code"]))
    return cur.fetchone()["id"]
