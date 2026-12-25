"""القيود التلقائية لكل مستند (spec §8.3).

كل دالة بتتنادى جوه معاملة المستند نفسه، فلو القيد مش متوازن المستند كله يرجع.
الحركات اللي مالهاش قيد (تحويل بين مخازن أو بين مصابغ) مش موجودة هنا أصلاً.
"""

from app.money import D, money
from app.services import accounting as acc

TREASURY_MAIN = "1100-0"


def _treasury(cur):
    """الخزينة الرئيسية (لحد ما شاشة الخزائن تتبني وتبقى لكل خزينة حساب)."""
    cur.execute("SELECT id FROM accounts WHERE code = %s", (TREASURY_MAIN,))
    row = cur.fetchone()
    if row:
        return row["id"]
    cur.execute("SELECT id FROM accounts WHERE code = %s", (acc.TREASURY,))
    return cur.fetchone()["id"]


def purchase(cur, doc_id, doc_date, kind, supplier_id, total, label,
             backdated_ok=False):
    """شراء (آجل): مخزون جاهز / خام عند المصابغ ← الموردين."""
    total = money(total)
    debit = acc.account(acc.INVENTORY if kind == "ready" else acc.RAW_AT_DYERS)["id"]
    supplier = acc.party_account(cur, "supplier", supplier_id)
    name = "شراء جاهز" if kind == "ready" else "شراء خام"
    return acc.post_entry(
        cur, doc_date, f"{name} {label}", [
            (debit, total, 0, "تكلفة البضاعة"),
            (supplier, 0, total, "مستحق للمورد"),
        ], source_type="purchases", source_id=doc_id, backdated_ok=backdated_ok)


PARTY_NOTE = {"dyehouse": "مستحق المصبغة", "supplier": "مستحق المورد",
              "treasury": "دفع من الخزينة"}


def dye_receipt(cur, doc_id, doc_date, dyehouse_id, parts, label, backdated_ok=False,
                party=None):
    """استلام من مصبغة: مخزون جاهز ← خام عند المصابغ + مستحق الطرف.

    parts: [(total_cost, raw_cost, fees)] أو [(total_cost, raw_cost, fees, cogs, party_fees)]
    لكل سطر — والمجموع بيتبني هنا. الجزء الرابع هو حصة الكيلو اللي اتباع
    قبل التكلفة المضافة: بيتحمّل على تكلفة المبيعات بدل المخزون. والخامس هو
    الجزء من الأجرة اللي بيتحمّل على الطرف المختار (إضافات) — والباقي على المصبغة.
    party: (النوع، الرقم) للطرف اللي التكلفة المضافة عليه — الافتراضي المصبغة.
    """
    total = raw_total = fees_total = cogs_total = D(0)
    other_by_party = {}
    for p in parts:
        total += money(p[0])
        raw_total += money(p[1])
        fees_total += money(p[2])
        if len(p) > 3:
            cogs_total += money(p[3])
        if len(p) > 4 and p[4]:
            # { (نوع الطرف، رقمه): المبلغ } — الإضافات اللي على كل طرف
            for key, amt in p[4].items():
                if key == ("dyehouse", dyehouse_id):
                    continue
                other_by_party[key] = other_by_party.get(key, D(0)) + money(amt)
    if fees_total != total - raw_total:
        # فرق تقريب سنت: بيتحمّل على الطرف علشان القيد يفضل متوازن
        fees_total = total - raw_total
    inventory = acc.account(acc.INVENTORY)["id"]
    raw_acc = acc.account(acc.RAW_AT_DYERS)["id"]
    dyer = acc.party_account(cur, "dyehouse", dyehouse_id)
    # الإضافات بس هي اللي بتتحمل على الأطراف التانية؛ أجرة الصباغة الأصلية
    # تفضل على المصبغة زي ما هي.
    other_total = sum(other_by_party.values(), D(0))
    lines = [(inventory, total - cogs_total, 0, "تكلفة الشغل المستلم")]
    if cogs_total:
        lines.append((acc.account(acc.COGS)["id"], cogs_total, 0, "فرق تكلفة المباع"))
    lines.append((raw_acc, 0, raw_total, "خام اتحوّل لمنتج"))
    if fees_total - other_total:
        lines.append((dyer, 0, fees_total - other_total, "مستحق المصبغة"))
    for (ptype, pid), amt in other_by_party.items():
        if amt <= 0:
            continue
        target = (acc.treasury_account(cur, pid) if ptype == "treasury"
                  else acc.party_account(cur, ptype, pid))
        lines.append((target, 0, amt, PARTY_NOTE.get(ptype, "مستحق الطرف")))
    return acc.post_entry(cur, doc_date, f"استلام من المصبغة {label}", lines,
                          source_type="dye_receipts", source_id=doc_id,
                          backdated_ok=backdated_ok)


