"""شاشة تعديل وإلغاء المستندات المحفوظة.

مراجعة 25 ديسمبر، بند 6: مفيش أي حاجة في app/ui كانت بتنادي cancel_document
أو edit_sales_invoice، والسندات والمصروفات والتسويات مالها إلغاء أصلاً.

الصلاحية بتتقرا من حقوق الشاشة نفسها (استفسار/إضافة/تعديل/إلغاء) في مكان واحد
(app.services.documents.can) — اللي عنده حق الإلغاء بيلغي، واللي عنده حق
التعديل بيعدّل، ومفيش حق مستعار من شاشة تانية.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from app import auth, db, demo_seed
from app.services import context, documents, purchases, sales, users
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
CUS = db.query("SELECT id FROM customers ORDER BY id LIMIT 1")[0]["id"]

# نلغي كل الأسئلة والرسائل عشان التست يمشي لوحده
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning = staticmethod(lambda *a, **k: None)
QInputDialog.getText = staticmethod(lambda *a, **k: ("تست الإلغاء", True))

qt = QApplication.instance() or QApplication(sys.argv)

p = purchases.create_purchase("ready", TODAY, 1, WH, "EC-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10,
     "price": 80, "sale_price": 150}])
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
               (p["doc_id"],))[0]["lot_id"]
sale = sales.create_sale(TODAY, CUS, None, "cash", "EC-S1", "", [
    {"lot_id": lot, "kilos": 30, "count_tops": 3}], warehouse_id=WH)
invoice = db.query("SELECT id, total FROM sales_invoices WHERE id = %s",
                   (sale["doc_id"],))[0]
kilos_after_sale = Decimal(str(db.query(
    "SELECT kilos FROM stock_balances WHERE lot_id = %s", (lot,))[0]["kilos"]))

# ---------- 1) الشاشة فيها الزرارين ----------
scr = SalesScreen(admin)
check("شاشة فواتير البيع فيها زرار تعديل", hasattr(scr.history, "b_edit"))
check("وفيها زرار إلغاء", hasattr(scr.history, "b_cancel"))
check("الزرارين مقفولين لحد ما تختار فاتورة",
      not scr.history.b_edit.isEnabled() and not scr.history.b_cancel.isEnabled())

# ---------- 2) التعديل من الشاشة ----------
scr.history.refresh()
row = [i for i, r in enumerate(scr.history._doc_rows) if r["id"] == invoice["id"]][0]
scr.history.docs.setCurrentCell(row, 0)
qt.processEvents()
check("بعد اختيار فاتورة الزرارين بيفتحوا",
      scr.history.b_edit.isEnabled() and scr.history.b_cancel.isEnabled())

scr.history.edit_selected()
qt.processEvents()
check("الفاتورة اتفتحت في تاب الإدخال", scr.editing_doc_id == invoice["id"])
check("سطور الفاتورة اتحملت", len(scr.lines) == 1 and
      Decimal(str(scr.lines[0]["kilos"])) == Decimal("30"), scr.lines)

scr.lines[0]["kilos"] = Decimal("20")
scr.fill_lines()
scr.save()
qt.processEvents()
after = db.query("SELECT total FROM sales_invoices WHERE id = %s", (invoice["id"],))[0]
check("التعديل اتحفظ من الشاشة", Decimal(str(after["total"])) == Decimal("3000.00"),
      after["total"])
check("والمخزون بقى 80 كيلو", Decimal(str(db.query(
    "SELECT kilos FROM stock_balances WHERE lot_id = %s", (lot,))[0]["kilos"]))
    == Decimal("80.000"))
check("ومفيش فاتورة جديدة اتفتحت",
      db.query("SELECT count(*) AS n FROM sales_invoices WHERE serial = 'EC-S1'")[0]["n"] == 1)
check("والشاشة رجعت لوضع الإضافة", scr.editing_doc_id is None)

# ---------- 3) الإلغاء من الشاشة ----------
scr.history.refresh()
row = [i for i, r in enumerate(scr.history._doc_rows) if r["id"] == invoice["id"]][0]
scr.history.docs.setCurrentCell(row, 0)
qt.processEvents()
scr.history.cancel_selected()
qt.processEvents()
status = db.query("SELECT status FROM sales_invoices WHERE id = %s",
                  (invoice["id"],))[0]["status"]
check("الفاتورة بقت ملغية", status == "cancelled", status)
check("والمخزون رجع 100 كيلو", Decimal(str(db.query(
    "SELECT kilos FROM stock_balances WHERE lot_id = %s", (lot,))[0]["kilos"]))
    == Decimal("100.000"))
check("وقيد الفاتورة اتعكس ومفيش قيد ساري",
      db.query("SELECT count(*) AS n FROM journal_entries e WHERE e.source_type = "
               "'sales_invoices' AND e.source_id = %s AND e.status = 'posted' "
               "AND e.reverses_id IS NULL AND NOT EXISTS (SELECT 1 FROM journal_entries r "
               "WHERE r.reverses_id = e.id)", (invoice["id"],))[0]["n"] == 0)

# ---------- 4) الصلاحيات من مكان واحد ----------
rid = users.create_role("دور إلغاء وتعديل")
users.save_role_full(rid, "دور إلغاء وتعديل", False,
                     [("sales_invoice", True, False, True, True)])
users.save_user(None, "ec_user", "مستخدم الإلغاء", rid, True, "123456")
limited = auth.login("ec_user", "123456")
context.set_user(limited)
check("حق التعديل بيقرا من شاشة الفاتورة", documents.can("sales_invoices", "edit"))
check("وحق الإلغاء كمان", documents.can("sales_invoices", "cancel"))
check("ومفيش حق إضافة", not documents.can("sales_invoices", "add"))

rid2 = users.create_role("دور استفسار بس")
users.save_role_full(rid2, "دور استفسار بس", False,
                     [("sales_invoice", True, False, False, False)])
users.save_user(None, "ec_view", "مستخدم استفسار", rid2, True, "123456")
viewer = auth.login("ec_view", "123456")
context.set_user(viewer)
check("اللي معاه استفسار بس ما بيلغيش", not documents.can("sales_invoices", "cancel"))
scr2 = SalesScreen(viewer)
scr2.history.refresh()
if scr2.history._doc_rows:
    scr2.history.docs.setCurrentCell(0, 0)
    qt.processEvents()
check("والزرارين مقفولين عنده",
      not scr2.history.b_edit.isEnabled() and not scr2.history.b_cancel.isEnabled())

context.set_user(admin)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات شاشة التعديل والإلغاء نجحت.")
