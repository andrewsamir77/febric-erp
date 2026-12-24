"""اللوط المصبوغ والافتتاحي لازم يقدروا ياخدوا سعر بيع من شاشة تسعير الجاهز.

مراجعة 25 ديسمبر، بند 22: قايمة تسعير الجاهز كانت بتعرض أوامر شراء الجاهز بس،
فاللوط الجاي من الصباغة أو من رصيد افتتاحي عمره ما اتحدد له سعر بيع — ومع بند
10 كان بيتباع بالتكلفة.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db, demo_seed
from app.services import codes, context, dye, pricing, purchases, sales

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
CUS = db.query("SELECT id FROM customers ORDER BY id LIMIT 1")[0]["id"]
DH = codes.save("dyehouses", None, {"name": "مصبغة تسعير اللوط"})

raw = purchases.create_purchase("raw", TODAY, 1, DH, "QL-R1", "", [
    {"product_id": 1, "kilos": 100, "count_tops": 10}])
ln = purchases.lines_with_ids(raw["doc_id"])[0]
purchases.set_prices(raw["doc_id"], {ln["id"]: "50"})
lot = ln["lot_id"]
rec = dye.create_dye_receipt(TODAY, DH, WH, "QL-N1", "", [
    {"lot_id": lot, "raw_kilos": 100, "finished_kilos": 90, "count_tops": 9,
     "dye_price": "10", "pack_price": "0"}])
dl = dye.lines_with_ids(rec["doc_id"])[0]
dye.set_dye_prices(rec["doc_id"], {dl["id"]: {"dye_price": "10", "pack_price": "0"}})

rows = pricing.queue("ready")
mine = [r for r in rows if r["doc_type"] == "lot" and r["doc_id"] == lot]
check("اللوط المصبوغ ظاهر في قايمة تسعير الجاهز", len(mine) == 1,
      [r["type_label"] for r in rows])
check("القايمة بتعرض اللوط برقمه", bool(mine) and mine[0]["sys_no"] ==
      db.query("SELECT lot_no FROM lots WHERE id = %s", (lot,))[0]["lot_no"])

pricing.set_prices("lot", lot, {}, {lot: "120"})
sp = db.query("SELECT sale_price FROM lots WHERE id = %s", (lot,))[0]["sale_price"]
check("سعر البيع اتحدد من القايمة", Decimal(str(sp)) == Decimal("120.0000"), sp)
rows2 = pricing.queue("ready")
check("اللوط خرج من القايمة بعد ما اتسعر",
      not any(r["doc_type"] == "lot" and r["doc_id"] == lot for r in rows2))

res = sales.create_sale(TODAY, CUS, None, "cash", "QL-S1", "", [
    {"lot_id": lot, "kilos": 10, "count_tops": 1}], warehouse_id=WH)
price = db.query("SELECT price FROM sales_invoice_lines ORDER BY id DESC LIMIT 1")[0]["price"]
check("البيع بقى بسعر البيع 120 (مش التكلفة)",
      Decimal(str(price)) == Decimal("120.0000"), price)
check("وإجمالي الفاتورة 1,200", Decimal(str(res["total"])) == Decimal("1200.00"), res)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات تسعير اللوط نجحت.")
