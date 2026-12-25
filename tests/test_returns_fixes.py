"""المرتجعات: بند 4 (النقدي رصيد للعميل)، بند 5 (سعر الفاتورة)، بند 19 (سعر الشراء)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db
from app.services import (accounting, cash, codes, context, dye, purchases,
                          returns, revaluation, sales)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def bal(code):
    return Decimal(str(accounting.account_balance(code)))


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
context.set_user(auth.login("admin", "admin"))
SUP, DH, WH = 1, 1, 1

# ---------- بند 5: سعر المرتجع من الفاتورة ----------
p = purchases.create_purchase("ready", "2026-12-10", SUP, WH, "RF-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 50, "count_tops": 5,
     "price": 60, "sale_price": 100}])
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
               (p["doc_id"],))[0]["lot_id"]
cus = codes.save("customers", None, {"name": "عميل المرتجع"})
sales.create_sale("2026-12-11", cus, None, "credit", "RF-S1", "", [
    {"lot_id": lot, "kilos": 10, "count_tops": 1, "price": 120}], warehouse_id=WH)
# سعر اللوط اتغير بعد البيع — المرتجع لازم يفضل بسعر الفاتورة (120)
db.query("UPDATE lots SET sale_price = 140 WHERE id = %s", (lot,))
base_cus = bal(f"1200-{cus}")
base_cash = bal("1100-1")
ret = returns.create_customer_return("2026-12-12", cus, None, "RF-R1", "", [
    {"lot_id": lot, "kilos": 4, "count_tops": 0}], warehouse_id=WH)
line = db.query("SELECT price, sale_line_id FROM return_customer_lines "
                "WHERE doc_id = %s", (ret["doc_id"],))[0]
check("المرتجع بسعر الفاتورة (120) مش سعر اللوط الحالي (140)",
      Decimal(str(line["price"])) == Decimal("120.0000"), line["price"])
check("سطر المرتجع مربوط بسطر الفاتورة", line["sale_line_id"] is not None, line)
check("إجمالي المرتجع 480", Decimal(str(ret["total"])) == Decimal("480.00"), ret["total"])

# ---------- بند 4: النقدي رصيد للعميل مش خزينة ----------
check("الخزينة ما اتلمستش من المرتجع", bal("1100-1") == base_cash, bal("1100-1"))
after_ret = bal(f"1200-{cus}")
check("رصيد العميل اتغير 480 في اتجاه إنه بقى له",
      abs(after_ret - base_cus) == Decimal("480.00"),
      (base_cus, after_ret))

# السداد بسند صرف من الخزينة
tre = codes.save("treasuries", None, {"name": "خزينة السداد", "kind": "cash"})
before = bal(f"1100-{tre}")
cash.create_payment("2026-12-13", "customer", cus, Decimal("480"), "cash", tre)
check("سند الصرف قلل الخزينة 480", bal(f"1100-{tre}") == before - Decimal("480.00"),
      bal(f"1100-{tre}"))
check("رصيد العميل رجع زي الأول بعد السداد",
      abs(bal(f"1200-{cus}") - base_cus) < Decimal("0.01"), bal(f"1200-{cus}"))

# ---------- بند 19: مرتجع المورد بسعر الشراء ----------
pr = purchases.create_purchase("ready", "2026-12-10", SUP, WH, "RF-2", "", [
    {"product_id": 1, "color_id": 2, "kilos": 30, "count_tops": 3,
     "price": 60, "sale_price": 100}])
rlot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                (pr["doc_id"],))[0]["lot_id"]
# تقييم يرفع تكلفة اللوط لـ 70 (المورد ما طلبش الزيادة دي)
revaluation.create("2026-12-11", WH, "تقييم", [{"lot_id": rlot, "new_cost": Decimal("70")}])
base_sup = bal(f"2100-{SUP}")
base_5200 = bal("5200")
sret = returns.create_supplier_return("ready", "2026-12-12", SUP, "RF-RS1", "", [
    {"lot_id": rlot, "kilos": 10, "count_tops": 1}], warehouse_id=WH)
check("مرتجع المورد بسعر الشراء 60 (مش 70)",
      Decimal(str(sret["total"])) == Decimal("600.00"), sret["total"])
check("المورد اتخصم منه 600 بس",
      bal(f"2100-{SUP}") == base_sup + Decimal("600.00"), bal(f"2100-{SUP}"))
check("الفرق 100 على 5200",
      bal("5200") == base_5200 + Decimal("100.00"), bal("5200"))

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات المرتجعات نجحت.")
