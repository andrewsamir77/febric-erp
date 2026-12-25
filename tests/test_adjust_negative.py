"""التسوية بالنقص ما تتعداش المتاح — لأي مستخدم، حتى المدير.

مراجعة 25 ديسمبر، بند 18: المدير كان يقدر ينزّل المخزون تحت الصفر بتسوية.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db, demo_seed
from app.errors import BusinessError
from app.services import adjustment, context, purchases

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def refused(fn, *a, **k):
    try:
        fn(*a, **k)
        return None
    except BusinessError as ex:
        return ex


db.init_schema()
demo_seed.seed()
context.set_user(auth.login("admin", "admin"))
WH = db.query("SELECT id FROM warehouses ORDER BY id LIMIT 1")[0]["id"]

p = purchases.create_purchase("ready", "2026-12-20", 1, WH, "ADJ-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 20, "count_tops": 2,
     "price": 50, "sale_price": 90}])
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
               (p["doc_id"],))[0]["lot_id"]

err = refused(adjustment.create, "2026-12-21", WH, "decrease", "stocktake", "",
              "اختبار", [{"lot_id": lot, "kilos": Decimal("25")}])
check("نقص أكبر من المتاح مرفوض للمدير", err is not None, err)
bal = db.query("SELECT kilos FROM stock_balances WHERE lot_id = %s", (lot,))[0]["kilos"]
check("والمخزون ما نزلش تحت الصفر", Decimal(str(bal)) == Decimal("20.000"), bal)

res = adjustment.create("2026-12-21", WH, "decrease", "stocktake", "", "جرد",
                        [{"lot_id": lot, "kilos": Decimal("20")}])
check("نقص بالمتاح بالظبط شغال", res["doc_id"] is not None)
bal2 = db.query("SELECT kilos FROM stock_balances WHERE lot_id = %s", (lot,))[0]["kilos"]
check("والمخزون بقى صفر", Decimal(str(bal2)) == Decimal("0"), bal2)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات التسوية السالبة نجحت.")
