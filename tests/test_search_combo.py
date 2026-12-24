"""اختبار الكومبو اللي بيتكتب فيه ويصفّي (تعديل العميل رقم 2).

• الكتابة بتصفّي على جزء من الاسم، وبالكود كمان.
• الاختيار من اللستة المصفّاة بيرجّع نفس الكود المخزّن (currentData).
• الكتابة والخروج من الخانة بتثبّت المطابقة، والنص الغلط بيرجّع الاختيار القديم.
• البحث مش حساس لحالة الحروف.
• كل شاشات البرنامج بتستخدم الكومبو ده — مفيش كومبو قديم فاضل.
"""
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.ui.search_combo import SearchCombo

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


app = QApplication.instance() or QApplication(sys.argv)

ROWS = [(1, "قطن بيضاء"), (2, "قطن مقلم"), (3, "بوليستر"), (12, "كتان"),
        (21, "حرير"), (30, "شيفون")]


def make():
    c = SearchCombo()
    c.addItem("—", None)
    for code, name in ROWS:
        c.addItem(name, code)
    return c


# ---------- 1) التصفية بالاسم ----------
c = make()
c._typed("قطن")
check("الكتابة بتصفّي على جزء من الاسم", c._proxy.rowCount() == 2, c._proxy.rowCount())
c._typed("كتان")
check("كلمة كاملة بتصفّي لعنصر واحد", c._proxy.rowCount() == 1, c._proxy.rowCount())
c._typed("")
check("مسح النص بيرجّع كل العناصر", c._proxy.rowCount() == c.count(), c._proxy.rowCount())

# ---------- 2) التصفية بالكود ----------
c = make()
c._typed("12")
names = [c._proxy.index(i, 0).data() for i in range(c._proxy.rowCount())]
check("الكود بيصفّي زي الاسم", "كتان" in names, names)
c._typed("3")
names = [c._proxy.index(i, 0).data() for i in range(c._proxy.rowCount())]
check("الكود 3 بيلاقي شيفون 30", "شيفون" in names, names)

# ---------- 3) الاختيار من اللستة المصفّاة ----------
c = make()
c._typed("مقلم")
src = c._proxy.mapFromSource(c.model().index(c.findData(2), 0))
c._pick(src)
check("الاختيار من اللستة بيرجّع الكود الصح", c.currentData() == 2, c.currentData())
check("والاسم ظاهر في الخانة", c.currentText() == "قطن مقلم", c.currentText())

# ---------- 4) الكتابة والخروج = تثبيت المطابقة ----------
c = make()
c.setCurrentIndex(0)
c.lineEdit().setText("حرير")
c._commit()
check("كتابة الاسم والخروج بتثبّت الاختيار", c.currentData() == 21, c.currentData())
c2 = make()
c2.setCurrentIndex(c2.findData(3))
c2.lineEdit().setText("بوليستير")          # غلطة إملائية
c2._commit()
check("النص اللي مالوش مطابقة بيرجّع الاختيار القديم", c2.currentData() == 3,
      c2.currentData())
check("والخانة بترجع اسم الاختيار القديم", c2.currentText() == "بوليستر",
      c2.currentText())
c3 = make()
c3.lineEdit().setText("12")
c3._commit()
check("كتابة الكود والخروج بتختار العنصر", c3.currentData() == 12, c3.currentData())

# ---------- 5) مش حساس لحالة الحروف ----------
c = make()
c.addItem("Cotton White", 40)
c._typed("cotton")
check("البحث مش حساس لحالة الحروف",
      any(c._proxy.index(i, 0).data() == "Cotton White"
          for i in range(c._proxy.rowCount())))

# ---------- 6) الكومبو العادي لسه شغال زي الأول ----------
c = make()
c.setCurrentIndex(c.findData(30))
check("findData/setCurrentIndex/currentData زي الأول",
      c.currentData() == 30 and c.currentText() == "شيفون", c.currentData())

# ---------- 7) كل الشاشات بتستخدمه ----------
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ui = sorted(glob.glob(os.path.join(root, "app", "ui", "*.py")))
plain = []
for f in ui:
    if os.path.basename(f) == "search_combo.py":
        continue
    src_txt = open(f, encoding="utf-8").read()
    if "QComboBox(" in src_txt:
        plain.append(os.path.basename(f))
check("مفيش شاشة لسه بتعمل كومبو قديم", not plain, plain)
missing = []
for f in ui:
    if os.path.basename(f) == "search_combo.py":
        continue
    src_txt = open(f, encoding="utf-8").read()
    if "SearchCombo(" in src_txt and "from app.ui.search_combo import SearchCombo" not in src_txt:
        missing.append(os.path.basename(f))
check("كل شاشة بتستخدمه مستوردة الصح", not missing, missing)
count = sum(open(f, encoding="utf-8").read().count("SearchCombo(")
            for f in ui if os.path.basename(f) != "search_combo.py")
check("عدد الاختيارات في البرنامج اتغطّى", count >= 68, count)

# ---------- 8) اختيارات اللوط ----------
LOTS = [(101, "R0038/1#1 — شيفون / أحمر — عند المصبغة 250 كيلو، 25 توب"),
        (102, "R0039/1 — شيفون — عند المصبغة 1000 كيلو، 30 توب"),
        (103, "R0040/1 — قطن بيضاء — عند المصبغة 80 كيلو، 8 توب")]
lc = SearchCombo()
lc.addItem("—", None)
for lid, txt in LOTS:
    lc.addItem(txt, lid)
lc._typed("R0039")
names = [lc._proxy.index(i, 0).data() for i in range(lc._proxy.rowCount())]
check("كتابة رقم اللوط بتصفّي", names == ["R0039/1 — شيفون — عند المصبغة 1000 كيلو، 30 توب"],
      names)
lc._typed("قطن")
names = [lc._proxy.index(i, 0).data() for i in range(lc._proxy.rowCount())]
check("كتابة الصنف بتصفّي", len(names) == 1 and "قطن" in names[0], names)
lc._typed("أحمر")
names = [lc._proxy.index(i, 0).data() for i in range(lc._proxy.rowCount())]
check("كتابة اللون بتصفّي", len(names) == 1 and "أحمر" in names[0], names)

lot_pickers = []
for f in ui:
    if os.path.basename(f) == "search_combo.py":
        continue
    src_txt = open(f, encoding="utf-8").read()
    for line in src_txt.split("\n"):
        st = line.strip()
        if st.startswith("self.lot = ") and "SearchCombo" not in st:
            lot_pickers.append((os.path.basename(f), st))
check("كل اختيارات اللوط في البرنامج كومبو بيدوّر", not lot_pickers, lot_pickers)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات الكومبو اللي بيتكتب فيه نجحت.")
