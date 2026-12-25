"""التكلفة المضافة: توزيعها بين الرصيد والمباع، ووصولها للوطات الفرعية، والطرف المستحق.

مراجعة 25 ديسمبر:
• بند 8: الإضافة كانت بتتحمل كلها على المخزون حتى لو جزء من اللوط اتباع،
  فحساب المخزون يزيد أكتر من قيمة اللي في المخزن فعلاً.
• بند 16: الإضافة ما كانتش بتوصل للوطات المقسومة بالتحويل.
• بند 20: كل تكلفة مضافة كانت بتتحمل على المصبغة، من غير اختيار المورد أو الخزينة.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db
from app.services import (accounting, codes, context, dye, pricing, purchases,
                          sales, small_ops, transfers)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def bal(code):
    return Decimal(str(accounting.account_balance(code)))


def lot_cost(lot_id):
    return Decimal(str(db.query("SELECT cost_per_kg FROM lots WHERE id = %s",
                                (lot_id,))[0]["cost_per_kg"]))


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
context.set_user(auth.login("admin", "admin"))

SUP, DH, WH, WH2 = 1, 1, 1, 2

# خام 90 كيلو × 50 = 4,500 + أجرة صباغة 900 = 5,400 ÷ 90 = 60 للكيلو
raw = purchases.create_purchase("raw", "2026-12-10", SUP, DH, "AC-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 90, "count_tops": 9}])
purchases.set_prices(raw["doc_id"],
                     {r["id"]: "50" for r in purchases.lines_with_ids(raw["doc_id"])})
lot = db.query("SELECT id FROM lots WHERE lot_no = %s",
               ("R%04d/1" % raw["sys_no"],))[0]["id"]
rec = dye.create_dye_receipt("2026-12-11", DH, WH, "AC-N1", "", [
    {"lot_id": lot, "raw_kilos": 90, "finished_kilos": 90, "count_tops": 9,
     "color_id": 1}])
line = dye.lines_with_ids(rec["doc_id"])[0]
dye.set_dye_prices(rec["doc_id"], {line["id"]: {"dye_price": "10", "pack_price": "0"}})
check("تكلفة الكيلو 60", lot_cost(lot) == Decimal("60.0000"), lot_cost(lot))
pricing.set_lot_sale_price(lot, "100")

cus = codes.save("customers", None, {"name": "عميل الإضافات"})
sales.create_sale("2026-12-12", cus, None, "cash", "AC-S1", "", [
    {"lot_id": lot, "kilos": 30, "count_tops": 3}], warehouse_id=WH)

base_inv, base_cogs = bal("1300"), bal("5100")
check("المخزون بعد البيع 3,600", base_inv == Decimal("3600.00"), base_inv)
check("تكلفة المبيعات 1,800", base_cogs == Decimal("1800.00"), base_cogs)
base_dyer = bal(f"2200-{DH}")

# ---------- 1) إضافة 900 على لوط اتباع منه 30 من 90 ----------
res = small_ops.add_costs("2026-12-13", rec["doc_id"], "إضافات",
                          [{"kind": "additions", "amount": Decimal("900")}])
check("التحديث اتحفظ", res["doc_id"] is not None)
check("تكلفة الكيلو بقت 70", lot_cost(lot) == Decimal("70.0000"), lot_cost(lot))
check("المخزون زاد 600 بس (حصته من الإضافة)",
      bal("1300") == base_inv + Decimal("600.00"), bal("1300"))
check("فرق المباع (300) اتحمل على تكلفة المبيعات",
      bal("5100") == base_cogs + Decimal("300.00"), bal("5100"))
check("مستحق المصبغة زاد 900",
      bal(f"2200-{DH}") == base_dyer - Decimal("900.00"), bal(f"2200-{DH}"))
sold_share = db.query(
    "SELECT COALESCE(sum(CASE WHEN a.code = '5100' THEN l.debit ELSE 0 END), 0) AS v "
    "FROM journal_lines l JOIN accounts a ON a.id = l.account_id "
    "JOIN journal_entries e ON e.id = l.entry_id "
    "WHERE e.source_type = 'dye_receipts' AND e.source_id = %s AND e.status = 'posted'",
    (rec["doc_id"],))[0]["v"]
check("القيد الساري فيه سطر 300 على 5100", Decimal(str(sold_share)) == Decimal("300.00"),
      sold_share)

# ---------- 2) الإضافة بتوصل للوط الفرعي اللي جاي من تحويل ----------
tr = transfers.create_warehouse_transfer("2026-12-13", WH, WH2, "AC-T1", "", [
    {"lot_id": lot, "kilos": 20, "count_tops": 2}])
sub = db.query("SELECT id FROM lots WHERE parent_lot_id = %s ORDER BY id DESC LIMIT 1",
               (lot,))[0]["id"]
check("التحويل عمل لوط فرعي", sub is not None)
check("اللوط الفرعي واخد تكلفة 70", lot_cost(sub) == Decimal("70.0000"), lot_cost(sub))

sales.create_sale("2026-12-14", cus, None, "cash", "AC-S2", "", [
    {"lot_id": sub, "kilos": 10, "count_tops": 1}], warehouse_id=WH2)
before_inv, before_cogs = bal("1300"), bal("5100")
res2 = small_ops.add_costs("2026-12-15", rec["doc_id"], "تجهيز",
                           [{"kind": "finishing", "amount": Decimal("300")}])
check("تكلفة اللوط الأصلي بقت 73.3333", lot_cost(lot) == Decimal("73.3333"),
      lot_cost(lot))
check("تكلفة اللوط الفرعي اتحدّثت هي كمان",
      lot_cost(sub) == Decimal("73.3333"), lot_cost(sub))
# التقرير بيقرّب كل لوط في كل مخزن لوحده: 40 كيلو في المخزن (2,933.33) +
# 10 كيلو في المخزن التاني (733.33) = 3,666.66، والقيد بيمشي وراه بالقرش.
check("المخزون زاد 166.66 (50 كيلو من 90، تقريب كل مخزن لوحده)",
      bal("1300") == before_inv + Decimal("166.66"), bal("1300"))
check("تكلفة المبيعات بقت 2,933.34 (تكملة الإضافة بعد حصة المخزون)",
      bal("5100") == Decimal("2933.34"), bal("5100"))
check("قيمة اللي في المخزن = الرصيد (50 × 73.3333)",
      abs((Decimal("50") * lot_cost(lot)).quantize(Decimal("0.01")) - bal("1300"))
      <= Decimal("0.01"), (Decimal("50") * lot_cost(lot), bal("1300")))
check("مستحق المصبغة بقى 2,100 (900 أجرة + 1,200 إضافات)",
      bal(f"2200-{DH}") == Decimal("-2100.00"), bal(f"2200-{DH}"))

# ---------- 3) اختيار الطرف المستحق ----------
base_sup = bal(f"2100-{SUP}")
res3 = small_ops.add_costs("2026-12-16", rec["doc_id"], "على المورد",
                           [{"kind": "additions", "amount": Decimal("90")}],
                           party_type="supplier", party_id=SUP)
check("الإضافة على المورد اتسجلت", res3["party_type"] == "supplier", res3)
check("مستحق المورد زاد 90",
      bal(f"2100-{SUP}") == base_sup - Decimal("90.00"), bal(f"2100-{SUP}"))
check("مستحق المصبغة ما اتغيرش في التحديث ده (الإضافة على المورد)",
      bal(f"2200-{DH}") == Decimal("-2100.00"), bal(f"2200-{DH}"))

tre = codes.save("treasuries", None, {"name": "خزينة الإضافات", "kind": "cash"})
base_cash = bal(f"1100-{tre}")
res4 = small_ops.add_costs("2026-12-17", rec["doc_id"], "دفع نقدي",
                           [{"kind": "packing", "amount": Decimal("45")}],
                           party_type="treasury", party_id=tre)
check("الإضافة على الخزينة اتسجلت", res4["party_type"] == "treasury", res4)
check("الخزينة قلت 45", bal(f"1100-{tre}") == base_cash - Decimal("45.00"),
      bal(f"1100-{tre}"))

try:
    small_ops.add_costs("2026-12-17", rec["doc_id"], "", 
                        [{"kind": "packing", "amount": Decimal("10")}],
                        party_type="customer", party_id=1)
    check("طرف مش مسموح بيترفض", False)
except Exception as ex:
    check("طرف مش مسموح بيترفض", "الطرف" in str(ex), str(ex)[:60])
try:
    small_ops.add_costs("2026-12-17", rec["doc_id"], "",
                        [{"kind": "packing", "amount": Decimal("10")}],
                        party_type="supplier", party_id=None)
    check("مورد من غير اختيار بيترفض", False)
except Exception as ex:
    check("مورد من غير اختيار بيترفض", "اختار الطرف" in str(ex), str(ex)[:60])

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات التكلفة المضافة نجحت.")
