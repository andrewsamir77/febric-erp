"""الفاتورة النقدية بتدخل الخزينة اللي اتختارت في الفاتورة.

مراجعة 25 ديسمبر، بند 15: البيع النقدي كان بيدخل الخزينة الرئيسية 1100-0 دايمًا
مهما كانت الخزينة اللي الفلوس دخلتها فعلاً.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from PySide6.QtWidgets import QApplication, QMessageBox

from app import auth, db, demo_seed
from app.services import accounting, codes, context, purchases, sales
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
WH = db.query("SELECT id FROM warehouses ORDER BY id LIMIT 1")[0]["id"]
CUS = db.query("SELECT id FROM customers ORDER BY id LIMIT 1")[0]["id"]
T1 = codes.save("treasuries", None, {"name": "خزينة المحل", "kind": "cash"})
T2 = codes.save("treasuries", None, {"name": "بنك الإسكندرية", "kind": "bank"})

p = purchases.create_purchase("ready", "2026-12-20", 1, WH, "TR-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 50, "count_tops": 5,
     "price": 80, "sale_price": 150}])
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
               (p["doc_id"],))[0]["lot_id"]

before1 = accounting.account_balance(f"{accounting.TREASURY}-{T1}")
before2 = accounting.account_balance(f"{accounting.BANK}-{T2}")
before_main = accounting.account_balance("1100-0")

sales.create_sale("2026-12-21", CUS, None, "cash", "TR-S1", "", [
    {"lot_id": lot, "kilos": 10, "count_tops": 1}], warehouse_id=WH, treasury_id=T1)
after1 = accounting.account_balance(f"{accounting.TREASURY}-{T1}")
after_main = accounting.account_balance("1100-0")
check("الفلوس دخلت الخزينة المختارة",
      after1 - before1 == Decimal("1500.00"), after1 - before1)
check("والخزينة الرئيسية ما اتغيرتش",
      after_main == before_main, (before_main, after_main))

sales.create_sale("2026-12-21", CUS, None, "cash", "TR-S2", "", [
    {"lot_id": lot, "kilos": 4, "count_tops": 1}], warehouse_id=WH, treasury_id=T2)
after2 = accounting.account_balance(f"{accounting.BANK}-{T2}")
check("وبيع على البنك دخل البنك",
      after2 - before2 == Decimal("600.00"), after2 - before2)

QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning = staticmethod(lambda *a, **k: None)
qt = QApplication.instance() or QApplication(sys.argv)
scr = SalesScreen(admin)
check("شاشة الفاتورة فيها خانة خزينة", hasattr(scr, "treasury"))
scr.payment.setCurrentIndex(scr.payment.findData("credit"))
qt.processEvents()
check("الخزينة بتتقفل في البيع الآجل", not scr.treasury.isEnabled())
scr.payment.setCurrentIndex(scr.payment.findData("cash"))
qt.processEvents()
check("وبتفتح في النقدي", scr.treasury.isEnabled())
idx = scr.treasury.findData(T1)
scr.treasury.setCurrentIndex(idx)
check("والخزينة المختارة بتتقري صح", scr._treasury_id() == T1, scr._treasury_id())

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات خزينة الفاتورة نجحت.")
