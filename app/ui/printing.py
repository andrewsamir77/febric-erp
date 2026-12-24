"""الطباعة والباركود (spec §6.2 و §6.3).

• المستندات بتطلع A4، والملصق 7×10 سم (المقاس إعداد قابل للتعديل).
• الباركود Code128B = رقم اللوط، ومكتوب بنفسنا (مفيش مكتبة خارجية).
• التصميم مستقل عن موديل الطابعة: بنطلع PDF بالمقاس بالظبط، والمستخدم بيطبع
  أو بيفتح الملف على جهازه — لما يتحدد موديل طابعة الملصقات يتضاف محرك ليها.
"""

from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt
from PySide6.QtGui import QFont, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen

from app import trial
from app.services import settings

# جداول Code128 (القيم 0 إلى 106) — كل نمط 6 أرقام: عرض الشرطة/الفراغ بالموديول
CODE128 = [
    "212222", "222122", "222221", "121223", "121322", "131222", "122213", "122312",
    "132212", "221213", "221312", "231212", "112232", "122132", "122231", "113222",
    "123122", "123221", "223211", "221132", "221231", "213212", "223112", "312131",
    "311222", "321122", "321221", "312212", "322112", "322211", "212123", "212321",
    "232121", "111323", "131123", "131321", "112313", "132113", "132311", "211313",
    "231113", "231311", "112133", "112331", "132131", "113123", "113321", "133121",
    "313121", "211331", "231131", "213113", "213311", "213131", "311123", "311321",
    "331121", "312113", "312311", "332111", "314111", "221411", "431111", "111224",
    "111422", "121124", "121421", "141122", "141221", "112214", "112412", "122114",
    "122411", "142112", "142211", "241211", "221114", "413111", "241112", "134111",
    "111242", "121142", "121241", "114212", "124112", "124211", "411212", "421112",
    "421211", "212141", "214121", "412121", "111143", "111341", "131141", "114113",
    "114311", "411113", "411311", "113141", "114131", "311141", "411131", "211412",
    "211214", "211232", "2331112",
]

START_B = 104
STOP = 106


def code128_values(data):
    """قيم Code128B للسلسلة مع رقم التحقق (checksum)."""
    data = str(data)
    values = [START_B]
    for ch in data:
        code = ord(ch) - 32
        if code < 0 or code > 95:
            raise ValueError(f"حرف غير مدعوم في الباركود: {ch}")
        values.append(code)
    checksum = values[0]
    for i, v in enumerate(values[1:], 1):
        checksum += i * v
    values.append(checksum % 103)
    values.append(STOP)
    return values


def code128_modules(data):
    """[(هل شرطة, عدد الموديولات)] لكل الباركود."""
    modules = []
    for value in code128_values(data):
        pattern = CODE128[value]
        for i, digit in enumerate(pattern):
            modules.append((i % 2 == 0, int(digit)))
    return modules


def draw_barcode(painter, rect, data, quiet=10):
    """بيرسم الباركود جوه المستطيل. بيرجع عدد الموديولات."""
    modules = code128_modules(data)
    total = sum(m for _, m in modules) + quiet * 2
    unit = rect.width() / total
    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(Qt.GlobalColor.black)
    x = rect.left() + quiet * unit
    for is_bar, count in modules:
        w = count * unit
        if is_bar:
            painter.drawRect(QRectF(x, rect.top(), w, rect.height()))
        x += w
    painter.restore()
    return total


def _font(size, bold=False):
    f = QFont()
    f.setFamilies(["DejaVu Sans", "Noto Naskh Arabic", "Arial"])
    f.setPointSizeF(size)
    f.setBold(bold)
    return f


def _rtl(painter):
    painter.setLayoutDirection(Qt.LayoutDirection.RightToLeft)


