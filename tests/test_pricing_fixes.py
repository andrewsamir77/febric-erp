"""تسعير أمر الشراء: مفيش حركة ولا قيد غير لما المستند كله يتسعر،
وإعادة حفظ نفس الأسعار ما بتعملش قيد جديد.

مراجعة 25 ديسمبر، بندان: 3 (التسعير الجزئي بيدخل المخزون بدون قيد)
و21 (حفظ سعر البيع مرة تانية بيصفّر 1300 و2100).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db, demo_seed
from app.services import accounting, context, purchases

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
demo_seed.seed()
context.set_user(auth.login("admin", "admin"))
TODAY = "2026-12-23"
WH = db.query("SELECT id FROM warehouses ORDER BY id LIMIT 1")[0]["id"]


def stock_of(lot_id):
    rows = db.query("SELECT COALESCE(SUM(kilos), 0) AS k FROM stock_balances "
                    "WHERE lot_id = %s", (lot_id,))
    return Decimal(str(rows[0]["k"]))


def entries_of(doc_id):
    return accounting.entries("purchases", doc_id)


p = purchases.create_purchase("ready", TODAY, 1, WH, "PRC-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 10, "count_tops": 2},
    {"product_id": 1, "color_id": 2, "kilos": 10, "count_tops": 2}])
lns = purchases.lines_with_ids(p["doc_id"])
lots = [r["lot_id"] for r in lns]
inv_before = accounting.account_balance(accounting.INVENTORY)
sup_before = accounting.children_total(accounting.SUPPLIERS)

# ---------- 1) تسعير سطر واحد من سطرين ----------
purchases.set_prices(p["doc_id"], {lns[0]["id"]: "100"})
check("تسعير سطر واحد ما بيدخلش مخزون", stock_of(lots[0]) == 0, stock_of(lots[0]))
check("تسعير سطر واحد ما بيعملش قيد", entries_of(p["doc_id"]) == [],
      entries_of(p["doc_id"]))
check("وحساب المخزون ما اتغيرش",
      accounting.account_balance(accounting.INVENTORY) == inv_before)

# ---------- 2) استكمال التسعير ----------
purchases.set_prices(p["doc_id"], {lns[1]["id"]: "120"})
check("لما الأسعار تكمل: السطر الأول دخل المخزن",
      stock_of(lots[0]) == Decimal("10.000"), stock_of(lots[0]))
check("والسطر التاني كمان", stock_of(lots[1]) == Decimal("10.000"), stock_of(lots[1]))
ent = entries_of(p["doc_id"])
check("قيد واحد بس اتعمل", len(ent) == 1, len(ent))
check("المخزون زاد 2,200 مرة واحدة",
      accounting.account_balance(accounting.INVENTORY) - inv_before
      == Decimal("2200.00"),
      accounting.account_balance(accounting.INVENTORY) - inv_before)
check("الموردين زادوا 2,200 مرة واحدة",
      accounting.children_total(accounting.SUPPLIERS) - sup_before
      == Decimal("-2200.00"),
      accounting.children_total(accounting.SUPPLIERS) - sup_before)

# ---------- 3) إعادة حفظ نفس الأسعار ----------
for _ in range(2):
    purchases.set_prices(p["doc_id"], {lns[0]["id"]: "100", lns[1]["id"]: "120"})
check("إعادة الحفظ ما بتعملش قيد جديد", len(entries_of(p["doc_id"])) == 1,
      len(entries_of(p["doc_id"])))
check("وحساب المخزون زي ما هو",
      accounting.account_balance(accounting.INVENTORY) - inv_before
      == Decimal("2200.00"),
      accounting.account_balance(accounting.INVENTORY) - inv_before)
check("ورصيد المورد زي ما هو",
      accounting.children_total(accounting.SUPPLIERS) - sup_before
      == Decimal("-2200.00"),
      accounting.children_total(accounting.SUPPLIERS) - sup_before)
check("والمخزون ما اتضاعفش", stock_of(lots[0]) == Decimal("10.000"), stock_of(lots[0]))

# ---------- 4) حفظ سعر البيع بس ----------
purchases.set_prices(p["doc_id"], {}, sale_prices={lns[0]["id"]: "150"})
check("تسعير البيع بس ما بيعملش قيد", len(entries_of(p["doc_id"])) == 1,
      len(entries_of(p["doc_id"])))
sp = db.query("SELECT sale_price FROM lots WHERE id = %s", (lots[0],))[0]["sale_price"]
check("سعر البيع اتسجل", Decimal(str(sp)) == Decimal("150.0000"), sp)

# ---------- 5) تغيير التكلفة فعلاً: قيد واحد عكسي وقيد جديد ----------
purchases.set_prices(p["doc_id"], {lns[0]["id"]: "110"})
ent2 = entries_of(p["doc_id"])
check("تغيير التكلفة بيعمل قيد عكسي وقيد جديد", len(ent2) == 3, len(ent2))
check("وصافي المخزون بقى 2,300",
      accounting.account_balance(accounting.INVENTORY) - inv_before
      == Decimal("2300.00"),
      accounting.account_balance(accounting.INVENTORY) - inv_before)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات التسعير نجحت.")
