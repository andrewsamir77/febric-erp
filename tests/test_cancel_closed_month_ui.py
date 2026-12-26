"""إلغاء مستند في شهر مقفول من الشاشة نفسها (مراجعة 26 ديسمبر، بند 3).

المستخدم العادي بيترفض، والمدير بيتسأل «تحوّل القيد العكسي لأول شهر مفتوح؟»
والقيد العكسي بيتسجل في أول شهر مفتوح فعلًا.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from app import auth, db
from app.services import adjustment, context, lock
from app.ui.main_window import MainWindow

fails = []
ANSWER = {"yes": True}


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok)
QMessageBox.question = staticmethod(
    lambda *a, **k: (QMessageBox.StandardButton.Yes if ANSWER["yes"]
                     else QMessageBox.StandardButton.No))
QInputDialog.getText = staticmethod(lambda *a, **k: ("سبب من الشاشة", True))

db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
admin = auth.login("admin", "admin")
context.set_user(admin)

from app.services import codes, purchases  # noqa: E402

T = codes.save("treasuries", None, {"name": "خزينة القفل", "kind": "cash"})
p = purchases.create_purchase("ready", "2026-12-02", 1, 1, "CL-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 40, "count_tops": 4}])
purchases.set_prices(p["doc_id"],
                     {r["id"]: "50" for r in purchases.lines_with_ids(p["doc_id"])})
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
               (p["doc_id"],))[0]["lot_id"]
a = adjustment.create("2026-12-20", 1, "increase", "stocktake", "", "جرد",
                      [{"lot_id": lot, "kilos": 5, "count_tops": 0}])
lock.set_lock("2026-12-31")

qt = QApplication.instance() or QApplication(sys.argv)
win = MainWindow(admin)
win.resize(1280, 800)
win.show()
qt.processEvents()
win.open_screen("stock_adjustment")
qt.processEvents()
page = win.pages["stock_adjustment"]
page.tabs.setCurrentIndex(1)
qt.processEvents()
page.history.refresh()
qt.processEvents()
page.history.docs.setCurrentCell(0, 0)
page.history.docs.selectRow(0)
qt.processEvents()
check("زرار الإلغاء متاح للمدير", page.history.b_cancel.isEnabled())

# المدير يرفض التحويل → المستند ما يتلغيش
ANSWER["yes"] = False
page.history.b_cancel.click()
qt.processEvents()
check("المدير لما يرفض التحويل المستند ما بيتلغيش",
      db.query("SELECT status FROM adjustments WHERE id = %s",
               (a["doc_id"],))[0]["status"] == "posted")

# المدير يوافق → القيد العكسي في أول شهر مفتوح
ANSWER["yes"] = True
page.history.b_cancel.click()
qt.processEvents()
check("المدير لما يوافق المستند بيتلغي",
      db.query("SELECT status FROM adjustments WHERE id = %s",
               (a["doc_id"],))[0]["status"] == "cancelled")
rev = db.query("SELECT entry_date FROM journal_entries WHERE source_type = "
               "'adjustments' AND source_id = %s AND reverses_id IS NOT NULL",
               (a["doc_id"],))
check("فيه قيد عكسي واحد", len(rev) == 1, len(rev))
check("القيد العكسي في أول شهر مفتوح",
      rev and str(rev[0]["entry_date"]) == "2027-01-01",
      rev[0]["entry_date"] if rev else None)

lock.set_lock("")
print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
