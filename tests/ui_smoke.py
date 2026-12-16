import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
"""اختبار واجهة: يفتح كل الشاشات ويجرّب التحويل والبيع وكارت اللوط والكشوف."""
import os
import sys
from decimal import Decimal

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMessageBox

from app import auth, db, erp, returns
from app.screens import SCREENS
from app.ui import theme
from app.ui.main_window import MainWindow

fails, msgs = [], []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())

WH1, WH2 = 1, 2
SUP, CUS, REP, DH = 1, 1, 1, 1

qt = QApplication(sys.argv)
qt.setStyle("Fusion")
qt.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
font = QFont()
font.setFamilies(theme.FONT_FAMILIES)
font.setPointSize(11)
qt.setFont(font)
qt.setStyleSheet(theme.qss())
QMessageBox.information = staticmethod(lambda *a, **k: msgs.append(("info", a[2] if len(a) > 2 else "")))
QMessageBox.warning = staticmethod(lambda *a, **k: msgs.append(("warn", a[2] if len(a) > 2 else "")))
QMessageBox.critical = staticmethod(lambda *a, **k: msgs.append(("err", a[2] if len(a) > 2 else "")))

session = auth.login("admin", "admin")
win = MainWindow(session)
win.resize(1500, 950)
win.show()
qt.processEvents()


def pick(combo, data):
    idx = combo.findData(data)
    assert idx >= 0, f"data {data} not in combo"
    combo.setCurrentIndex(idx)
    qt.processEvents()


def stock(lot_id):
    rows = db.query("SELECT warehouse_id, kilos, count_tops FROM stock_balances "
                    "WHERE lot_id = %s ORDER BY warehouse_id", (lot_id,))
    return {r["warehouse_id"]: (Decimal(str(r["kilos"])), int(r["count_tops"])) for r in rows}


# 1) كل الشاشات بتفتح
for s in SCREENS:
    try:
        win.open_screen(s.key)
        qt.processEvents()
        check(f"فتح شاشة {s.key}", True)
    except Exception as ex:
        check(f"فتح شاشة {s.key}", False, ex)

# 2) بيانات: شراء جاهز + بيع
erp.create_purchase("ready", "2026-12-08", SUP, WH1, "A-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 300, "count_tops": 30, "price": 85}])
lot = db.query("SELECT id FROM lots WHERE lot_no = 'P0001/1'")[0]["id"]
erp.create_sale("2026-12-09", CUS, REP, "cash", "S-1", "", [
    {"lot_id": lot, "kilos": 100, "count_tops": 10, "price": 130}], warehouse_id=WH1)

# 3) شاشة التحويل: توب واحد 15 كيلو من 50
win.open_screen("transfer_wh")
qt.processEvents()
tr = win.pages["transfer_wh"]
pick(tr.from_wh, WH1)
pick(tr.to_wh, WH2)
pick(tr.lot, lot)
tr.kilos.setValue(15)
tr.count.setValue(1)
qt.processEvents()
tr.add_line()
tr.save()
qt.processEvents()
check("التحويل اتحفظ", msgs and msgs[-1][0] == "info", msgs[-1] if msgs else None)
check("رصيد اللوط في المخزن الرئيسي نزل 15",
      stock(lot)[WH1] == (Decimal("185.000"), 19), stock(lot))
sub = db.query("SELECT id, lot_no FROM lots WHERE parent_lot_id = %s", (lot,))
check("اللوط الفرعي اتعمل في مخزن الفرع",
      bool(sub) and stock(sub[0]["id"]) == {WH2: (Decimal("15.000"), 1)},
      [dict(r) for r in sub])

# 4) شاشة البيع: من مخزن الفرع
win.open_screen("sales_invoice")
qt.processEvents()
ss = win.pages["sales_invoice"]
pick(ss.customer, CUS)
pick(ss.warehouse, WH2)
qt.processEvents()
check("قايمة البيع في الفرع فيها اللوط الفرعي بس",
      [ss.lots[i]["lot_no"] for i in range(len(ss.lots))] == ["P0001/1#1"],
      [l["lot_no"] for l in ss.lots])
pick(ss.lot, sub[0]["id"])
ss.kilos.setValue(5)
ss.count.setValue(0)
ss.price.setValue(150)
qt.processEvents()
ss.add_line()
check("البيع بيرفض عدد صفر", len(ss.lines) == 0)
ss.count.setValue(1)
qt.processEvents()
ss.add_line()
check("البيع اتضاف للسطر", len(ss.lines) == 1)
ss.save()
qt.processEvents()
check("الفاتورة اتحفظت", msgs[-1][0] == "info", msgs[-1])
check("رصيد اللوط الفرعي نزل", stock(sub[0]["id"]) == {WH2: (Decimal("10.000"), 0)},
      stock(sub[0]["id"]))

# 5) مرتجع عميل في مخزن تالت (مخزن الخام) — اللوط الأصلي
win.open_screen("ret_customer")
qt.processEvents()
s14 = win.pages["ret_customer"]
pick(s14.customer, CUS)
pick(s14.warehouse, 3)
pick(s14.lot, lot)
s14.kilos.setValue(20)
s14.count.setValue(2)
qt.processEvents()
s14.add_line()
s14.save()
qt.processEvents()
check("مرتجع العميل اتحفظ في مخزن الخام", msgs[-1][0] == "info", msgs[-1])
check("سطر رصيد جديد اتعمل في مخزن الخام",
      stock(lot).get(3) == (Decimal("20.000"), 2), stock(lot))
check("المخزن الرئيسي ما اتغيرش", stock(lot)[WH1] == (Decimal("185.000"), 19), stock(lot))

# 6) كارت اللوط لكل لوط + كل الكشوف لكل طرف
win.open_screen("lot_card")
qt.processEvents()
lc = win.pages["lot_card"]
for i in range(lc.lot.count()):
    lc.lot.setCurrentIndex(i)
    qt.processEvents()
check("كارت اللوط فتح لكل اللوطات", lc.grid.rowCount() > 0, lc.grid.rowCount())

win.open_screen("reports")
qt.processEvents()
rep = win.pages["reports"]
for i, tab in enumerate(rep.tabs):
    rep.setCurrentIndex(i)
    qt.processEvents()
    for j in range(tab.party.count()):
        tab.party.setCurrentIndex(j)
        qt.processEvents()
check("كل تبويبات الكشوف اشتغلت", True)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
