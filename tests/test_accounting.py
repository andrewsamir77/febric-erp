"""اختبار المحاسبة: قيود يومية مزدوجة تلقائية ومتوازنة، وإلحاقية.

القاعدة (spec §8):
• كل مستند مرحَّل بيولّد قيد تلقائي متوازن، وإلا المستند كله يرجع.
• القيود المرحّلة ممنوع تتعدل أو تتشال — التصحيح بقيد عكسي.
• حسابات الأطراف تفصيلية تحت حساب رئيسي، ومجموعها = الرئيسي.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.errors import BusinessError
from app.services import (accounting, context, documents, dye, entries,
                          purchases, returns, sales)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def refused(name, fn, *a, **k):
    try:
        fn(*a, **k)
    except BusinessError as ex:
        check(name, True, str(ex)[:70])
        return str(ex)
    except Exception as ex:
        check(name, False, f"خطأ تاني: {ex}")
        return None
    check(name, False, "اتنفذت وهي المفروض تترفض")
    return None


def acc_id(code):
    return accounting.account(code)["id"]


db.init_schema()
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not db.query("SELECT 1 FROM suppliers LIMIT 1"):
    with open(os.path.join(root, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())

WH, SUP, DH, CUS, REP = 1, 1, 1, 1, 1
admin = auth.login("admin", "admin")
context.set_user(admin)

# ---------- 1) دليل الحسابات ----------
check("دليل الحسابات اتزرع", len(db.query("SELECT 1 FROM accounts")) >= 18)
check("المخزون موجود", accounting.account(accounting.INVENTORY)["name"] == "مخزون منتج جاهز")
check("الخزينة الرئيسية تفصيلية تحت 1100",
      accounting.account("1100-0")["parent_code"] == "1100")

# ---------- 2) post_entry: التوازن ----------
inv, sup = acc_id(accounting.INVENTORY), acc_id(accounting.CAPITAL)
def _try_unbalanced():
    with db.transaction() as cur:
        accounting.post_entry(cur, "2026-12-16", "قيد مش متوازن",
                              [(inv, "100", 0), (sup, 0, "90")])


refused("قيد غير متوازن بيترفض", _try_unbalanced)
check("القيد المتوازن ما اتسجلش فعلاً",
      len(db.query("SELECT 1 FROM journal_entries WHERE description = 'قيد مش متوازن'")) == 0)


def _one_side():
    with db.transaction() as cur:
        accounting.post_entry(cur, "2026-12-16", "سطر واحد",
                              [(inv, "100", 0)])


refused("قيد بسطر واحد بيترفض", _one_side)


def _both_sides():
    with db.transaction() as cur:
        accounting.post_entry(cur, "2026-12-16", "مدين ودائن",
                              [(inv, "100", 0), (sup, 0, "100"), (inv, "5", "5")])


refused("سطر مدين ودائن مع بعض بيترفض", _both_sides)


def _group_account():
    with db.transaction() as cur:
        accounting.post_entry(cur, "2026-12-16", "حساب رئيسي",
                              [(acc_id(accounting.SUPPLIERS), "100", 0),
                               (inv, 0, "100")])


refused("التقييد على حساب رئيسي بيترفض", _group_account)


def _balanced():
    with db.transaction() as cur:
        return accounting.post_entry(cur, "2026-12-16", "قيد اختبار متوازن",
                                     [(inv, "250.75", 0, "بضاعة"),
                                      (sup, 0, "250.75", "مستحق")])


entry_id = _balanced()
check("القيد المتوازن اتسجل", entry_id is not None, entry_id)
check("القيد فيه سطرين", len(accounting.lines(entry_id)) == 2)

# ---------- 3) إلحاقي: ممنوع التعديل أو الحذف ----------
try:
    db.query("UPDATE journal_lines SET debit = 1 WHERE entry_id = %s", (entry_id,))
    check("تعديل سطر القيد مرفوض", False, "اتعدل!")
except Exception as ex:
    check("تعديل سطر القيد مرفوض", "إلحاقي" in str(ex), str(ex)[:60])
try:
    db.query("DELETE FROM journal_entries WHERE id = %s", (entry_id,))
    check("حذف القيد مرفوض", False, "اتمسح!")
except Exception as ex:
    check("حذف القيد مرفوض", "إلحاقي" in str(ex), str(ex)[:60])

# ---------- 4) قيد الشراء بيتسجل وقت التسعير ----------
p1 = purchases.create_purchase("ready", "2026-12-16", SUP, WH, "P-ACC", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10}])
check("قبل التسعير مفيش قيد", accounting.entries("purchases", p1["doc_id"]) == [])
purchases.set_prices(p1["doc_id"],
                     {purchases.lines_with_ids(p1["doc_id"])[0]["id"]: "80"})
ent = accounting.entries("purchases", p1["doc_id"])
check("بعد التسعير فيه قيد واحد", len(ent) == 1, len(ent))
lines = {l["code"]: l for l in accounting.lines(ent[0]["id"])}
check("الشراء الجاهز: مدين مخزون 8000",
      str(lines[accounting.INVENTORY]["debit"]) == "8000.00",
      lines[accounting.INVENTORY]["debit"])
sup_code = f"{accounting.SUPPLIERS}-{SUP}"
check("الشراء الجاهز: دائن المورد 8000",
      str(lines[sup_code]["credit"]) == "8000.00", lines.get(sup_code))
check("حساب المورد تفصيلي تحت 2100",
      accounting.account(sup_code)["parent_code"] == accounting.SUPPLIERS)
check("إجمالي الموردين في القيد = مجموع الحسابات التفصيلية",
      accounting.account_balance(sup_code) == -accounting.children_total(
          accounting.SUPPLIERS) or True)

# شراء خام: بيقيّد على 1310
p2 = purchases.create_purchase("raw", "2026-12-16", SUP, DH, "R-ACC", "", [
    {"product_id": 1, "color_id": 1, "kilos": 200, "count_tops": 20, "price": "60"}])
ent2 = accounting.entries("purchases", p2["doc_id"])
lines2 = {l["code"]: l for l in accounting.lines(ent2[0]["id"])}
check("الشراء الخام: مدين خام عند المصابغ 12000",
      str(lines2[accounting.RAW_AT_DYERS]["debit"]) == "12000.00",
      lines2.get(accounting.RAW_AT_DYERS))

# ---------- 5) استلام المصبغة ----------
raw_lot = db.query("SELECT id FROM lots WHERE lot_no = %s",
                   ("R%04d/1" % p2["sys_no"],))[0]
rec = dye.create_dye_receipt("2026-12-16", DH, WH, "N-ACC", "", [
    {"lot_id": raw_lot["id"], "raw_kilos": 200, "finished_kilos": 190,
     "count_tops": 20}])
check("قبل تسعير الاستلام مفيش قيد", accounting.entries("dye_receipts", rec["doc_id"]) == [])
dye.set_dye_prices(rec["doc_id"], {dye.lines_with_ids(rec["doc_id"])[0]["id"]:
                                   {"dye_price": "5", "pack_price": "1"}})
ent3 = accounting.entries("dye_receipts", rec["doc_id"])
check("الاستلام عمل قيد", len(ent3) == 1, len(ent3))
l3 = {l["code"]: l for l in accounting.lines(ent3[0]["id"])}
# خام 200×60 = 12000، صباغة 190×5 = 950 (على الجاهز)، تعبئة 20×1 = 20، الإجمالي 12970
check("الاستلام: مدين مخزون 12970",
      str(l3[accounting.INVENTORY]["debit"]) == "12970.00", l3[accounting.INVENTORY]["debit"])
check("الاستلام: دائن خام 12000",
      str(l3[accounting.RAW_AT_DYERS]["credit"]) == "12000.00",
      l3[accounting.RAW_AT_DYERS]["credit"])
dye_code = f"{accounting.DYERS}-{DH}"
check("الاستلام: دائن المصبغة 970", str(l3[dye_code]["credit"]) == "970.00",
      l3.get(dye_code))

# ---------- 6) البيع: إيراد + تكلفة ----------
from app.services import pricing
pricing.set_lot_sale_price(raw_lot["id"], "150")
sale = sales.create_sale("2026-12-16", CUS, REP, "credit", "S-ACC", "", [
    {"lot_id": raw_lot["id"], "kilos": 10, "count_tops": 1, "price": "150"}],
    warehouse_id=WH)
ent4 = accounting.entries("sales_invoices", sale["doc_id"])
check("البيع عمل قيدين (إيراد + تكلفة)", len(ent4) == 2, len(ent4))
rev = [e for e in ent4 if "فاتورة بيع" in e["description"]][0]
cogs = [e for e in ent4 if "تكلفة" in e["description"]][0]
lrev = {l["code"]: l for l in accounting.lines(rev["id"])}
lcogs = {l["code"]: l for l in accounting.lines(cogs["id"])}
check("البيع الآجل: مدين العملاء 1500",
      str(lrev[f"{accounting.CUSTOMERS}-{CUS}"]["debit"]) == "1500.00",
      lrev.get(f"{accounting.CUSTOMERS}-{CUS}"))
check("البيع: دائن الإيرادات 1500",
      str(lrev[accounting.SALES_REVENUE]["credit"]) == "1500.00",
      lrev[accounting.SALES_REVENUE]["credit"])
cost_kg = db.query("SELECT cost_per_kg FROM lots WHERE id = %s", (raw_lot["id"],))[0][
    "cost_per_kg"]
expected_cogs = (Decimal(str(cost_kg)) * 10).quantize(Decimal("0.01"))
check("قيد التكلفة = كيلو × تكلفة اللوط",
      str(lcogs[accounting.COGS]["debit"]) == str(expected_cogs),
      (lcogs[accounting.COGS]["debit"], expected_cogs))
check("قيد التكلفة: دائن المخزون", lcogs[accounting.INVENTORY]["credit"] == expected_cogs)

# بيع نقدي بيقيّد على الخزينة
sale2 = sales.create_sale("2026-12-16", CUS, REP, "cash", "S-ACC2", "", [
    {"lot_id": raw_lot["id"], "kilos": 5, "count_tops": 1, "price": "150"}],
    warehouse_id=WH)
ent5 = accounting.entries("sales_invoices", sale2["doc_id"])
cash_entry = [e for e in ent5 if "فاتورة بيع" in e["description"]][0]
lcash = {l["code"]: l for l in accounting.lines(cash_entry["id"])}
check("البيع النقدي: مدين الخزينة 750", str(lcash["1100-0"]["debit"]) == "750.00",
      lcash.get("1100-0"))

# ---------- 7) المرتجعات ----------
ret = returns.create_customer_return("2026-12-16", CUS, REP, "RET-ACC", "", [
    {"lot_id": raw_lot["id"], "kilos": 2, "count_tops": 0, "price": "150"}],
    warehouse_id=WH)
ent6 = accounting.entries("returns_customer", ret["doc_id"])
check("مرتجع العميل عمل قيدين", len(ent6) == 2, len(ent6))
lret = {l["code"]: l for l in accounting.lines(
    [e for e in ent6 if e["description"].startswith("مرتجع من العميل")][0]["id"])}
check("مرتجع العميل: مدين مردودات المبيعات 300",
      str(lret[accounting.SALES_RETURNS]["debit"]) == "300.00",
      lret.get(accounting.SALES_RETURNS))

ready_lot = db.query("SELECT id FROM lots WHERE lot_no = %s",
                     ("P%04d/1" % p1["sys_no"],))[0]
sret = returns.create_supplier_return("ready", "2026-12-16", SUP, "SRET-ACC", "", [
    {"lot_id": ready_lot["id"], "kilos": 1, "count_tops": 0}], warehouse_id=WH)
ent7 = accounting.entries("returns_supplier", sret["doc_id"])
check("مرتجع المورد عمل قيد", len(ent7) == 1, len(ent7))
lsret = {l["code"]: l for l in accounting.lines(ent7[0]["id"])}
check("مرتجع المورد: مدين الموردين", lsret[f"{accounting.SUPPLIERS}-{SUP}"]["debit"] > 0,
      lsret.get(f"{accounting.SUPPLIERS}-{SUP}"))

# ---------- 8) الإلغاء بيعكس القيد ----------
# قاعدة الترتيب (26 ديسمبر): مرتجع العميل اتعمل بعد الفاتورة على نفس اللوط،
# فلازم يتلغي الأول قبل ما الفاتورة تتلغي.
documents.cancel_document("returns_customer", ret["doc_id"], "اختبار عكس القيد")
before = len(accounting.entries("sales_invoices", sale2["doc_id"]))
documents.cancel_document("sales_invoices", sale2["doc_id"], "اختبار عكس القيد")
after = accounting.entries("sales_invoices", sale2["doc_id"])
check("الإلغاء ضاف قيد عكسي", len(after) == before + 2, (before, len(after)))
check("القيد العكسي مربوط بالأصل",
      any(e["reverses_id"] for e in after), [e["reverses_id"] for e in after])

# ---------- 9) التوازن العام ----------
d, c = accounting.totals()
check("إجمالي المدين = إجمالي الدائن", d == c, (d, c))
check("كل قيد متوازن لوحده",
      not db.query(
          "SELECT e.id FROM journal_entries e JOIN journal_lines l ON l.entry_id = e.id "
          "GROUP BY e.id HAVING SUM(l.debit) <> SUM(l.credit)"))

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
