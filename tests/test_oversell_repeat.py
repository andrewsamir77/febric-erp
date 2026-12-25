"""سماحية البيع الزيادة (10 كجم) ما تتكررش مع الفواتير المتتالية.

الخطة (SALE-0086 و0090 و0092): كل فاتورة تبيع المتاح + 10، والفواتير اللي بعدها
لازم تترفض، والرصيد ما ينزلش تحت −10 كجم مهما كان عدد الفواتير.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.errors import BusinessError
from app.services import context, purchases, sales

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
context.set_user(auth.login("admin", "admin"))

pr = purchases.create_purchase("ready", "2026-12-01", 1, 1, "OS-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10,
     "price": 60, "sale_price": 100}])
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
               (pr["doc_id"],))[0]["lot_id"]


def bal():
    return Decimal(str(db.query(
        "SELECT kilos FROM stock_balances WHERE lot_id = %s AND warehouse_id = 1",
        (lot,))[0]["kilos"]))


# أول فاتورة: المتاح + 10 → تتقبل، والرصيد يبقى −10
sales.create_sale("2026-12-02", 1, None, "credit", "OS-A", "", [
    {"lot_id": lot, "kilos": 110, "count_tops": 1, "price": 100}], warehouse_id=1)
check("أول فاتورة بزيادة 10 كجم اتقبلت والرصيد −10", bal() == Decimal("-10.000"), bal())

# كل فاتورة بعد كده بنفس الزيادة لازم تترفض
for n in (2, 3, 4, 5):
    try:
        sales.create_sale("2026-12-02", 1, None, "credit", "OS-%d" % n, "", [
            {"lot_id": lot, "kilos": 10, "count_tops": 1, "price": 100}],
            warehouse_id=1)
        check("فاتورة %d بنفس الزيادة اترفضت" % n, False, "اتقبلت")
    except BusinessError as ex:
        check("فاتورة %d بنفس الزيادة اترفضت" % n, "المتاح" in str(ex), str(ex)[:60])
    check("الرصيد ما نزلش تحت −10 بعد محاولة %d" % n, bal() >= Decimal("-10"), bal())

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
