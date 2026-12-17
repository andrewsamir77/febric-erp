"""صفحة ملصقات للمتصفح (§6.3): 100×70 مم، ملصق لكل توب، تطلع من درايفر Zebra
على ويندوز (HTML مش ZPL) عشان العربي يطلع مظبوط."""

import os
import shutil
import tempfile
import webbrowser
from decimal import Decimal
from html import escape

from app.ui import printing

LABEL_W_MM = 100
LABEL_H_MM = 70

WARNING = "يرجى عدم قص القماش قبل فحصه أو فرزته"
MADE_IN = "Made In Egypt - صنع في مصر"
BRAND = "الجهيني تكس"
LEGAL = "الجهيني لصناعة وتجارة الأقمشة"

LOGO_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "ui", "assets", "logo_geheny.jpg")


def barcode_svg(data, height_mm=13.0, quiet=10):
    """باركود Code128 كـ SVG (نفس محرك الطباعة) — بيتطبع من المتصفح."""
    modules = printing.code128_modules(data)
    total = sum(m for _, m in modules) + quiet * 2
    bars = []
    x = quiet
    for is_bar, count in modules:
        if is_bar:
            bars.append(f'<rect x="{x}" y="0" width="{count}" height="100"/>')
        x += count
    return (f'<svg class="bc" viewBox="0 0 {total} 100" preserveAspectRatio="none" '
            f'height="{height_mm}mm" width="100%" xmlns="http://www.w3.org/2000/svg">'
            + "".join(bars) + "</svg>")


CSS = f"""
@page {{ size: {LABEL_W_MM}mm {LABEL_H_MM}mm; margin: 0; }}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; background: #fff; }}
body {{ font-family: Tahoma, "Segoe UI", Arial, sans-serif; color: #000; }}
.label {{
  width: {LABEL_W_MM}mm; height: {LABEL_H_MM}mm; padding: 1.6mm 3.5mm 1.2mm 3.5mm;
  display: flex; flex-direction: column; align-items: stretch;
  page-break-after: always; break-after: page; overflow: hidden;
}}
.label:last-child {{ page-break-after: auto; break-after: auto; }}
.logo {{ height: 10mm; display: block; margin: 0.6mm auto 0.4mm auto; }}
.brand {{
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 2mm; margin-bottom: 0;
}}
.brand b {{ font-size: 4mm; font-weight: 700; }}
.brand span {{ font-size: 2.5mm; }}
.qtyline {{
  display: flex; align-items: baseline; justify-content: space-between;
  font-size: 3.6mm; font-weight: 700; margin: 0.8mm 0 0.6mm 0;
}}
.qtyline .cur {{ font-weight: 700; }}
.fields {{ font-size: 3.2mm; line-height: 1.22; }}
.fields div {{ display: flex; justify-content: flex-start; gap: 2mm; }}
.fields b {{ font-weight: 700; }}
.bc-wrap {{ margin: 0.8mm 0 0.6mm 0; }}
.bc text {{ font-size: 0; }}
.lotno {{ text-align: center; font-size: 3.1mm; letter-spacing: 0.5mm; margin-bottom: 0.6mm; }}
.warn {{
  background: #000; color: #fff; text-align: center; font-weight: 700;
  font-size: 3.1mm; padding: 0.9mm 0;
}}
.made {{ text-align: center; font-size: 3mm; margin-top: 0.8mm; }}
"""


def _num(value, money_places=False):
    """رقم مقروء: الكيلو من غير أصفار زيادة، والسعر بخانتين (95.50)."""
    if value in (None, ""):
        return ""
    try:
        d = Decimal(str(value))
    except Exception:
        return str(value)
    if money_places:
        return f"{d:.2f}"
    d = d.normalize()
    text = format(d, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _qty_price_html(item):
    """سطر واحد: الكمية على اليمين وكلمة «جنيه» على الشمال (مش فوق بعض)."""
    kilos = _num(item.get("kilos"))
    price = _num(item.get("price"), money_places=True)
    qty_text = f"الكمية : {kilos} كيلو" if kilos else "الكمية : —"
    price_text = f"{price} جنيه" if price else "— جنيه"
    return (f'<div class="qtyline"><span class="qty">{qty_text}</span>'
            f'<span class="cur">{price_text}</span></div>')


def _label_html(item, logo_src):
    lot_no = str(item.get("lot_no") or "")
    product = escape(str(item.get("product") or "—"))
    color = escape(str(item.get("color") or "—"))
    index = item.get("index")
    count = item.get("count")
    top_line = ""
    if index and count:
        top_line = (f'<div class="lotno">توب {index} من {count} — {escape(lot_no)}</div>')
    else:
        top_line = f'<div class="lotno">{escape(lot_no)}</div>'
    return f"""<section class="label">
  <div class="brand"><b>{BRAND}</b><span>{LEGAL}</span></div>
  <img class="logo" src="{logo_src}" alt="{BRAND}">
  <div class="fields">
    <div><span>نوع القماش :</span><b>{product}</b></div>
    <div><span>اللون :</span><b>{color}</b></div>
    <div><span>الباركود :</span><b>{escape(lot_no)}</b></div>
  </div>
  <div class="bc-wrap">{barcode_svg(lot_no, height_mm=11.0)}</div>
  {_qty_price_html(item)}
  {top_line}
  <div class="warn">{WARNING}</div>
  <div class="made">{MADE_IN}</div>
</section>"""


def build_html(labels, logo_path=LOGO_PATH, logo_name="logo_geheny.jpg"):
    """HTML كامل: ملصق لكل عنصر في labels."""
    body = "\n".join(_label_html(item, logo_name) for item in labels)
    return f"""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<title>ملصقات — الجهيني تكس</title>
<style>{CSS}</style>
</head>
<body>
{body}
</body>
</html>
"""


def labels_for_lot(lot, tops):
    """ملصق لكل توب لنفس اللوط (نفس الباركود واللوط)."""
    tops = max(int(tops or 1), 1)
    return [{"lot_no": lot["lot_no"], "product": lot.get("product"),
             "color": lot.get("color"), "kilos": lot.get("kilos"),
             "price": lot.get("price"), "index": i, "count": tops}
            for i in range(1, tops + 1)]


def write_page(labels, folder=None, logo_path=LOGO_PATH):
    """بيكتب ملف HTML واللوجو جنبه ويرجع مسار الملف."""
    folder = folder or tempfile.mkdtemp(prefix="fabric_labels_")
    os.makedirs(folder, exist_ok=True)
    logo_name = "logo_geheny.jpg"
    if logo_path and os.path.exists(logo_path):
        shutil.copyfile(logo_path, os.path.join(folder, logo_name))
    else:
        logo_name = ""
    path = os.path.join(folder, "labels.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(build_html(labels, logo_path, logo_name))
    return path


def open_page(labels, folder=None):
    """بيفتح صفحة الملصقات في المتصفح الافتراضي (الطبع من المتصفح على درايفر Zebra)."""
    path = write_page(labels, folder)
    webbrowser.open("file://" + path)
    return path
