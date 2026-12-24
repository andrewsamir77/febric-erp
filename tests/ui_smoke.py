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

fails, msgs, crashes = [], [], []


# أي استثناء جوّه سلوَت Qt بيتطبع ومابيفشّلش الاختبار — بنمسكه هنا ونفشّل بيه
def _catch_exc(t, v, tb):
    import traceback
    traceback.print_exception(t, v, tb)   # عشان يبان سبب الوقوع في اللوج
    crashes.append(f"{t.__name__}: {v}")


sys.excepthook = _catch_exc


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
# سؤال «عايز تطبع؟» — الاختبار بيقول «لأ» علشان مايفتحش ملفات
QMessageBox.question = staticmethod(
    lambda *a, **k: QMessageBox.StandardButton.No)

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
    {"product_id": 1, "color_id": 1, "kilos": 300, "count_tops": 30, "price": 85,
     "sale_price": 130}])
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
# كتابة رقم اللوط + Enter بتختار اللوط (مفيش قايمة لوطات)
ss.scan.setText("  p0001/1#1  ")
ss.scan_lot()
check("كتابة رقم اللوط اختارت اللوط الصح",
      ss.current_lot_id == sub[0]["id"], ss.current_lot_id)
check("مفيش قايمة لوطات في شاشة البيع", not hasattr(ss, "lot"))
check("المتاح ظاهر بعد اختيار اللوط", "فاضل" in ss.lot_hint.text(), ss.lot_hint.text())
check("التكلفة مش ظاهرة في شاشة البيع",
      "التكلفة" not in ss.lot_hint.text(), ss.lot_hint.text())
ss.scan.setText("P9999/9")
ss.scan_lot()
check("باركود لوط مش موجود بيقول للمستخدم",
      "مش موجود" in ss.lot_hint.text(), ss.lot_hint.text())
check("خانة الباركود بتتفضى بعد المسح", ss.scan.text() == "", ss.scan.text())

ss.scan.setText(sub[0]["lot_no"])
ss.scan_lot()
qt.processEvents()
check("اللوط اتختار تاني بالكتابة بعد المسح",
      ss.current_lot_id == sub[0]["id"], ss.current_lot_id)
ss.kilos.setValue(5)
ss.count.setValue(0)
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

# سند قبض من الشاشة (§5): نقدي يدخل الخزينة
from app.services import cash as cash_svc
from app.services import codes as codes_svc

t_id = codes_svc.save("treasuries", None, {"name": "خزينة الواجهة", "kind": "cash"})
win.open_screen("receipts")
qt.processEvents()
rc = win.pages["receipts"]
from app.ui.doc_common import fill_combo

rc.customer.setCurrentIndex(rc.customer.findData(CUS))
rc.treasury.clear()
fill_combo(rc.treasury, codes_svc.active("treasuries"), lambda r: r["name"],
           keep_empty=True)
rc.treasury.setCurrentIndex(rc.treasury.findData(t_id))
rc.amount.setValue(1500)
msgs.clear()
rc.save()
qt.processEvents()
check("سند القبض اتحفظ من الشاشة", msgs and msgs[-1][0] == "info", msgs)
check("سند القبض دخل الخزينة 1500",
      str(cash_svc.receipts_list()[0]["amount"]) == "1500.00",
      cash_svc.receipts_list()[0]["amount"])

# إعادة الطباعة من وضع الاستفسار (§6.2)
from app.ui import print_flow

calls = []
_real_reprint = print_flow.reprint
print_flow.reprint = lambda parent, title, header, columns, rows, totals=None: calls.append(
    (title, header, columns, rows, totals))
ss.history.refresh()
qt.processEvents()
ss.history.docs.setCurrentCell(0, 0)
qt.processEvents()
ss.history.print_selected()
check("إعادة الطباعة من القايمة بتطبع الفاتورة", calls and calls[-1][0] == "فاتورة بيع",
      calls[-1][0] if calls else None)
check("الطباعة التانية فيها هيدر وسطور المستند",
      bool(calls) and len(calls[-1][1]) >= 3 and len(calls[-1][3]) >= 1,
      (len(calls[-1][1]), len(calls[-1][3])) if calls else None)
check("عنوان الأعمدة عربي في إعادة الطباعة",
      bool(calls) and "الصنف" in calls[-1][2], calls[-1][2] if calls else None)
ss.history.docs.clearSelection()
ss.history.docs.setCurrentCell(-1, -1)
msgs.clear()
ss.history.print_selected()
check("مفيش مستند مختار = رسالة تنبيه", msgs and msgs[-1][0] == "warn", msgs)
print_flow.reprint = _real_reprint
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

# 7) التسعير: أمين المخزن بيسجل كميات بس، واللي معاه صلاحية الأسعار بيسعّر
from app.services import purchases as purchases_svc, users as users_svc
from app.ui.purchase_screen import PricingDialog

