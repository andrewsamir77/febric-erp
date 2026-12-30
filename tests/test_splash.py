"""شاشة الانتظار: بتظهر قبل تجهيز قاعدة البيانات وبتتقفل قبل شاشة الدخول.

• الشاشة بتتبني من غير ما تحتاج قاعدة بيانات (بتظهر قبل ما القاعدة تشتغل).
• النص بيتغيّر بالخطوة اللي بتحصل، ولو الشاشة مش موجودة مفيش أي خطأ.
• main.py بيعرضها قبل prepare_database وبيقفلها قبل شاشة الدخول.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.ui import splash as splash_ui

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


qt = QApplication.instance() or QApplication([])

s = splash_ui.show()
check("الشاشة بتتعرض", s is not None and s.isVisible())
check("نص البداية", s.text() == "جاري التشغيل...", s.text())

splash_ui.say(s, "جاري تجهيز قاعدة البيانات...")
check("النص بيتغيّر", s.text() == "جاري تجهيز قاعدة البيانات...", s.text())

check("مقاس ثابت", (s.width(), s.height()) == (splash_ui.WIDTH, splash_ui.HEIGHT),
      (s.width(), s.height()))

splash_ui.close(s)
check("بتتقفل", not s.isVisible())

# مش موجودة = مفيش خطأ
splash_ui.say(None, "أي نص")
splash_ui.close(None)
check("من غير شاشة مفيش خطأ", True)

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
main_src = open(os.path.join(root, "main.py"), encoding="utf-8").read()
check("main.py بيعرض الشاشة", "splash_ui.show()" in main_src)
check("main.py بيقفلها قبل الدخول",
      main_src.index("splash_ui.close(splash)") < main_src.index('"9) فتح شاشة الدخول"'))
check("الشاشة بتتقفل قبل رسالة خطأ القاعدة",
      "splash_ui.close(splash)" in main_src.split("StartupErrorDialog")[0])
check("prepare_database بتستقبل الشاشة", "def prepare_database(splash=None)" in main_src)

if fails:
    print("FAILED:", fails)
    sys.exit(1)
print("ALL OK")
