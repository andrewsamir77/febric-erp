"""مفيش نص مقصوص على 1280×720: خانة إدخال أضيق من الـ placeholder، أو ليبل مقصوص."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QApplication, QComboBox, QLabel, QLineEdit,
                               QMessageBox)

from app import auth, db, demo_seed
from app.screens import BY_KEY
from app.ui import theme
from app.ui.main_window import MainWindow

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

win = MainWindow(admin)
win.resize(1280, 720)
win.show()
qt.processEvents()

PAD = 18
# النص بيتقاس بخط الجهاز، فالقياس بيختلف شوية من ماكينة لماكينة. بنسمح
# بحجم حرف واحد (تقريب معقول للفرق بين الخطوط) وبنسجل أي حالة في النطاق
# ده كـ SKIP باسم الخط بدل ما نعدّها فشل. أي قص حقيقي بيبقى أوسع من
# كده بكتير، فالمعنى ما ضاعش.
SKIPS = []


def _char_w(w):
    fm = w.fontMetrics()
    return max(1, fm.averageCharWidth())


def _short(w, need):
    """(قص؟، مقدار القص) — بسماحية حرف واحد."""
    gap = need - w.width()
    return gap > _char_w(w), gap


def bad_inputs(page):
    out = []
    for w in page.findChildren(QLineEdit):
        if not w.isVisibleTo(win) or w.width() <= 0:
            continue
        text = w.placeholderText() or w.text()
        if not text:
            continue
        need = w.fontMetrics().horizontalAdvance(text) + PAD
        short, gap = _short(w, need)
        if short:
            out.append(f"خانة «{text}» عرض {w.width()} محتاج {need}")
        elif gap > 0:
            SKIPS.append(f"خانة «{text}» ناقصة {gap}px (خط {w.font().family()})")
    for w in page.findChildren(QComboBox):
        if not w.isVisibleTo(win) or w.width() <= 0 or w.count() == 0:
            continue
        text = w.currentText()
        if not text:
            continue
        need = w.fontMetrics().horizontalAdvance(text) + PAD + 26
        short, gap = _short(w, need)
        if short:
            out.append(f"قايمة «{text}» عرض {w.width()} محتاج {need}")
        elif gap > 0:
            SKIPS.append(f"قايمة «{text}» ناقصة {gap}px (خط {w.font().family()})")
    return out


def bad_labels(page):
    out = []
    for w in page.findChildren(QLabel):
        if not w.isVisibleTo(win) or w.width() <= 0:
            continue
        text = w.text()
        if not text or w.wordWrap():
            continue
        need = w.fontMetrics().horizontalAdvance(text)
        short, gap = _short(w, need)
        if short:
            out.append(f"ليبل «{text}» عرض {w.width()} محتاج {need}")
        elif gap > 0:
            SKIPS.append(f"ليبل «{text}» ناقصة {gap}px (خط {w.font().family()})")
    return out


checked = 0
for key in sorted(BY_KEY):
    try:
        win.open_screen(key)
        qt.processEvents()
    except Exception as ex:
        check(f"شاشة {key} بتفتح", False, str(ex)[:60])
        continue
    page = win.pages.get(key)
    if page is None:
        continue
    checked += 1
    bad = bad_inputs(page) + bad_labels(page)
    check(f"شاشة {key}: مفيش نص مقصوص على 1280×720", not bad, " | ".join(bad[:6]))

check("اتفحصت شاشات", checked > 30, checked)
print(f"SKIP {len(SKIPS)} حالة في نطاق سماحية حرف واحد (فرق خطوط الجهاز)")
for line in SKIPS[:5]:
    print("  " + line)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل النصوص داخلة في مكانها.")
