"""سعر البيع بييجي من سعر اللوط نفسه (تعديلات العميل 15 و16).

• مفيش خانة «سعر الكيلو» في فاتورة البيع ولا في مرتجع العميل.
• عمود «السعر» بيفضل ظاهر وبين البيع بسعر اللوط اللي اتحدد في تسعير الجاهز،
  والإجمالي/القيمة بيتحسبوا منه.
• لوط لسه ما اتسعرش: البرنامج بيرفض السطر برسالة واضحة، مش بيحط صفر.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from PySide6.QtWidgets import QApplication, QMessageBox

from app import auth, db, demo_seed
from app.errors import BusinessError
from app.services import context, purchases, returns, sales
from app.ui.returns_screens import CustomerReturnScreen
from app.ui.sales_screen import SalesScreen

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
demo_seed.seed()
admin = auth.login("admin", "admin")
context.set_user(admin)
TODAY = "2026-12-23"
WH = db.query("SELECT id FROM warehouses ORDER BY id LIMIT 1")[0]["id"]
CUS = 1


def ready_lot(price=None, kilos=100, tops=10):
    purchases.create_purchase("ready", TODAY, 1, 1, "P-SP", "", [
        {"product_id": 1, "color_id": 1, "kilos": kilos, "count_tops": tops}])
    doc = db.query("SELECT id FROM purchases ORDER BY id DESC LIMIT 1")[0]["id"]
    if price is not None:
        lns = purchases.lines_with_ids(doc)
        purchases.set_prices(doc, {r["id"]: price for r in lns},
                             sale_prices={r["id"]: price for r in lns})
    lot = db.query("SELECT id, lot_no, cost_per_kg FROM lots ORDER BY id DESC LIMIT 1")[0]
    return doc, lot


warns = []
QMessageBox.warning = staticmethod(lambda *a, **k: warns.append(str(a[2]) if len(a) > 2 else ""))

qt = QApplication.instance() or QApplication(sys.argv)

# ---------- 1) الشاشات من غير خانة سعر ----------
ss = SalesScreen(admin)
check("فاتورة البيع مفيهاش خانة سعر كيلو", getattr(ss, "price", None) is None)
heads = [ss.grid.horizontalHeaderItem(i).text() for i in range(ss.grid.columnCount())]
check("وعمود السعر لسه في الفاتورة", "السعر" in heads, heads)
check("وعمود الإجمالي لسه في الفاتورة", "الإجمالي" in heads, heads)

cr = CustomerReturnScreen(admin)
check("مرتجع العميل مفيهوش خانة سعر كيلو", getattr(cr, "price", None) is None)
heads = [cr.grid.horizontalHeaderItem(i).text() for i in range(cr.grid.columnCount())]
check("وعمود السعر لسه في مرتجع العميل", "السعر" in heads, heads)
check("وعمود القيمة لسه في مرتجع العميل", "القيمة" in heads, heads)

# ---------- 2) لوط لسه ما اتسعرش ----------
# المستند غير المسعّر مش بيدخل مخزون أصلاً، فبنحاكي لوط موجود في المخزن وسعره اتشال
doc_u, lot_u = ready_lot(150)
with db.transaction() as cur:
    cur.execute("UPDATE lots SET cost_per_kg = NULL, sale_price = NULL WHERE id = %s",
                    (lot_u["id"],))
lot_u = db.query("SELECT id, lot_no, cost_per_kg, sale_price FROM lots WHERE id = %s",
                 (lot_u["id"],))[0]
check("اللوط بقى من غير سعر", lot_u["cost_per_kg"] is None, lot_u["cost_per_kg"])

warns.clear()
i = ss.warehouse.findData(WH)
ss.warehouse.setCurrentIndex(i); ss.load_lots(); qt.processEvents()
ss.scan.setText(lot_u["lot_no"]); ss.scan_lot(); qt.processEvents()
ss.kilos.setValue(5); ss.count.setValue(1)
ss.add_line(); qt.processEvents()
check("اللوط غير المسعّر ظاهر في قايمة البيع (بس مينفعش تبيع منه)",
      lot_u["lot_no"] in [l["lot_no"] for l in ss.lots],
      [l["lot_no"] for l in ss.lots])
check("الفاتورة بترفض لوط مش مسعّر", len(ss.lines) == 0, len(ss.lines))

try:
    sales.create_sale(TODAY, CUS, None, "cash", "", "", [
        {"lot_id": lot_u["id"], "kilos": 5, "count_tops": 1}], warehouse_id=WH)
    check("الخدمة بترفض بيع لوط مش مسعّر", False)
except BusinessError as ex:
    check("الخدمة بترفض بيع لوط مش مسعّر", "ما اتحددش سعره" in str(ex), str(ex)[:60])

# ---------- 3) بعد التسعير: السعر من اللوط ----------
doc_p, lot_p = ready_lot(150)
check("اللوط بقى مسعّر", Decimal(str(lot_p["cost_per_kg"])) == Decimal("150.0000"),
      lot_p["cost_per_kg"])
i = ss.warehouse.findData(WH)
ss.warehouse.setCurrentIndex(i); ss.load_lots(); qt.processEvents()
ss.scan.setText(lot_p["lot_no"]); ss.scan_lot(); qt.processEvents()
ss.kilos.setValue(10); ss.count.setValue(1)
ss.add_line(); qt.processEvents()
check("السطر اتضاف بسعر اللوط", len(ss.lines) == 1 and
      Decimal(str(ss.lines[0]["price"])) == Decimal("150"), ss.lines)
check("والإجمالي محسوب من سعر اللوط",
      "1,500.00" in ss.total_lbl.text(), ss.total_lbl.text())
check("وعمود السعر في الجدول بيين السعر اللي اتحسب",
      ss.grid.item(0, 6) is not None and "150.00" in ss.grid.item(0, 6).text(),
      ss.grid.item(0, 6).text() if ss.grid.item(0, 6) else "")

res = sales.create_sale(TODAY, CUS, None, "cash", "", "", [
    {"lot_id": lot_p["id"], "kilos": 20, "count_tops": 2}], warehouse_id=WH)
line = db.query("SELECT price FROM sales_invoice_lines ORDER BY id DESC LIMIT 1")[0]
check("الفاتورة اتحفظت بسعر اللوط", Decimal(str(line["price"])) == Decimal("150.0000"),
      line["price"])
check("وإجمالي الفاتورة من السعر ده", Decimal(str(res["total"])) == Decimal("3000.00"), res)

# ---------- 4) مرتجع العميل: نفس القاعدة ----------
cr.customer.setCurrentIndex(cr.customer.findData(CUS)); qt.processEvents()
i = cr.warehouse.findData(WH)
if i >= 0:
    cr.warehouse.setCurrentIndex(i); qt.processEvents()
left = next((l for l in cr.lots if l["id"] == lot_p["id"]), None)
check("اللوط ظاهر في مرتجع العميل", left is not None,
      [l["lot_no"] for l in cr.lots][:5])
if left is not None:
    cr.lot.setCurrentIndex(cr.lot.findData(lot_p["id"])); qt.processEvents()
    cr.kilos.setValue(5); cr.count.setValue(1)
    cr.add_line(); qt.processEvents()
    check("المرتجع بياخد سعر اللوط", len(cr.lines) == 1 and
          Decimal(str(cr.lines[0]["price"])) == Decimal("150"), cr.lines)
    check("وقيمة المرتجع من السعر ده", "750.00" in cr.total_lbl.text(), cr.total_lbl.text())

# لوط مش مسعّر في المرتجع: بنحقن اللوط مباشرة لأن مفيش بيع منه أصلاً
cr.lines = []
cr.lots = [{"id": lot_u["id"], "lot_no": lot_u["lot_no"], "product": "قطن",
            "color": None, "left_kilos": Decimal("10"), "left_count": 1,
            "cost_per_kg": None, "sale_price": None, "warehouse": "المخزن",
            "warehouse_id": WH}]
cr.lot.clear(); cr.lot.addItem(lot_u["lot_no"], lot_u["id"])
cr.lot.setCurrentIndex(0); qt.processEvents()
warns.clear()
cr.kilos.setValue(5); cr.count.setValue(1)
cr.add_line(); qt.processEvents()
check("المرتجع بيرفض لوط مش مسعّر", len(cr.lines) == 0, cr.lines)
check("ورسالة الرفض في المرتجع واضحة",
      bool(warns) and "سعر بيعه" in warns[-1], warns[-1] if warns else "")

try:
    returns.create_customer_return(TODAY, CUS, None, "", "", [
        {"lot_id": lot_p["id"], "kilos": 1, "count_tops": 0}], warehouse_id=WH)
    check("الخدمة بتحسب سعر المرتجع من اللوط",
          Decimal(str(db.query("SELECT price FROM return_customer_lines ORDER BY id DESC LIMIT 1")[0]["price"])) == Decimal("150.0000"))
except BusinessError as ex:
    check("مرتجع بسعر اللوط", False, str(ex)[:60])

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات سعر البيع نجحت.")
