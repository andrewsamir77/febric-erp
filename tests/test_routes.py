"""كل بند في القايمة بيفتح شاشته هو — بنود التحويل والتسعير وكل الباقي.

• كل بند ليه صفحة خاصة، ومفيش صفحتين بيتشاركوا نفس الكائن.
• التحويلات: المخازن ≠ المصابغ ≠ استكمال التجهيز، وكل واحدة عنوانها عليها.
• التسعير: الخام ≠ الجاهز ≠ المصابغ، وكل واحدة بتسعّر نوع مستندها.
"""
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
from app.ui.pricing_screen import PricingScreen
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


def items():
    """(اسم البند، المفتاح، عنصر الشجرة) لكل بند فعلي في القايمة."""
    out = []
    for key, lst in win.key_items.items():
        for it in lst:
            out.append((it.text(0), key, it))
    return out


def click(title, key):
    for name, k, it in items():
        if k == key and name == title:
            win.nav.setCurrentItem(it)
            qt.processEvents(); qt.processEvents()
            return True
    return False


def page_titles(page):
    return [w.text() for w in page.findChildren(QLabel)
            if w.objectName() == "PageTitle"]


# ---------- 1) كل بند بيفتح صفحته ----------
seen = {}
bad = []
for name, key, it in items():
    if key == "home":
        continue
    ok = click(name, key)
    if not ok:
        bad.append(f"{name}: مش موجود في القايمة")
        continue
    page = win.pages.get(key)
    area = win.areas.get(key)
    if page is None or area is None:
        bad.append(f"{name}: مفيش صفحة")
        continue
    if win.stack.currentWidget() is not area:
        bad.append(f"{name}: الضغط مفتحش صفحته")
    if id(page) in seen and seen[id(page)] != key:
        bad.append(f"{name}: بيشارك صفحة {seen[id(page)]}")
    seen[id(page)] = key
check(f"كل بنود القايمة ({len(items())} بند) بتفتح صفحاتها", not bad, " | ".join(bad[:6]))

# ---------- 2) التحويلات ----------
key_wh, wh = click("تحويل بين المخازن", "transfer_wh"), win.pages.get("transfer_wh")
check("تحويل بين المخازن = شاشة المخازن", isinstance(wh, WarehouseTransferScreen), type(wh).__name__)
check("عنوانها عليها", page_titles(wh) == ["تحويل بين المخازن"], page_titles(wh))
click("تحويل بين المصابغ", "transfer_dye"); dye = win.pages.get("transfer_dye")
check("تحويل بين المصابغ = شاشة المصابغ", isinstance(dye, DyeTransferScreen), type(dye).__name__)
check("عنوانها عليها", page_titles(dye) == ["تحويل بين المصابغ"], page_titles(dye))
click("تحويل الجاهز لاستكمال التجهيز", "raw_finishing"); fin = win.pages.get("raw_finishing")
check("استكمال التجهيز صفحة لوحده", fin is not dye)
check("وعنوانه على الشاشة",
      page_titles(fin) == ["تحويل الجاهز لاستكمال التجهيز"], page_titles(fin))

# ---------- 3) التسعير ----------
want = [("تسعير الخام", "pricing_raw", "raw"),
        ("تسعير الجاهز", "pricing_ready", "ready"),
        ("تسعير المصابغ", "pricing_dye", "dye")]
pages = []
for title, key, kind in want:
    click(title, key)
    page = win.pages.get(key)
    pages.append(page)
    check(f"{title}: شاشة تسعير من نوعها", isinstance(page, PricingScreen) and page.kind == kind,
          getattr(page, "kind", type(page).__name__))
    check(f"{title}: عنوانها مكتوب عليها", page_titles(page) == [title], page_titles(page))
    rows = page.rows
    kinds = {r["doc_type"] for r in rows}
    check(f"{title}: القايمة فيها مستندات نوعها بس", kinds <= {kind}, kinds)
check("التلات شاشات تسعير مختلفة عن بعض", len({id(p) for p in pages}) == 3)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل البنود بتفتح شاشاتها الصح.")
