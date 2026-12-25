"""أساس أجر الصباغة خاصية المصبغة، مش اختيار في كل إذن.

قرار العميل (٢٥ ديسمبر، عبر أندرو): مفيش قاعدة واحدة — كل مصبغة ليها طريقتها،
فيه بتحاسب على الكيلو الخام وفيه على الجاهز (الأقل بسبب الهالك).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db, demo_seed
from app.services import codes, context, dye, purchases

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
demo_seed.seed()
context.set_user(auth.login("admin", "admin"))
WH = db.query("SELECT id FROM warehouses ORDER BY id LIMIT 1")[0]["id"]

dh_raw = codes.save("dyehouses", None, {"name": "مصبغة على الخام",
                                        "dye_basis": "raw"})
dh_ready = codes.save("dyehouses", None, {"name": "مصبغة على الجاهز"})

check("أساس المصبغة بيتقرا من السجل", dye.dyehouse_basis(dh_raw) == "raw",
      dye.dyehouse_basis(dh_raw))
check("والمصبغة اللي مش محددة بتشتغل على الجاهز",
      dye.dyehouse_basis(dh_ready) == "ready", dye.dyehouse_basis(dh_ready))


def receipt(dh, serial):
    p = purchases.create_purchase("raw", "2026-12-20", 1, dh, "DB-" + serial, "", [
        {"product_id": 1, "kilos": 100, "count_tops": 10}])
    ln = purchases.lines_with_ids(p["doc_id"])[0]
    purchases.set_prices(p["doc_id"], {ln["id"]: "50"})
    rec = dye.create_dye_receipt("2026-12-21", dh, WH, serial, "", [
        {"lot_id": ln["lot_id"], "raw_kilos": 100, "finished_kilos": 80,
         "count_tops": 8, "dye_price": "10", "pack_price": "0"}])
    row = db.query("SELECT receipt_basis FROM dye_receipts WHERE id = %s",
                   (rec["doc_id"],))[0]
    return rec, row["receipt_basis"]


rec1, basis1 = receipt(dh_raw, "DB-R1")
check("إذن المصبغة «على الخام» اتسجل على الخام", basis1 == "raw", basis1)
rec2, basis2 = receipt(dh_ready, "DB-R2")
check("وإذن المصبغة التانية اتسجل على الجاهز", basis2 == "ready", basis2)

cost_raw = db.query("SELECT cost_per_kg FROM dye_receipt_lines WHERE doc_id = %s",
                    (rec1["doc_id"],))[0]["cost_per_kg"]
cost_ready = db.query("SELECT cost_per_kg FROM dye_receipt_lines WHERE doc_id = %s",
                      (rec2["doc_id"],))[0]["cost_per_kg"]
# المقام دايمًا الكيلو الجاهز بعد الهالك؛ الأساس بيحدد الكيلو اللي
# بتتحسب عليه أجرة الصباغة بس (قرار العميل ٢٥ ديسمبر).
check("على الخام: الأجرة على ١٠٠ خام والمقام ٨٠ جاهز (6,000 ÷ 80)",
      Decimal(str(cost_raw)) == Decimal("75.0000"), cost_raw)
check("وعلى الجاهز: الأجرة على ٨٠ جاهز والمقام ٨٠ (5,800 ÷ 80)",
      Decimal(str(cost_ready)) == Decimal("72.5000"), cost_ready)

p3 = purchases.create_purchase("raw", "2026-12-20", 1, dh_raw, "DB-R3", "", [
    {"product_id": 1, "kilos": 100, "count_tops": 10}])
ln3 = purchases.lines_with_ids(p3["doc_id"])[0]
purchases.set_prices(p3["doc_id"], {ln3["id"]: "50"})
rec3 = dye.create_dye_receipt("2026-12-21", dh_raw, WH, "DB-R3", "", [
    {"lot_id": ln3["lot_id"], "raw_kilos": 100, "finished_kilos": 80,
     "count_tops": 8, "dye_price": "10", "pack_price": "0"}], basis="ready")
b3 = db.query("SELECT receipt_basis FROM dye_receipts WHERE id = %s",
              (rec3["doc_id"],))[0]["receipt_basis"]
check("الإذن يقدر يغيّر أساس المصبغة لو احتاج", b3 == "ready", b3)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات أساس الصباغة نجحت.")
