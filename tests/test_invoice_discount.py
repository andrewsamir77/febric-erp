"""بند 14 (النص التاني): خصم على إجمالي الفاتورة على حساب 4300 لوحده."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db
from app.services import accounting, codes, context, extra_reports, purchases, sales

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
SUP, WH = 1, 1

p = purchases.create_purchase("ready", "2026-12-10", SUP, WH, "DS-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 50, "count_tops": 5,
     "price": 60, "sale_price": 100}])
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
               (p["doc_id"],))[0]["lot_id"]
cus = codes.save("customers", None, {"name": "عميل الخصم"})
base_rev, base_disc = bal("4100"), bal("4300")
base_cus = bal(f"1200-{cus}")

r = sales.create_sale("2026-12-11", cus, None, "credit", "DS-S1", "", [
    {"lot_id": lot, "kilos": 10, "count_tops": 1, "price": 100}], warehouse_id=WH,
    discount=Decimal("150"))
check("الإجمالي قبل الخصم 1,000", Decimal(str(r["gross"])) == Decimal("1000.00"), r)
check("الخصم 150", Decimal(str(r["discount"])) == Decimal("150.00"), r)
check("صافي الفاتورة 850", Decimal(str(r["total"])) == Decimal("850.00"), r)
check("الإيراد اتقيد إجمالي 1,000",
      abs((bal("4100") - base_rev)) == Decimal("1000.00"), bal("4100"))
check("الخصم اتقيد على 4300 لوحده",
      bal("4300") - base_disc == Decimal("150.00"), bal("4300"))
check("رصيد العميل بالصافي 850",
      abs((bal(f"1200-{cus}") - base_cus)) == Decimal("850.00"), bal(f"1200-{cus}"))
row = db.query("SELECT total, gross_total, discount FROM sales_invoices WHERE id = %s",
               (r["doc_id"],))[0]
check("الفاتورة محفوظة بالإجمالي والخصم والصافي",
      (Decimal(str(row["gross_total"])), Decimal(str(row["discount"])),
       Decimal(str(row["total"]))) == (Decimal("1000.00"), Decimal("150.00"),
                                       Decimal("850.00")), dict(row))
prof = extra_reports.customer_profits("2026-12-01", "2026-12-31", cus)
mine = [x for x in prof["rows"] if "عميل الخصم" in str(x[0])][0]
check("تقرير الربح بيحسب الصافي (850) ناقص التكلفة (600) = 250",
      str(mine[4]).startswith("250"), mine)
check("والتقرير بيوري الخصم في عمود لوحده", str(mine[6]).startswith("150"), mine)

try:
    sales.create_sale("2026-12-12", cus, None, "credit", "DS-S2", "", [
        {"lot_id": lot, "kilos": 1, "count_tops": 1, "price": 100}], warehouse_id=WH,
        discount=Decimal("5000"))
    check("خصم أكبر من الفاتورة بيترفض", False)
except Exception as ex:
    check("خصم أكبر من الفاتورة بيترفض", "أكبر من" in str(ex), str(ex)[:50])

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات الخصم نجحت.")
