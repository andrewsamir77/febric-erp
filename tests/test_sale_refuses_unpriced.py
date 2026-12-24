"""لوط بدون سعر بيع ما بيتباعش — ومينفعش يتمّن بسعر التكلفة.

مراجعة 25 ديسمبر، بند 10 (وقرار صاحب الشغل): الكود كان بياخد
lot["sale_price"] or lot["cost_per_kg"]، فلوط مصبوغ بلا سعر بيع اتباع
بالتكلفة بإجمالي 577.78.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db, demo_seed
from app.errors import BusinessError
from app.services import context, purchases, sales, transfers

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
WH2 = db.query("SELECT id FROM warehouses ORDER BY id DESC LIMIT 1")[0]["id"]
CUS = db.query("SELECT id FROM customers ORDER BY id LIMIT 1")[0]["id"]

p = purchases.create_purchase("ready", TODAY, 1, WH, "UNP-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10}])
ln = purchases.lines_with_ids(p["doc_id"])[0]
purchases.set_prices(p["doc_id"], {ln["id"]: "100"})
lot = ln["lot_id"]
check("اللوط اتكلف 100 من غير سعر بيع",
      db.query("SELECT sale_price FROM lots WHERE id = %s", (lot,))[0]["sale_price"] is None)

err = None
try:
    sales.create_sale(TODAY, CUS, None, "cash", "UNP-S1", "", [
        {"lot_id": lot, "kilos": 10, "count_tops": 1}], warehouse_id=WH)
except BusinessError as ex:
    err = ex
check("البيع مرفوض", err is not None, err)
check("والرسالة بتقول إن سعره ما اتحددش",
      err is not None and "ما اتحددش سعره" in str(err), str(err)[:80])
check("ومفيش فاتورة اتفتحت",
      db.query("SELECT count(*) AS n FROM sales_invoices WHERE serial = 'UNP-S1'")[0]["n"] == 0)

purchases.set_prices(p["doc_id"], {}, sale_prices={ln["id"]: "150"})
res = sales.create_sale(TODAY, CUS, None, "cash", "UNP-S2", "", [
    {"lot_id": lot, "kilos": 10, "count_tops": 1}], warehouse_id=WH)
price = db.query("SELECT price FROM sales_invoice_lines ORDER BY id DESC LIMIT 1")[0]["price"]
check("بعد التسعير البيع شغال بسعر البيع",
      Decimal(str(price)) == Decimal("150.0000"), price)
check("والإجمالي 1,500", Decimal(str(res["total"])) == Decimal("1500.00"), res)

tr = transfers.create_warehouse_transfer(TODAY, WH, WH2, "UNP-T1", "", [
    {"lot_id": lot, "kilos": 40, "count_tops": 4}])
sub = db.query("SELECT id, sale_price FROM lots WHERE parent_lot_id = %s",
               (lot,))[0]
check("اللوط الفرعي ورث سعر البيع",
      Decimal(str(sub["sale_price"])) == Decimal("150.0000"), sub["sale_price"])
res2 = sales.create_sale(TODAY, CUS, None, "cash", "UNP-S3", "", [
    {"lot_id": sub["id"], "kilos": 10, "count_tops": 1}], warehouse_id=WH2)
price2 = db.query("SELECT price FROM sales_invoice_lines ORDER BY id DESC LIMIT 1")[0]["price"]
check("وباع من الفرعي بسعر البيع", Decimal(str(price2)) == Decimal("150.0000"), price2)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات رفض اللوط غير المسعّر نجحت.")
