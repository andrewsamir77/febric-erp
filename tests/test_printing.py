"""اختبار الطباعة والباركود (spec §6.2 و§6.3).

• الباركود Code128B صحيح: كود البداية، رقم التحقق، كود التوقف، وعدد الموديولات.
• المستند A4، وفيه اسم المحل وبيانات المستند والإجمالي.
• الملصق 10×7 سم (من الإعدادات)، عدد صفحاته = عدد الأتواب، وكل صفحة فيها اللوط
  والصنف واللون والباركود.
"""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app import db
from app.services import settings
from app.ui import printing

fails = []
app = QApplication.instance() or QApplication(sys.argv)


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def pdf_pages(path):
    out = subprocess.run(["pdfinfo", path], capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith("Pages:"):
            return int(line.split()[1])
    return 0


def pdf_size(path):
    out = subprocess.run(["pdfinfo", path], capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith("Page size:"):
            parts = line.replace("Page size:", "").split()
            # "595 x 842 pts (A4)"
            return float(parts[0]), float(parts[2])
    return 0, 0


def pdf_text(path):
    """نص الـ PDF بعد إرجاع الحروف العربية لأصلها (Qt بيكتبها في صورة عرضية)."""
    import unicodedata
    raw = subprocess.run(["pdftotext", path, "-"], capture_output=True,
                         text=True).stdout
    text = unicodedata.normalize("NFKC", raw)
    for mark in ("\u200e", "\u200f", "\u202a", "\u202b", "\u202c", "\u061c"):
        text = text.replace(mark, "")
    return text


db.init_schema()
settings.set("company_name", "شركة النور لتجارة الأقمشة")

# ---------- 1) الباركود Code128B ----------
values = printing.code128_values("P0001/1")
check("باركود بيبدأ بـ Start B", values[0] == printing.START_B, values[0])
check("باركود بينتهي بـ Stop", values[-1] == printing.STOP, values[-1])
check("عدد القيم = بيانات + 3", len(values) == len("P0001/1") + 3, len(values))
# التحقق اليدوي: 104 + Σ(i × قيمة الحرف)
expect_sum = printing.START_B
for i, ch in enumerate("P0001/1", 1):
    expect_sum += i * (ord(ch) - 32)
check("رقم التحقق صح", values[-2] == expect_sum % 103, (values[-2], expect_sum % 103))
modules = printing.code128_modules("P0001/1")
check("عدد الموديولات = 11 × الرموز + 13",
      sum(m for _, m in modules) == 11 * (len(values) - 1) + 13,
      sum(m for _, m in modules))
check("أول موديول شرطة", modules[0][0] is True)
try:
    printing.code128_values("لوط عربي")
    check("الباركود بيرفض الحروف العربية", False)
except ValueError:
    check("الباركود بيرفض الحروف العربية", True)

# ---------- 2) مستند A4 ----------
doc = os.path.join(tempfile.gettempdir(), "test_doc.pdf")
printing.document_pdf(doc, "فاتورة بيع", settings.get("company_name"),
                      [("التاريخ", "2026-12-17"), ("العميل", "محل الأناقة")],
                      ["الصنف", "كيلو", "سعر", "إجمالي"],
                      [["قطن سادة", "10.500", "150", "1575.00"],
                       ["كتان", "5.000", "120", "600.00"]],
                      ["الإجمالي", "", "", "2175.00"])
check("ملف المستند اتكتب", os.path.exists(doc) and os.path.getsize(doc) > 1000)
w, h = pdf_size(doc)
check("مقاس الورق A4", abs(w - 595) < 3 and abs(h - 842) < 3, (w, h))
check("المستند صفحة واحدة", pdf_pages(doc) == 1, pdf_pages(doc))
text = pdf_text(doc)
check("اسم المحل في المستند", "النور" in text)
check("الإجمالي في المستند", "2175.00" in text)
check("اسم الصنف في المستند", "قطن" in text)

# ---------- 3) الملصقات ----------
lab = os.path.join(tempfile.gettempdir(), "test_labels.pdf")
path, copies = printing.labels_pdf(lab, "P0001/1", "قطن سادة", "أبيض", "120.000", 20)
check("ملف الملصقات اتكتب", os.path.exists(lab) and os.path.getsize(lab) > 1000)
check("عدد الملصقات = عدد الأتواب", copies == 20 and pdf_pages(lab) == 20,
      (copies, pdf_pages(lab)))
w, h = pdf_size(lab)
check("مقاس الملصق 10×7 سم (Zebra)", abs(w - 283) < 3 and abs(h - 198) < 3, (w, h))
ltext = pdf_text(lab)
check("اللوط على الملصق", "P0001/1" in ltext)
check("الصنف على الملصق", "قطن" in ltext)
check("اللون على الملصق", "أبيض" in ltext)

# ---------- 4) المقاس من الإعدادات ----------
settings.set("label_width_cm", "5")
lab2 = os.path.join(tempfile.gettempdir(), "test_labels2.pdf")
printing.labels_pdf(lab2, "P0002/1", "كتان", "أسود", "50.000", 3)
w2, h2 = pdf_size(lab2)
check("المقاس بيتغير من الإعدادات", abs(w2 - 142) < 3 and abs(h2 - 198) < 3, (w2, h2))
check("عدد الملصقات اتغير", pdf_pages(lab2) == 3, pdf_pages(lab2))
settings.set("label_width_cm", "10")

# ---------- 5) توب واحد = ملصق واحد ----------
lab3 = os.path.join(tempfile.gettempdir(), "test_labels3.pdf")
_, c3 = printing.labels_pdf(lab3, "P0003/1", "قطن", "أبيض", "10.000", 1)
check("توب واحد ملصق واحد", c3 == 1 and pdf_pages(lab3) == 1, (c3, pdf_pages(lab3)))

# ---------- 6) مسار الطباعة بعد الحفظ ----------
from app.ui import print_flow

folder = tempfile.mkdtemp(prefix="print_test_")
paths = print_flow.build_documents(
    "فاتورة بيع", [("التاريخ", "2026-12-17")], ["الصنف", "كيلو"],
    [["قطن سادة", "10.500"]], ["الإجمالي", "10.500"],
    labels=[("P0001/1", "قطن سادة", "أبيض", "120.000", 4)], folder=folder)
check("مسار الطباعة عمل ملفين (مستند + ملصقات)", len(paths) == 2, paths)
check("المستند اتكتب في المجلد", os.path.exists(paths[0]), paths[0])
check("الملصقات اتكتبت", os.path.exists(paths[1]) and pdf_pages(paths[1]) == 4,
      pdf_pages(paths[1]) if os.path.exists(paths[1]) else None)
check("اسم الملف مافيهوش رموز ممنوعة", "/" not in os.path.basename(paths[0]),
      os.path.basename(paths[0]))

# ---------- 7) السؤال بعد الحفظ في الشاشات ----------
from datetime import date as _date
from decimal import Decimal
from PySide6.QtWidgets import QMessageBox
from app.ui import dye_receipt_screen, returns_screens, transfer_screens

print_flow.ask = lambda parent: True          # «عايز تطبع؟» = أيوه
print_flow.open_files = lambda paths: None     # مفيش فتح ملفات في الاختبار
opened = []
_real_build = print_flow.build_documents
print_flow.build_documents = lambda *a, **k: (opened.append(a[0]), _real_build(*a, **k))[1]


class _Py:
    def toPython(self):
        return _date(2026, 12, 17)


class _Date:
    def date(self):
        return _Py()


class _Combo:
    def __init__(self, t):
        self.t = t

    def currentText(self):
        return self.t


class _Screen:
    def __init__(self, **kw):
        self.date = _Date()
        self.__dict__.update(kw)


lines6 = [{"product": "قطن سادة", "lot_no": "P0001/1", "color": "أبيض",
           "kilos": Decimal("10.500"), "count_tops": 5, "price": Decimal("165.25")}]
ret = _Screen(supplier=_Combo("مورد النور"), customer=_Combo("محمد"),
              warehouse=_Combo("المخزن الرئيسي"), dyehouse=None, lines=lines6)
res = {"sys_no": "1001", "total": Decimal("1735.13")}
returns_screens.offer_print(ret, res, "supplier")
returns_screens.offer_print(ret, res, "customer")
check("مرتجع مورد ومرتجع عميل بيطبعوا A4", opened[-2:] == ["مرتجع مورد", "مرتجع عميل"],
      opened[-2:])

dye = _Screen(dyehouse=_Combo("مصبغة الأمل"), warehouse=_Combo("المخزن الرئيسي"),
              lines=[{"product": "قطن", "color": "أبيض", "raw_kilos": Decimal("12.000"),
                      "finished_kilos": Decimal("11.400"), "count_tops": 6}])
dye_receipt_screen.offer_print(dye, {"sys_no": "2001"})
check("إذن الاستلام بيطبع A4", opened[-1] == "إذن استلام من المصبغة", opened[-1])

tr = _Screen(from_wh=_Combo("الرئيسي"), to_wh=_Combo("الفرع"),
             lines=[{"product": "قطن", "lot_no": "P0001/1", "color": "أبيض",
                     "kilos": Decimal("5.000"), "count_tops": 3}])
transfer_screens.offer_print(tr, {"sys_no": "3001"}, "warehouse")
check("التحويل بين المخازن بيطبع A4", opened[-1] == "تحويل بين المخازن", opened[-1])
tr2 = _Screen(from_dh=_Combo("الأمل"), to_dh=_Combo("النور"),
              lines=[{"product": "قطن", "lot_no": "P0001/1", "color": "أبيض",
                      "kilos": Decimal("5.000"), "count_tops": 3}])
transfer_screens.offer_print(tr2, {"sys_no": "3002"}, "dyehouse")
check("التحويل بين المصابغ بيطبع A4", opened[-1] == "تحويل بين المصابغ", opened[-1])

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