def sale(cur, doc_id, doc_date, payment, customer_id, total, cogs, label,
         treasury_id=None, gross=None, discount=None):
    """بيع: خزينة/عملاء ← إيرادات، وقيد تكلفة منفصل: COGS ← مخزون.

    الفاتورة النقدية بتدخل الخزينة المختارة في الفاتورة، والخزينة الرئيسية
    بس لو محدش اختار.
    """
    total = money(total)
    revenue = acc.account(acc.SALES_REVENUE)["id"]
    if payment == "cash":
        side = (acc.treasury_account(cur, treasury_id) if treasury_id
                else _treasury(cur))
        side_note = "تحصيل نقدي"
    else:
        side = acc.party_account(cur, "customer", customer_id)
        side_note = "مستحق على العميل"
    disc = money(discount or 0)
    gross = money(gross if gross is not None else total + disc)
    lines = [(side, total, 0, side_note),
             (revenue, 0, gross, "إيراد البيع (قبل الخصم)")]
    if disc:
        lines.append((acc.account(acc.DISCOUNT_ALLOWED)["id"], disc, 0,
                      "خصم على الفاتورة"))
    entry = acc.post_entry(cur, doc_date, f"فاتورة بيع {label}", lines,
                           source_type="sales_invoices", source_id=doc_id)
    cogs = money(cogs)
    if cogs:
        acc.post_entry(
            cur, doc_date, f"تكلفة المبيعات {label}", [
                (acc.account(acc.COGS)["id"], cogs, 0, "تكلفة البضاعة المباعة"),
                (acc.account(acc.INVENTORY)["id"], 0, cogs, "خروج من المخزن"),
            ], source_type="sales_invoices", source_id=doc_id)
    return entry


def customer_return(cur, doc_id, doc_date, customer_id, payment, total, cost, label):
    """مرتجع من عميل: مردودات المبيعات ← العميل، ورجوع المخزون بتكلفته.

    قرار العميل (25 ديسمبر): المرتجع بيفضل رصيد للعميل حتى لو كان نقدي —
    الخزينة ما تتلمسش هنا؛ السداد بيتعمل بسند صرف منفصل.
    """
    total, cost = money(total), money(cost)
    returns_acc = acc.account(acc.SALES_RETURNS)["id"]
    side = acc.party_account(cur, "customer", customer_id)
    entry = acc.post_entry(
        cur, doc_date, f"مرتجع من العميل {label}", [
            (returns_acc, total, 0, "مردودات مبيعات"),
            (side, 0, total, "رد للعميل"),
        ], source_type="returns_customer", source_id=doc_id)
    if cost:
        acc.post_entry(
            cur, doc_date, f"رجوع مخزون — مرتجع {label}", [
                (acc.account(acc.INVENTORY)["id"], cost, 0, "رجوع للمخزن"),
                (acc.account(acc.COGS)["id"], 0, cost, "تخفيض التكلفة"),
            ], source_type="returns_customer", source_id=doc_id)
    return entry