rid = users_svc.create_role("أمين مخزن (اختبار الواجهة)")
users_svc.save_role_full(rid, "أمين مخزن (اختبار الواجهة)", False,
                         [("po_ready", True, True, True, False)])
users_svc.save_user(None, "keeper_ui", "أمين مخزن", rid, True, "123456")
keeper = auth.login("keeper_ui", "123456")
win_k = MainWindow(keeper)
win_k.resize(1400, 900)
win_k.show()
qt.processEvents()
win_k.open_screen("po_ready")
qt.processEvents()
pk = win_k.pages["po_ready"]
check("مافيش خانة سعر في شاشة أمر الشراء خالص", not hasattr(pk, "price"))
check("مافيش زر تسعير في شاشة أمر الشراء", not hasattr(pk, "btn_price"))

res = purchases_svc.create_purchase("ready", "2026-12-16", SUP, WH1, "P-UI", "", [
    {"product_id": 1, "color_id": 1, "kilos": 40, "count_tops": 4}])
check("أمر شراء بدون سعر اتحفظ", res["priced"] is False, res)
from app.services import context as ctx
ctx.set_user(session)          # المدير هو اللي بيسعّر
dlg = PricingDialog("ready", purchases_svc.unpriced_docs("ready"), win)
dlg.show()
qt.processEvents()
for line_id, ed in dlg.editors:
    ed.setValue(Decimal("90"))
dlg.save()
qt.processEvents()
lot_row = db.query("SELECT l.cost_per_kg FROM lots l JOIN purchase_lines pl ON pl.lot_id = l.id "
                   "WHERE pl.doc_id = %s", (res["doc_id"],))[0]
check("التسعير من النافذة حدّث تكلفة اللوط", str(lot_row["cost_per_kg"]) == "90.0000",
      lot_row["cost_per_kg"])
check("المستند بقى مسعّر", db.query("SELECT priced FROM purchases WHERE id = %s",
                                    (res["doc_id"],))[0]["priced"] is True)

# 8) قايمة التسعير: شاشة واحدة بكل الناقص من أي جهاز
ctx.set_user(session)
res_q = purchases_svc.create_purchase("raw", "2026-12-16", SUP, 1, "R-UI", "", [
    {"product_id": 1, "color_id": 1, "kilos": 60, "count_tops": 6}])
win.open_screen("pricing_raw")
qt.processEvents()
pq = win.pages["pricing_raw"]
check("شاشة تسعير الخام فيها المستند الناقص",
      res_q["doc_id"] in [r["doc_id"] for r in pq.rows], len(pq.rows))
pq.docs.setCurrentCell(len(pq.rows) - 1, 0)
qt.processEvents()
check("سطور المستند ظهرت في القايمة", len(pq.editors) == 1, len(pq.editors))
for line_id, eds in pq.editors:
    eds["price"].setValue(Decimal("75"))
pq.save()
qt.processEvents()
lot_q = db.query("SELECT l.cost_per_kg FROM lots l JOIN purchase_lines pl ON pl.lot_id = l.id "
                 "WHERE pl.doc_id = %s", (res_q["doc_id"],))[0]
check("التسعير من القايمة حدّث تكلفة اللوط", str(lot_q["cost_per_kg"]) == "75.0000",
      lot_q["cost_per_kg"])
check("المستند خرج من شاشة التسعير بعد التسعير",
      res_q["doc_id"] not in [r["doc_id"] for r in pq.rows])

# 9) خانة «كيلو نهائي» في استلام المصبغة مفتوحة على الحالتين (باج العميل)
win.open_screen("dye_receipt")
qt.processEvents()
dr = win.pages["dye_receipt"]
dr.basis.setCurrentIndex(dr.basis.findData("raw"))
qt.processEvents()
check("كيلو نهائي مفتوح واختيار «الخام» مختار", dr.fin.isEnabled())
dr.raw.setValue(Decimal("100"))
dr.on_raw_changed()
qt.processEvents()
check("الكيلو النهائي بيتساوى بالخام افتراضيًا",
      dr.fin.value() == Decimal("100"), dr.fin.value())
dr.fin.setValue(Decimal("80"))
qt.processEvents()
check("ينفع يكتب كيلو نهائي أقل من الخام", dr.fin.value() == Decimal("80"),
      dr.fin.value())
dr.lines = [{"raw_kilos": Decimal("100"), "finished_kilos": Decimal("80")}]
check("لو كتب نهائي أقل من الخام يتحسب استلام على الجاهز",
      dr.effective_basis() == "ready", dr.effective_basis())
dr.lines = []
dr.basis.setCurrentIndex(dr.basis.findData("ready"))
qt.processEvents()
check("كيلو نهائي مفتوح على «الجاهز» كمان", dr.fin.isEnabled())

check("مفيش استثناء غير متوقع في أي شاشة", not crashes, crashes)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
