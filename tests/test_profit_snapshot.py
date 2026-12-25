"""تقارير الربح بتستخدم التكلفة اللي كانت وقت البيع.

مراجعة 25 ديسمبر، بند 27: تقرير أرباح العملاء كان بيضرب الكمية في تكلفة اللوط
الحالية، فلما التكلفة تتغير بعد كده أرقام الفترات القديمة بتتغير.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db, demo_seed
from app.services import (codes, context, extra_reports, purchases, revaluation,
                          sales)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
demo_seed.seed()
context.set_user(auth.login("admin", "admin"))
WH = db.query("SELECT id FROM warehouses ORDER BY id LIMIT 1")[0]["id"]
CUS = codes.save("customers", None, {"name": "عميل الربح"})

p = purchases.create_purchase("ready", "2026-12-10", 1, WH, "PS-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10,
     "price": 80, "sale_price": 150}])
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
               (p["doc_id"],))[0]["lot_id"]
sales.create_sale("2026-12-12", CUS, None, "cash", "PS-S1", "", [
    {"lot_id": lot, "kilos": 10, "count_tops": 1}], warehouse_id=WH)

line_cost = db.query("SELECT cost_per_kg FROM sales_invoice_lines "
                     "ORDER BY id DESC LIMIT 1")[0]["cost_per_kg"]
check("التكلفة اتحفظت على سطر البيع",
      Decimal(str(line_cost)) == Decimal("80.0000"), line_cost)

before = extra_reports.customer_profits("2026-12-01", "2026-12-31", CUS)
row_before = [r for r in before["rows"] if "عميل الربح" in str(r[0])][0]
check("التكلفة في التقرير 800", str(row_before[3]).startswith("800"), row_before)
check("والربح 700", str(row_before[4]).startswith("700"), row_before)

revaluation.create("2026-12-20", WH, "تقييم", [{"lot_id": lot, "new_cost": Decimal("120")}])
after = extra_reports.customer_profits("2026-12-01", "2026-12-31", CUS)
row_after = [r for r in after["rows"] if "عميل الربح" in str(r[0])][0]
check("تقرير الفترة القديمة ما اتغيرش بعد تغيير تكلفة اللوط",
      row_after[3] == row_before[3], (row_before[3], row_after[3]))
check("والربح زي ما هو", row_after[4] == row_before[4], (row_before[4], row_after[4]))

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات تثبيت التكلفة نجحت.")
