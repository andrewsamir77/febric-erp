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


def purchase(cur, doc_id, doc_date, kind, supplier_id, total, label):
    """شراء (آجل): مخزون جاهز / خام عند المصابغ ← الموردين."""
    total = money(total)
    debit = acc.account(acc.INVENTORY if kind == "ready" else acc.RAW_AT_DYERS)["id"]
    supplier = acc.party_account(cur, "supplier", supplier_id)
    name = "شراء جاهز" if kind == "ready" else "شراء خام"
    return acc.post_entry(
        cur, doc_date, f"{name} {label}", [
            (debit, total, 0, "تكلفة البضاعة"),
            (supplier, 0, total, "مستحق للمورد"),
        ], source_type="purchases", source_id=doc_id)


def dye_receipt(cur, doc_id, doc_date, dyehouse_id, parts, label):
    """استلام من مصبغة: مخزون جاهز ← خام عند المصابغ + مستحق المصبغة.

    parts: [(total_cost, raw_cost, fees)] لكل سطر — والمجموع بيتبني هنا.
    """
    total = raw_total = fees_total = D(0)
    for t, r, f in parts:
        total += money(t)
        raw_total += money(r)
        fees_total += money(f)
    if fees_total != total - raw_total:
        # فرق تقريب سنت: بيتحمّل على المصبغة علشان القيد يفضل متوازن
        fees_total = total - raw_total
    inventory = acc.account(acc.INVENTORY)["id"]
    raw_acc = acc.account(acc.RAW_AT_DYERS)["id"]
    dyer = acc.party_account(cur, "dyehouse", dyehouse_id)
    lines = [(inventory, total, 0, "تكلفة الشغل المستلم"),
             (raw_acc, 0, raw_total, "خام اتحوّل لمنتج")]
    if fees_total:
        lines.append((dyer, 0, fees_total, "مستحق المصبغة"))
    return acc.post_entry(cur, doc_date, f"استلام من المصبغة {label}", lines,
                          source_type="dye_receipts", source_id=doc_id)


def sale(cur, doc_id, doc_date, payment, customer_id, total, cogs, label):
    """بيع: خزينة/عملاء ← إيرادات، وقيد تكلفة منفصل: COGS ← مخزون."""
    total = money(total)
    revenue = acc.account(acc.SALES_REVENUE)["id"]
    if payment == "cash":
        side = _treasury(cur)
        side_note = "تحصيل نقدي"
    else:
        side = acc.party_account(cur, "customer", customer_id)
        side_note = "مستحق على العميل"
    entry = acc.post_entry(
        cur, doc_date, f"فاتورة بيع {label}", [
            (side, total, 0, side_note),
            (revenue, 0, total, "إيراد البيع"),
        ], source_type="sales_invoices", source_id=doc_id)
    cogs = money(cogs)
    if cogs:
        acc.post_entry(
            cur, doc_date, f"تكلفة المبيعات {label}", [
                (acc.account(acc.COGS)["id"], cogs, 0, "تكلفة البضاعة المباعة"),
                (acc.account(acc.INVENTORY)["id"], 0, cogs, "خروج من المخزن"),
            ], source_type="sales_invoices", source_id=doc_id)
    return entry


def customer_return(cur, doc_id, doc_date, customer_id, payment, total, cost, label):
    """مرتجع من عميل: مردودات المبيعات ← العميل/الخزينة، ورجوع المخزون بتكلفته."""
    total, cost = money(total), money(cost)
    returns_acc = acc.account(acc.SALES_RETURNS)["id"]
    side = _treasury(cur) if payment == "cash" else acc.party_account(
        cur, "customer", customer_id)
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


def supplier_return(cur, doc_id, doc_date, supplier_id, total, kind, label):
    """مرتجع للمورد: الموردين ← مخزون جاهز (أو خام عند المصابغ)."""
    total = money(total)
    supplier = acc.party_account(cur, "supplier", supplier_id)
    credit = acc.account(acc.INVENTORY if kind == "ready" else acc.RAW_AT_DYERS)["id"]
    return acc.post_entry(
        cur, doc_date, f"مرتجع للمورد {label}", [
            (supplier, total, 0, "خصم من مستحق المورد"),
            (credit, 0, total, "خروج من المخزن"),
        ], source_type="returns_supplier", source_id=doc_id)


def reverse_for(cur, source_type, source_id, doc_date, reason=""):
    """بيعكس كل قيود مستند معيّن (بيتستخدم في الإلغاء والتعديل)."""
    cur.execute("SELECT id FROM journal_entries WHERE source_type = %s AND source_id = %s "
                "AND status = 'posted' AND reverses_id IS NULL ORDER BY id",
                (source_type, source_id))
    out = []
    for row in cur.fetchall():
        out.append(acc.reverse_entry(cur, row["id"], doc_date, reason))
    return out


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