def document_pdf(path, title, shop, header_pairs, columns, rows, totals=None):
    """مستند A4 (فاتورة/إذن/مرتجع) — بيرجع المسار."""
    writer = QPdfWriter(str(path))
    writer.setPageLayout(QPageLayout(
        QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
        QMarginsF(10, 10, 10, 10), QPageLayout.Unit.Millimeter))
    writer.setResolution(72)   # 1 وحدة = 1 نقطة، فالمقاسات والأحجام طبيعية
    writer.setTitle(title)
    painter = QPainter(writer)
    try:
        _rtl(painter)
        page = painter.viewport()
        w, h = page.width(), page.height()
        y = 0

        painter.setFont(_font(18, True))
        painter.drawText(QRectF(0, y, w, 40), Qt.AlignmentFlag.AlignCenter, shop or "—")
        if trial.is_trial():
            painter.setFont(_font(9, True))
            painter.setPen(QPen(Qt.GlobalColor.darkRed))
            painter.drawText(QRectF(0, y + 4, w - 8, 20),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                             trial.watermark())
            painter.setPen(QPen(Qt.GlobalColor.black, 1))
        y += 42
        painter.setFont(_font(13, True))
        painter.drawText(QRectF(0, y, w, 32), Qt.AlignmentFlag.AlignCenter, title)
        y += 40

        # بيانات المستند: 4 خانات في السطر، والباقي بينزل سطر تحته
        painter.setFont(_font(10))
        per_line = 4
        cell = w / per_line
        for i, (label, value) in enumerate(header_pairs):
            line, pos = divmod(i, per_line)
            x = w - (pos + 1) * cell
            painter.drawText(QRectF(x, y + line * 30, cell - 6, 26),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                             f"{label}: {value}")
        lines = (len(header_pairs) + per_line - 1) // per_line
        y += 34 + max(0, lines - 1) * 30

        # جدول
        painter.setPen(QPen(Qt.GlobalColor.black, 2))
        row_h = 26
        cols = len(columns)
        cw = w / cols
        painter.setFont(_font(10, True))
        painter.drawRect(QRectF(0, y, w, row_h))
        for i, name in enumerate(columns):
            x = w - (i + 1) * cw
            painter.drawText(QRectF(x, y, cw, row_h), Qt.AlignmentFlag.AlignCenter, name)
        y += row_h
        painter.setFont(_font(10))
        for row in rows:
            painter.drawRect(QRectF(0, y, w, row_h))
            for i, value in enumerate(row):
                x = w - (i + 1) * cw
                painter.drawText(QRectF(x, y, cw, row_h),
                                 Qt.AlignmentFlag.AlignCenter, str(value))
            y += row_h
        if totals:
            painter.setFont(_font(10, True))
            painter.drawRect(QRectF(0, y, w, row_h))
            for i, value in enumerate(totals):
                x = w - (i + 1) * cw
                painter.drawText(QRectF(x, y, cw, row_h),
                                 Qt.AlignmentFlag.AlignCenter, str(value))
            y += row_h
        painter.setFont(_font(8))
        painter.drawText(QRectF(0, h - 30, w, 24), Qt.AlignmentFlag.AlignCenter,
                         "طُبع من نظام تجارة الأقمشة")
    finally:
        painter.end()
    return str(path)


def label_size_cm():
    """مقاس الملصق من الإعدادات (افتراضي 10×7 سم — Zebra ZD220)."""
    def num(key, default):
        try:
            value = float(settings.get(key, "") or default)
        except (TypeError, ValueError):
            return default
        return value if value > 0 else default
    return num("label_width_cm", 10.0), num("label_height_cm", 7.0)


def labels_pdf(path, lot_no, product, color, kilos, count, copies=None,
               width_cm=None, height_cm=None, price=None):
    """ملصق لكل توب (نفس الباركود واللوط). بيرجع (المسار, عدد الملصقات)."""
    w_cm, h_cm = label_size_cm()
    width_cm = width_cm or w_cm
    height_cm = height_cm or h_cm
    copies = max(1, int(copies or count or 1))
    writer = QPdfWriter(str(path))
    writer.setPageLayout(QPageLayout(
        QPageSize(QSizeF(width_cm * 10, height_cm * 10), QPageSize.Unit.Millimeter,
                  "ملصق", QPageSize.SizeMatchPolicy.ExactMatch),
        QPageLayout.Orientation.Portrait, QMarginsF(3, 3, 3, 3),
        QPageLayout.Unit.Millimeter))
    writer.setResolution(72)
    painter = QPainter(writer)
    try:
        _rtl(painter)
        for i in range(copies):
            if i:
                writer.newPage()
            page = painter.viewport()
            w, h = page.width(), page.height()
            painter.setFont(_font(11, True))
            painter.drawText(QRectF(0, 0, w, h * 0.12), Qt.AlignmentFlag.AlignCenter,
                             "لوط: " + str(lot_no))
            painter.setFont(_font(9))
            painter.drawText(QRectF(0, h * 0.12, w, h * 0.10),
                             Qt.AlignmentFlag.AlignCenter, str(product))
            painter.drawText(QRectF(0, h * 0.22, w, h * 0.10),
                             Qt.AlignmentFlag.AlignCenter,
                             str(color or "") + (f" — {kilos} كيلو" if kilos else ""))
            draw_barcode(painter, QRectF(w * 0.06, h * 0.36, w * 0.88, h * 0.42),
                         str(lot_no))
            painter.setFont(_font(8))
            painter.drawText(QRectF(0, h * 0.82, w, h * 0.12),
                             Qt.AlignmentFlag.AlignCenter, str(lot_no))
            if price:
                painter.setFont(_font(9, True))
                painter.drawText(QRectF(0, h * 0.92, w, h * 0.08),
                                 Qt.AlignmentFlag.AlignCenter,
                                 f"{price} ج.م/كيلو")
    finally:
        painter.end()
    return str(path), copies


def print_hint():
    """نص السؤال اللي بيظهر بعد الحفظ."""
    return "عايز تطبع المستند؟"


def shop_name():
    return settings.get("company_name", "")