def supplier_return(cur, doc_id, doc_date, supplier_id, total, kind, label,
                    stock_value=None):
    """مرتجع للمورد: الموردين ← مخزون جاهز (أو خام عند المصابغ).

    المرتجع بيتقيد بسعر الشراء الأصلي، والبضاعة بتخرج من المخزن بتكلفتها
    الحالية؛ الفرق بين الاتنين بيتحمل على 5200 (فرق تكلفة).
    """
    total = money(total)
    stock_value = money(stock_value if stock_value is not None else total)
    supplier = acc.party_account(cur, "supplier", supplier_id)
    credit = acc.account(acc.INVENTORY if kind == "ready" else acc.RAW_AT_DYERS)["id"]
    diff = money(stock_value - total)
    lines = [(supplier, total, 0, "خصم من مستحق المورد"),
             (credit, 0, stock_value, "خروج من المخزن")]
    if diff > 0:
        lines.append((acc.account(acc.COST_DIFF)["id"], diff, 0, "فرق تكلفة المرتجع"))
    elif diff < 0:
        lines.append((acc.account(acc.COST_DIFF)["id"], 0, -diff, "فرق تكلفة المرتجع"))
    return acc.post_entry(cur, doc_date, f"مرتجع للمورد {label}", lines,
                          source_type="returns_supplier", source_id=doc_id)


def reverse_for(cur, source_type, source_id, doc_date, reason=""):
    """بيعكس القيود السارية لمستند معيّن (بيتستخدم في الإلغاء والتعديل).

    القيد اللي اتعكس قبل كده ما بيتعكسش تاني — وإلا التعديل المتكرر بيرجّع
    الأرقام لصفر بدل ما يحط الفرق.
    """
    cur.execute(
        "SELECT e.id FROM journal_entries e WHERE e.source_type = %s "
        "AND e.source_id = %s AND e.status = 'posted' AND e.reverses_id IS NULL "
        "AND NOT EXISTS (SELECT 1 FROM journal_entries r WHERE r.reverses_id = e.id) "
        "ORDER BY e.id", (source_type, source_id))
    out = []
    for row in cur.fetchall():
        out.append(acc.reverse_entry(cur, row["id"], doc_date, reason))
    return out


def posted_total(cur, source_type, source_id):
    """إجمالي القيود السارية لمستند (مجموع المدين) — صفر لو مفيش قيد ساري."""
    cur.execute(
        "SELECT COALESCE(SUM(l.debit), 0) AS t FROM journal_lines l "
        "JOIN journal_entries e ON e.id = l.entry_id "
        "WHERE e.source_type = %s AND e.source_id = %s AND e.status = 'posted' "
        "AND e.reverses_id IS NULL "
        "AND NOT EXISTS (SELECT 1 FROM journal_entries r WHERE r.reverses_id = e.id)",
        (source_type, source_id))
    return D(cur.fetchone()["t"])


def sample(cur, doc_id, doc_date, customer_id, cost, label, customer_name=""):
    """عينة: تكلفة العينات (5300) ← مخزون جاهز (1300)."""
    cost = money(cost)
    if not cost:
        return None
    desc = f"عينة للعميل {customer_name}" if customer_name else "عينة"
    return acc.post_entry(
        cur, doc_date, f"{desc} {label}", [
            (acc.account(acc.SAMPLES)["id"], cost, 0, "تكلفة عينات"),
            (acc.account(acc.INVENTORY)["id"], 0, cost, "خروج من المخزن"),
        ], source_type="samples", source_id=doc_id)


# ================= السندات والخزينة (§8.3) =================
def receipt_cash(cur, doc_id, doc_date, customer_id, amount, treasury_id, label, name=""):
    """سند قبض نقدي: الخزينة ← العملاء."""
    amount = money(amount)
    return acc.post_entry(
        cur, doc_date, f"تحصيل من العميل {name} {label}", [
            (acc.treasury_account(cur, treasury_id), amount, 0, "دخول خزينة"),
            (acc.party_account(cur, "customer", customer_id), 0, amount, "تخفيض مديونية"),
        ], source_type="receipts", source_id=doc_id)


def receipt_cheque(cur, doc_id, doc_date, customer_id, amount, label, name=""):
    """سند قبض بشيك: الشيكات تحت التحصيل ← العملاء."""
    amount = money(amount)
    return acc.post_entry(
        cur, doc_date, f"شيك من العميل {name} {label}", [
            (acc.account(acc.CHEQUES)["id"], amount, 0, "شيك تحت التحصيل"),
            (acc.party_account(cur, "customer", customer_id), 0, amount, "تخفيض مديونية"),
        ], source_type="receipts", source_id=doc_id)


