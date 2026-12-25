"""المصبغة بتتحسب عليها أجورها بس — مش قيمة القماش الخام.

مراجعة 25 ديسمبر، بند 2: سعر الخام كان بيتقرا من سطر أمر الشراء، والباقي من
استلام جزئي مالوش سطر شراء، فكان بيتحسب صفر: رصيد المصبغة 2,200 بدل 200،
و2,000 عالقة في 1310.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db, demo_seed
from app.services import accounting, codes, context, dye, purchases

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
DH = codes.save("dyehouses", None, {"name": "مصبغة الخام الجزئي"})

raw_before = accounting.account_balance(accounting.RAW_AT_DYERS)
raw = purchases.create_purchase("raw", TODAY, 1, DH, "DYE-R1", "", [
    {"product_id": 1, "kilos": 100, "count_tops": 10}])
ln = purchases.lines_with_ids(raw["doc_id"])[0]
purchases.set_prices(raw["doc_id"], {ln["id"]: "50"})
lot = ln["lot_id"]
dye_before = accounting.account_balance(f"{accounting.DYERS}-{DH}")

# استلام 60 كيلو، ثم الباقي (40) لوط فرعي مالوش سطر شراء
dye.create_dye_receipt(TODAY, DH, WH, "DYE-N1", "", [
    {"lot_id": lot, "raw_kilos": 60, "finished_kilos": 54, "count_tops": 6,
     "dye_price": "2", "pack_price": "0"}])
rem = db.query("SELECT id FROM lots WHERE parent_lot_id = %s", (lot,))[0]["id"]
dye.create_dye_receipt(TODAY, DH, WH, "DYE-N2", "", [
    {"lot_id": rem, "raw_kilos": 40, "finished_kilos": 36, "count_tops": 4,
     "dye_price": "2", "pack_price": "0"}])

dye_bal = accounting.account_balance(f"{accounting.DYERS}-{DH}") - dye_before
check("رصيد المصبغة = أجور الصباغة على الجاهز (54×2 + 36×2 = 180)",
      dye_bal == Decimal("-180.00"), dye_bal)
raw_bal = accounting.account_balance(accounting.RAW_AT_DYERS) - raw_before
check("حساب الخام عند المصابغ 1310 اتقفل (صفر)",
      raw_bal == Decimal("0.00"), raw_bal)

ent = accounting.entries("dye_receipts", db.query(
    "SELECT id FROM dye_receipts ORDER BY id DESC LIMIT 1")[0]["id"])
check("الاستلام التاني عمل قيد", len(ent) == 1, len(ent))
lines = {l["code"]: l for l in accounting.lines(ent[0]["id"])}
check("مدين المخزون = 40×50 + 36×2 = 2,072",
      str(lines[accounting.INVENTORY]["debit"]) == "2072.00",
      lines[accounting.INVENTORY]["debit"])
check("دائن الخام = 2,000", str(lines[accounting.RAW_AT_DYERS]["credit"]) == "2000.00",
      lines[accounting.RAW_AT_DYERS]["credit"])
check("دائن المصبغة = 72 بس",
      str(lines[f"{accounting.DYERS}-{DH}"]["credit"]) == "72.00",
      lines.get(f"{accounting.DYERS}-{DH}"))

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات قيمة الخام عند المصبغة نجحت.")
