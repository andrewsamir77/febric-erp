"""كل بند في القايمة بيفتح شاشته هو: تحويل المخازن ≠ تحويل المصابغ ≠ استكمال التجهيز."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from app import auth, db, demo_seed
from app.ui import theme
from app.ui.main_window import MainWindow
from app.ui.transfer_screens import DyeTransferScreen, WarehouseTransferScreen

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
demo_seed.seed()
admin = auth.login("admin", "admin")
qt = QApplication.instance() or QApplication(sys.argv)
qt.setStyle("Fusion")
qt.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
f = QFont(); f.setFamilies(theme.FONT_FAMILIES); f.setPointSize(11); qt.setFont(f)
qt.setStyleSheet(theme.qss())
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.No)
QMessageBox.warning = staticmethod(lambda *a, **k: None)

win = MainWindow(admin); win.resize(1280, 720); win.show(); qt.processEvents()


def click(title):
    for key, items in win.key_items.items():
        for it in items:
            if it.text(0) == title:
                win.nav.setCurrentItem(it)
                qt.processEvents(); qt.processEvents()
                return key, win.pages.get(key)
    return None, None


def page_titles(page):
    return [w.text() for w in page.findChildren(QLabel)
            if w.objectName() == "PageTitle"]


key_wh, wh = click("تحويل بين المخازن")
check("بند تحويل بين المخازن بيفتح مفتاحه الصح", key_wh == "transfer_wh", key_wh)
check("وشاشته هي تحويل المخازن", isinstance(wh, WarehouseTransferScreen), type(wh).__name__)
check("مش شاشة تحويل المصابغ", not isinstance(wh, DyeTransferScreen))
check("وعنوانها مكتوب عليها", page_titles(wh) == ["تحويل بين المخازن"], page_titles(wh))

key_dye, dye = click("تحويل بين المصابغ")
check("بند تحويل بين المصابغ بيفتح مفتاحه الصح", key_dye == "transfer_dye", key_dye)
check("وشاشته تحويل المصابغ", isinstance(dye, DyeTransferScreen), type(dye).__name__)
check("وعنوانها مكتوب عليها", page_titles(dye) == ["تحويل بين المصابغ"], page_titles(dye))

key_fin, fin = click("تحويل الخام لاستكمال التجهيز")
check("بند استكمال التجهيز بيفتح مفتاحه الصح", key_fin == "raw_finishing", key_fin)
check("وليه صفحة لوحده مش نفس صفحة المصابغ", fin is not dye, fin is dye)
check("وعنوانه مكتوب على الشاشة",
      page_titles(fin) == ["تحويل الخام لاستكمال التجهيز"], page_titles(fin))

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل بنود التحويل بتفتح شاشاتها الصح.")
