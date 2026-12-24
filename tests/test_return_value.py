"""اختبار قيمة مرتجع المورد: بتتحسب من تكلفة اللوط، مفيش سعر يتكتب في الشاشة.

• السعر اللي في السطر بيتجاهل، والقيمة = كيلو × تكلفة اللوط الأصلية.
• لو أمر الشراء لسه ما اتسعرش، المرتجع بيترفض برسالة واضحة.
• شاشة مرتجع المورد الخام مفيهاش خانة تكلفة كيلو ولا عمود تكلفة
  (الجاهز لسه فيه الخانة والعمود، زي ما العميل طلب نسيبها).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from PySide6.QtWidgets import QApplication

from app import auth, db, demo_seed
from app.errors import BusinessError
from app.services import context, purchases, returns
from app.ui.returns_screens import SupplierReturnScreen

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
demo_seed.seed()
context.set_user(auth.login("admin", "admin"))
TODAY = "2026-12-22"


def raw_lot(price=None, kilos=100, tops=10):
    purchases.create_purchase("raw", TODAY, 1, 1, "R-VAL", "", [
        {"product_id": 1, "kilos": kilos, "count_tops": tops}])
    doc = db.query("SELECT id FROM purchases ORDER BY id DESC LIMIT 1")[0]["id"]
    if price is not None:
        lns = purchases.lines_with_ids(doc)
        purchases.set_prices(doc, {r["id"]: price for r in lns})
    return db.query("SELECT id FROM lots WHERE lot_no LIKE 'R%' AND stage='raw' "
                    "ORDER BY id DESC LIMIT 1")[0]["id"]


# ---------- 1) القيمة من تكلفة اللوط مش من السطر ----------
L1 = raw_lot("50")
res = returns.create_supplier_return("raw", TODAY, 1, "V-1", "", [
    {"lot_id": L1, "kilos": 10, "count_tops": 1, "price": "999"}], dyehouse_id=1)
line = db.query("SELECT price, total FROM return_supplier_lines WHERE doc_id = %s",
                (res["doc_id"],))[0]
check("السعر اللي في السطر بيتجاهل", Decimal(str(line["price"])) == Decimal("50.0000"),
      line["price"])
check("القيمة = كيلو × تكلفة اللوط", Decimal(str(line["total"])) == Decimal("500.00"),
      line["total"])
check("إجمالي المرتجع مطابق", Decimal(str(res["total"])) == Decimal("500.00"), res["total"])

# ---------- 2) لوط لسه ما اتسعرش ----------
L2 = raw_lot(None)
try:
    returns.create_supplier_return("raw", TODAY, 1, "V-2", "", [
        {"lot_id": L2, "kilos": 5, "count_tops": 1}], dyehouse_id=1)
    check("مرتجع لوط غير مسعّر بيترفض", False)
except BusinessError as ex:
    check("مرتجع لوط غير مسعّر بيترفض", "سعّر أمر الشراء" in str(ex), str(ex)[:70])

# ---------- 3) الشاشة ----------
app = QApplication.instance() or QApplication(sys.argv)
scr = SupplierReturnScreen("raw", auth.login("admin", "admin"))
check("شاشة مرتجع المورد الخام مفيهاش خانة تكلفة كيلو",
      getattr(scr, "price", None) is None)
heads = [scr.grid.horizontalHeaderItem(i).text()
         for i in range(scr.grid.columnCount())]
check("وعمود الجدول الخام مفيهوش تكلفة الكيلو",
      "تكلفة الكيلو" not in heads, heads)
check("وعمود القيمة الخام موجود", "القيمة" in heads, heads)

scr = SupplierReturnScreen("ready", auth.login("admin", "admin"))
check("شاشة مرتجع الجاهز لسه فيها خانة تكلفة كيلو",
      getattr(scr, "price", None) is not None)
heads = [scr.grid.horizontalHeaderItem(i).text()
         for i in range(scr.grid.columnCount())]
check("وعمود تكلفة الكيلو لسه في الجاهز", "تكلفة الكيلو" in heads, heads)
check("وعمود القيمة الجاهز موجود", "القيمة" in heads, heads)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات قيمة مرتجع المورد نجحت.")