def collect_cheque(cur, cheque_id, doc_date, treasury_id, amount, label):
    """تحصيل شيك: الخزينة/البنك ← الشيكات تحت التحصيل."""
    amount = money(amount)
    return acc.post_entry(
        cur, doc_date, f"تحصيل شيك {label}", [
            (acc.treasury_account(cur, treasury_id), amount, 0, "دخول خزينة"),
            (acc.account(acc.CHEQUES)["id"], 0, amount, "خروج من الشيكات"),
        ], source_type="cheques", source_id=cheque_id)


def endorse_cheque(cur, cheque_id, doc_date, supplier_id, amount, label, name=""):
    """تظهير شيك لمورد: الموردين ← الشيكات تحت التحصيل."""
    amount = money(amount)
    return acc.post_entry(
        cur, doc_date, f"تظهير شيك {label} للمورد {name}", [
            (acc.party_account(cur, "supplier", supplier_id), amount, 0, "دفعة للمورد"),
            (acc.account(acc.CHEQUES)["id"], 0, amount, "خروج من الشيكات"),
        ], source_type="cheques", source_id=cheque_id)


def reverse_endorsement(cur, cheque_id, doc_date, supplier_id, amount, label):
    """إلغاء أثر التظهير لما الشيك يرتد: الشيكات ← الموردين."""
    amount = money(amount)
    return acc.post_entry(
        cur, doc_date, f"إلغاء تظهير شيك مرتد {label}", [
            (acc.account(acc.CHEQUES)["id"], amount, 0, "رجوع الشيك"),
            (acc.party_account(cur, "supplier", supplier_id), 0, amount, "إلغاء الدفعة"),
        ], source_type="cheques", source_id=cheque_id)


def bounce_cheque(cur, cheque_id, doc_date, customer_id, amount, label, name=""):
    """شيك مرتد: العملاء ← الشيكات تحت التحصيل."""
    amount = money(amount)
    return acc.post_entry(
        cur, doc_date, f"شيك مرتد من العميل {name} {label}", [
            (acc.party_account(cur, "customer", customer_id), amount, 0, "رجوع المديونية"),
            (acc.account(acc.CHEQUES)["id"], 0, amount, "خروج الشيك"),
        ], source_type="cheques", source_id=cheque_id)


def payment(cur, doc_id, doc_date, party_type, party_id, amount, method, treasury_id, label):
    """سند صرف: نقدي (المورد/المصبغة/الشريك ← الخزينة) أو خصم من المورد (← خصم مكتسب)."""
    amount = money(amount)
    party = acc.party_account(cur, party_type, party_id)
    if method == "discount":
        return acc.post_entry(
            cur, doc_date, f"خصم من المورد {label}", [
                (party, amount, 0, "تخفيض مستحق المورد"),
                (acc.account(acc.DISCOUNT_EARNED)["id"], 0, amount, "خصم مكتسب"),
            ], source_type="payments", source_id=doc_id)
    return acc.post_entry(
        cur, doc_date, f"سند صرف {label}", [
            (party, amount, 0, "دفعة للطرف"),
            (acc.treasury_account(cur, treasury_id), 0, amount, "خروج خزينة"),
        ], source_type="payments", source_id=doc_id)


def expense(cur, doc_id, doc_date, expense_type_id, treasury_id, amount, label, type_name=""):
    """مصروف: حساب المصروف ← الخزينة."""
    amount = money(amount)
    return acc.post_entry(
        cur, doc_date, f"مصروف {type_name} {label}", [
            (acc.expense_account(cur, expense_type_id, type_name), amount, 0, "مصروف"),
            (acc.treasury_account(cur, treasury_id), 0, amount, "خروج خزينة"),
        ], source_type="expenses", source_id=doc_id)


def partner_withdrawal(cur, doc_id, doc_date, partner_id, treasury_id, amount, label,
                       name=""):
    """سحب شريك: جاري الشركاء ← الخزينة."""
    amount = money(amount)
    return acc.post_entry(
        cur, doc_date, f"سحب الشريك {name} {label}", [
            (acc.party_account(cur, "partner", partner_id), amount, 0, "سحب شريك"),
            (acc.treasury_account(cur, treasury_id), 0, amount, "خروج خزينة"),
        ], source_type="partner_withdrawals", source_id=doc_id)
