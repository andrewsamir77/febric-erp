"""سعر البيع منفصل عن التكلفة، والتكلفة بتتجمع من كل التكاليف (تعديلات 21 و22 و23)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app import auth, db, demo_seed
from app.services import (adjustment, context, dye, purchases, returns, sales,
                          small_ops, transfers)
from app.ui.doc_common import table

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
qt = QApplication.instance() or QApplication(sys.argv)

purchases.create_purchase("raw", TODAY, 1, 1, "R-PRF", "", [
    {"product_id": 1, "kilos": 100, "count_tops": 10}])
raw_doc = db.query("SELECT id FROM purchases ORDER BY id DESC LIMIT 1")[0]["id"]
lns = purchases.lines_with_ids(raw_doc)
purchases.set_prices(raw_doc, {r["id"]: "50" for r in lns})
raw_lot = db.query("SELECT id, cost_per_kg FROM lots ORDER BY id DESC LIMIT 1")[0]
check("تكلفة الخام اتحددت", Decimal(str(raw_lot["cost_per_kg"])) == Decimal("50"), raw_lot)

dye.create_dye_receipt(TODAY, 1, WH, "D-PRF", "", [
    {"lot_id": raw_lot["id"], "raw_kilos": 100, "finished_kilos": 90,
     "count_tops": 9, "color_id": 1}])
receipt = db.query("SELECT id FROM dye_receipts ORDER BY id DESC LIMIT 1")[0]["id"]
dl = dye.lines_with_ids(receipt)
dye.set_dye_prices(receipt, {dl[0]["id"]: {"dye_price": "20", "pack_price": "10"}})
after_dye = db.query("SELECT cost_per_kg FROM lots WHERE id = %s", (raw_lot["id"],))[0]
line = db.query("SELECT total_cost, finished_kilos FROM dye_receipt_lines "
                "WHERE doc_id = %s", (receipt,))[0]
expect = Decimal(str(line["total_cost"])) / Decimal(str(line["finished_kilos"]))
check("تكلفة اللوط = مجموع تكاليف الإذن ÷ الكيلو النهائي",
      abs(Decimal(str(after_dye["cost_per_kg"])) - expect) < Decimal("0.01"),
      (after_dye["cost_per_kg"], expect))

before = Decimal(str(after_dye["cost_per_kg"]))
small_ops.add_costs(TODAY, receipt, "تجهيز إضافي", [
    {"kind": "finishing", "amount": "900"}])
after_add = db.query("SELECT cost_per_kg FROM lots WHERE id = %s", (raw_lot["id"],))[0]
check("التكلفة الإضافية بتتحدّث على اللوط",
      Decimal(str(after_add["cost_per_kg"])) > before,
      (before, after_add["cost_per_kg"]))

purchases.create_purchase("ready", TODAY, 1, 1, "P-PRF", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10}])
doc = db.query("SELECT id FROM purchases ORDER BY id DESC LIMIT 1")[0]["id"]
lns = purchases.lines_with_ids(doc)
line_id = lns[0]["id"]
purchases.set_prices(doc, {line_id: "100"})
lot = db.query("SELECT id, cost_per_kg, sale_price FROM lots ORDER BY id DESC LIMIT 1")[0]
check("التكلفة = 100", Decimal(str(lot["cost_per_kg"])) == Decimal("100"), lot)
check("سعر البيع لسه فاضي لحد ما يتحدد (مش بياخد التكلفة)",
      lot["sale_price"] is None, lot["sale_price"])
check("واللوط بيفضل ظاهر في قايمة تسعير الجاهز لحد ما سعر البيع يتحدد",
      any(d["id"] == doc for d in __import__("app.services.pricing", fromlist=["x"]).queue("ready")),
      "مش في القايمة")
purchases.set_prices(doc, {line_id: "100"}, sale_prices={line_id: "160"})
lot2 = db.query("SELECT id, cost_per_kg, sale_price FROM lots WHERE id = %s", (lot["id"],))[0]
check("سعر البيع اتحدد 160 والتكلفة فضلت 100",
      Decimal(str(lot2["sale_price"])) == Decimal("160")
      and Decimal(str(lot2["cost_per_kg"])) == Decimal("100"), lot2)

res = sales.create_sale(TODAY, 1, None, "cash", "", "", [
    {"lot_id": lot2["id"], "kilos": 10, "count_tops": 1}], warehouse_id=WH)
sale_line = db.query("SELECT price FROM sales_invoice_lines ORDER BY id DESC LIMIT 1")[0]
check("الفاتورة اتحفظت بسعر البيع", Decimal(str(sale_line["price"])) == Decimal("160"),
      sale_line["price"])
check("إجمالي الفاتورة = 10 × 160", Decimal(str(res["total"])) == Decimal("1600"), res)

doc_id = db.query("SELECT id FROM sales_invoices ORDER BY id DESC LIMIT 1")[0]["id"]
with db.transaction() as cur:
    cogs = sales.doc_cost(cur, doc_id)
check("تكلفة البضاعة المباعة اتحسبت بالتكلفة مش بسعر البيع",
      Decimal(str(cogs)) == Decimal("1000"), cogs)
profit = Decimal(str(res["total"])) - Decimal(str(cogs))
check("الربح = 1600 − 1000 = 600 مش صفر", profit == Decimal("600"), profit)

with db.transaction() as cur:
    cur.execute(
        "INSERT INTO lots (lot_no, product_id, color_id, stage, supplier_id, "
        "warehouse_id, kilos, count_tops, kilos_available, count_available, "
        "cost_per_kg, sale_price, received) "
        "VALUES ('UNPRICED/1', 1, NULL, 'ready', 1, %s, 40, 4, 40, 4, NULL, NULL, TRUE)",
        (WH,))
unpriced_id = db.query("SELECT id FROM lots WHERE lot_no = 'UNPRICED/1'")[0]["id"]
with db.transaction() as cur:
    cur.execute("INSERT INTO stock_balances (lot_id, warehouse_id, kilos, count_tops) "
                "VALUES (%s, %s, 40, 4)", (unpriced_id, WH))


def names(rows):
    return [r["lot_no"] for r in rows]


check("اللوط غير المسعّر ظاهر في قايمة البيع",
      "UNPRICED/1" in names(sales.lots_for_sale(WH)))
check("وظاهر في التحويل بين المخازن",
      "UNPRICED/1" in names(transfers.lots_in_warehouse(WH)))
check("وظاهر في تسوية المخزون",
      "UNPRICED/1" in names(adjustment.lots_in_warehouse(WH)))
check("وظاهر في مرتجع المورد الجاهز",
      "UNPRICED/1" in names(returns.lots_for_supplier_return("ready", 1)))
from app.errors import BusinessError
try:
    sales.create_sale(TODAY, 1, None, "cash", "", "", [
        {"lot_id": unpriced_id, "kilos": 5, "count_tops": 1}], warehouse_id=WH)
    check("البيع من لوط غير مسعّر بيترفض", False)
except BusinessError as ex:
    check("البيع من لوط غير مسعّر بيترفض", "ما اتحددش سعره" in str(ex), str(ex)[:70])

t = table(["أ", "ب"])
check("شريط الجدول الأفقي ظاهر دايمًا",
      t.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOn,
      t.horizontalScrollBarPolicy())

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات فصل سعر البيع والتكلفة نجحت.")
