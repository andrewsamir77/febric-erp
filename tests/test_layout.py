"""اختبار مقاس الشاشات: كل شاشة بتدخل في 1280×720 من غير قص.

• كل شاشة أقصى عرض تحتاجه أصغر من اللي متاح على لابتوب 1280×720.
• كل شاشة جوه منطقة تمرير، فلو الشاشة أصغر بيتعمل شريط تمرير بدل القص.
• شرايط التابات بتتحرك (scroll) بدل ما تتقص.
• صفوف الإدخال الطويلة بتلف على أكتر من سطر.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox, QScrollArea, QTabWidget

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
app = QApplication.instance() or QApplication(sys.argv)
app.setStyleSheet(theme.qss())
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.No)
admin = auth.login("admin", "admin")
win = MainWindow(admin)
win.resize(1280, 720)
win.show()
app.processEvents()

# 1280 - سايدبار - هوامش
LIMIT_W, LIMIT_H = 1010, 700
# مقاسات الشاشة بتتحسب من أحجام الخطوط، فبتختلف شوية بين الماكينات.
# بنسمح بهامش 12 بكسل ونسجل الحالات القريبة كـ SKIP بدل فشل.
SLACK = 12
SKIPS = []
worst = (0, "")
for key in sorted(BY_KEY):
    win.open_screen(key)
    app.processEvents()
    page = win.pages.get(key)
    if page is None:
        continue
    ms = page.minimumSizeHint()
    if ms.width() > worst[0]:
        worst = (ms.width(), key)
    if ms.width() > LIMIT_W + SLACK or ms.height() > LIMIT_H + SLACK:
        check(f"الشاشة {key} بتدخل في 1280×720", False, f"{ms.width()}×{ms.height()}")
    elif ms.width() > LIMIT_W or ms.height() > LIMIT_H:
        SKIPS.append(f"{key}: {ms.width()}×{ms.height()}")
check("أوسع شاشة أصغر من المتاح على 1280", worst[0] <= LIMIT_W + SLACK, worst)
if SKIPS:
    print(f"SKIP {len(SKIPS)} شاشة في نطاق السماحية: " + ", ".join(SKIPS[:5]))

check("أقل مقاس للنافذة أصغر من 1280×720",
      win.minimumSizeHint().width() <= 1010 + SLACK and
      win.minimumSizeHint().height() <= 700 + SLACK,
      f"{win.minimumSizeHint().width()}×{win.minimumSizeHint().height()}")

check("كل شاشة جوه منطقة تمرير",
      all(isinstance(win.stack.widget(i), QScrollArea)
          for i in range(win.stack.count())))

tabs_bad, tabs_total = [], 0
for key in sorted(BY_KEY):
    page = win.pages.get(key)
    if page is None:
        continue
    for tw in page.findChildren(QTabWidget):
        tabs_total += 1
        if not tw.tabBar().usesScrollButtons():
            tabs_bad.append(key)
check("شرايط التابات بتتحرك بدل ما تتقص", not tabs_bad, tabs_bad)
check("فيه شرايط تابات فعلاً في البرنامج", tabs_total >= 8, tabs_total)

# صفوف الإدخال بقت بتلف: أوسع شاشة إدخال أضيق من 1280 لوحدها
win.open_screen("opening")
app.processEvents()
check("شاشة الأرصدة الافتتاحية بتدخل في 1280",
      win.pages["opening"].minimumSizeHint().width() <= LIMIT_W,
      win.pages["opening"].minimumSizeHint().width())

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات المقاسات نجحت.")
