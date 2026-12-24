"""اختبار شاشة التحويل بين المصابغ: كيلو وعدد للسطر (تعديل العميل رقم 4).

• الخانة فيها كيلو وعدد جنب اللوط.
• اختيار اللوط بيفتح الكيلو والعدد على اللي عنده، والمستخدم يعدّلهم.
• جزء من اللوط بيتضاف كسطر بكميته، والباقي بيفضل على اللوط.
• أكتر من المتاح بيترفض وما بيتضافش سطر.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from PySide6.QtWidgets import QApplication, QMessageBox

from app import auth, db, demo_seed
from app.services import context, purchases
from app.ui.transfer_screens import DyeTransferScreen

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
demo_seed.seed()
context.set_user(auth.login("admin", "admin"))
purchases.create_purchase("raw", "2026-12-21", 1, 1, "R-UI", "", [
    {"product_id": 1, "kilos": 100, "count_tops": 10}])
lot = db.query("SELECT id, lot_no FROM lots WHERE lot_no LIKE 'R%' AND stage='raw' "
               "ORDER BY id DESC LIMIT 1")[0]

app = QApplication.instance() or QApplication(sys.argv)
screen = DyeTransferScreen(auth.login("admin", "admin"))
screen.from_dh.setCurrentIndex(screen.from_dh.findData(1))
app.processEvents()

check("الشاشة فيها خانة كيلو", hasattr(screen, "kilos"))
check("والشاشة فيها خانة عدد", hasattr(screen, "count"))
idx = screen.lot.findData(lot["id"])
check("اللوط الخام ظاهر عند المصبغة", idx >= 0, screen.lot.count())
screen.lot.setCurrentIndex(idx)
app.processEvents()
check("الكيلو بيتفتح على اللي عند المصبغة",
      Decimal(str(screen.kilos.value())) == Decimal("100"), screen.kilos.value())
check("والعدد كمان", screen.count.value() == 10, screen.count.value())

warnings = []
QMessageBox.warning = staticmethod(lambda *a, **k: warnings.append(a[2] if len(a) > 2 else ""))

screen.kilos.setValue(40)
screen.count.setValue(4)
screen.add_line()
check("سطر بجزء من اللوط اتضاف", len(screen.lines) == 1, len(screen.lines))
if screen.lines:
    check("السطر شايل 40 كيلو", screen.lines[0]["kilos"] == Decimal("40"),
          screen.lines[0]["kilos"])
    check("والعدد 4", screen.lines[0]["count_tops"] == 4, screen.lines[0]["count_tops"])

screen.kilos.setValue(80)
screen.count.setValue(8)
screen.add_line()
check("أكتر من الباقي بيترفض", len(screen.lines) == 1, len(screen.lines))
check("وفيه رسالة تنبيه", bool(warnings), warnings)

screen.kilos.setValue(60)
screen.count.setValue(6)
screen.add_line()
check("الباقي كله ينفع يتحول", len(screen.lines) == 2, len(screen.lines))

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات شاشة تحويل المصابغ نجحت.")
