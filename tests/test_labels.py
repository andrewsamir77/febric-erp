"""اختبار صفحة ملصقات Zebra (100×70 مم) — HTML للمتصفح، ملصق لكل توب."""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services import label_page
from app.ui import printing

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


lot = {"lot_no": "P0001/1", "product": "قطن ساطع", "color": "أبيض - 1"}

# ---------- 1) عدد الملصقات = عدد التوبات ----------
labels = label_page.labels_for_lot(lot, 20)
check("20 توب = 20 ملصق", len(labels) == 20, len(labels))
check("كل ملصق نفس اللوط والباركود",
      all(x["lot_no"] == "P0001/1" for x in labels))
check("الملصق فيه رقم التوب وعدده", labels[0]["index"] == 1 and labels[0]["count"] == 20,
      (labels[0]["index"], labels[0]["count"]))
check("توب واحد = ملصق واحد", len(label_page.labels_for_lot(lot, 1)) == 1)
check("عدد صفر ما يعملش صفحة فاضية", len(label_page.labels_for_lot(lot, 0)) == 1,
      len(label_page.labels_for_lot(lot, 0)))

# ---------- 2) المقاس في الـCSS ----------
html = label_page.build_html(labels)
check("مقاس الصفحة 100×70 مم في @page",
      "@page { size: 100mm 70mm; margin: 0; }" in html, "@page")
check("كل ملصق في صفحة لوحده",
      html.count("page-break-after: always") >= 1 and html.count('class="label"') == 20,
      html.count('class="label"'))
check("اسم نوع القماش في الملصق", "قطن ساطع" in html)
check("اللون في الملصق", "أبيض - 1" in html)
check("سطر التحذير الأسود", label_page.WARNING in html, label_page.WARNING)
check("سطر صنع في مصر", "Made In Egypt" in html and "صنع في مصر" in html)
check("اللوجو موجود في الصفحة", 'class="logo"' in html)
check("اللوجو ملف حقيقي", os.path.exists(label_page.LOGO_PATH), label_page.LOGO_PATH)

# ---------- 3) الباركود ----------
modules = printing.code128_modules("P0001/1")
bars = sum(1 for is_bar, _ in modules if is_bar)
svg = label_page.barcode_svg("P0001/1")
check("الباركود SVG فيه عدد الشرط الصح", svg.count("<rect") == bars,
      (svg.count("<rect"), bars))
check("الباركود بارتفاع 13 مم", 'height="13.0mm"' in svg, svg[:80])
try:
    label_page.barcode_svg("لوط-عربي")
    check("الباركود بيرفض العربي", False)
except ValueError as ex:
    check("الباركود بيرفض العربي", "غير مدعوم" in str(ex), str(ex)[:40])

# ---------- 4) الملف اللي بيتفتح ----------
folder = tempfile.mkdtemp(prefix="labels_test_")
path = label_page.write_page(labels, folder=folder)
check("ملف HTML اتكتب", os.path.exists(path), path)
check("اللوجو اتنسخ جنب الملف",
      os.path.exists(os.path.join(folder, "logo_geheny_mark.png")),
      os.listdir(folder))

# ---------- 5) معاينة PDF: عدد الصفحات والمقاس ----------
chrome = shutil.which("google-chrome") or shutil.which("chromium") or \
    shutil.which("chromium-browser")
if chrome:
    pdf = os.path.join(folder, "labels.pdf")
    subprocess.run([chrome, "--headless", "--disable-gpu", "--no-sandbox",
                    f"--print-to-pdf={pdf}", "--no-pdf-header-footer",
                    "file://" + path], capture_output=True, timeout=120)
    from pypdf import PdfReader
    reader = PdfReader(pdf)
    check("المعاينة: 20 صفحة", len(reader.pages) == 20, len(reader.pages))
    box = reader.pages[0].mediabox
    w_mm = float(box.width) / 72 * 25.4
    h_mm = float(box.height) / 72 * 25.4
    check("المعاينة: عرض الصفحة 100 مم", abs(w_mm - 100) <= 1.0, round(w_mm, 1))
    check("المعاينة: طول الصفحة 70 مم", abs(h_mm - 70) <= 1.0, round(h_mm, 1))
    text = reader.pages[0].extract_text() or ""
    check("المعاينة: أول صفحة فيها اللوط", "P0001/1" in text, text[:60])
else:
    # الأربعة دول بيقيسوا PDF المتصفح نفسه (مقاس الصفحة والنص)، ومفيش بديل
    # من غير متصفح. بنعلنها في سطر واضح علشان رقم السويت يبقى مفهوم:
    # 23 تأكيد بالمتصفح، و19 من غيره.
    print("SKIP 4 تأكيدات: مفيش Chrome/chromium على PATH — مقاس صفحة الملصق "
          "في PDF ما اتقاسش (السويت بيسجل 19 بدل 23)")

# ---------- 6) المقاس الافتراضي في الإعدادات ----------
db_ok = True
try:
    from app import db
    from app.services import settings
    db.init_schema()
    w, h = printing.label_size_cm()
    check("الإعدادات: الملصق 10×7 سم", (w, h) == (10.0, 7.0), (w, h))
except Exception as ex:
    check("الإعدادات: الملصق 10×7 سم", False, str(ex)[:60])

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
