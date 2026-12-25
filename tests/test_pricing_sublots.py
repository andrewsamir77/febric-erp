"""التسعير بيحدّث اللوطات الفرعية اللي اتقسمت قبل التسعير.

مراجعة 25 ديسمبر، بند 11: لو حّولت جزء من لوط غير مسعّر ثم سعّرت الشراء،
الجزء المتحوّل كان يفضل بلا تكلفة.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db, demo_seed
from app.services import codes, context, purchases, transfers

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
demo_seed.seed()
context.set_user(auth.login("admin", "admin"))
DH2 = codes.save("dyehouses", None, {"name": "مصبغة التحويل قبل التسعير"})

p = purchases.create_purchase("raw", "2026-12-20", 1, 1, "SUB-1", "", [
    {"product_id": 1, "kilos": 100, "count_tops": 10}])
ln = purchases.lines_with_ids(p["doc_id"])[0]
lot = ln["lot_id"]

transfers.create_dye_transfer("2026-12-21", 1, DH2, "SUB-T1", "", [
    {"lot_id": lot, "kilos": 40, "count_tops": 4}])
sub = db.query("SELECT id, cost_per_kg FROM lots WHERE parent_lot_id = %s",
               (lot,))[0]
check("اللوط الفرعي اتقسم قبل التسعير", sub["id"] is not None)

purchases.set_prices(p["doc_id"], {ln["id"]: "55"})
parent_cost = db.query("SELECT cost_per_kg FROM lots WHERE id = %s", (lot,))[0]
sub_cost = db.query("SELECT cost_per_kg FROM lots WHERE id = %s", (sub["id"],))[0]
check("تكلفة اللوط الأصلي اتحددت",
      Decimal(str(parent_cost["cost_per_kg"])) == Decimal("55.0000"),
      parent_cost["cost_per_kg"])
check("وتكلفة اللوط الفرعي ورثتها",
      Decimal(str(sub_cost["cost_per_kg"])) == Decimal("55.0000"),
      sub_cost["cost_per_kg"])

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات تسعير اللوطات الفرعية نجحت.")
