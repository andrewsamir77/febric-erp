"""الفلوس والكميات: Decimal في بايثون و NUMERIC في PostgreSQL، مفيش float نهائيًا.

قواعد ثابتة:
• الفلوس NUMERIC(14,2)، الكيلو NUMERIC(14,3)، سعر الكيلو NUMERIC(14,4) داخليًا
  وبيتعرض بخانتين.
• التقريب كله في مكان واحد: money() للفلوس و qty() للأوزان المحسوبة،
  و ROUND_HALF_UP.
• الوزن بيتقبل 3 خانات عشرية بالظبط، وأرقام هندية (٠١٢٣ / ۰۱۲۳)، وفاصلة عشرية
  عربية (٫) أو إنجليزية (.)، وبيترفض اللي أكتر من 3 خانات برسالة عربية.
• مفيش تقريب للوزن: الجمع والطرح على 3 خانات مظبوطين للجرام.
"""

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from app.errors import ValidationError

# خانات التقريب
QTY_PLACES = 3        # الكيلو والجرام
MONEY_PLACES = 2      # الجنيه والقرش
PRICE_PLACES = 4      # سعر الكيلو داخليًا

QTY_UNIT = Decimal("0.001")
MONEY_UNIT = Decimal("0.01")
PRICE_UNIT = Decimal("0.0001")

_ZERO = Decimal("0")

_ARABIC_INDIC = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_ARABIC_EXTENDED = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
# فواصل الآلاف بتتشال قبل القراءة (عربية وإنجليزية ومسافات)
_THOUSANDS = ("٬", ",", "\u00a0", "\u202f", " ", "_")
# الفاصلة العشرية العربية
_ARABIC_DECIMAL = "٫"

_NUMBER = re.compile(r"[+-]?\d*(?:\.\d*)?\Z")


def D(value):
    """يحوّل أي قيمة لـ Decimal بأمان (None = صفر)."""
    if value is None:
        return _ZERO
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValidationError(f"الرقم {value} مش مقروء.")


def money(value):
    """الفلوس: تقريب HALF_UP لخانتين عشريتين."""
    return D(value).quantize(MONEY_UNIT, rounding=ROUND_HALF_UP)


def qty(value):
    """الوزن: 3 خانات عشرية بدون تغيير في القيمة (التقريب للعرض المحسوب بس)."""
    return D(value).quantize(QTY_UNIT, rounding=ROUND_HALF_UP)


def price(value):
    """سعر الكيلو: 4 خانات عشرية داخليًا."""
    return D(value).quantize(PRICE_UNIT, rounding=ROUND_HALF_UP)


def normalize_number(text):
    """ينضّف النص: أرقام هندية ← إنجليزية، فاصلة عربية ← إنجليزية، يشيل فواصل الآلاف."""
    s = str(text if text is not None else "").strip()
    s = s.translate(_ARABIC_INDIC).translate(_ARABIC_EXTENDED)
    for sep in _THOUSANDS:
        s = s.replace(sep, "")
    return s.replace(_ARABIC_DECIMAL, ".")


def _parse(text, places, label, example):
    s = normalize_number(text)
    if s in ("", "+", "-"):
        return _ZERO
    if not _NUMBER.match(s):
        raise ValidationError(f"{label}: اكتب رقم صح من غير حروف (مثال: {example}).")
    if "." in s and len(s.split(".", 1)[1]) > places:
        raise ValidationError(
            f"{label}: مسموح بـ {places} خانات عشرية بس "
            f"(مثال: {example})، وانت كتبت {s}.")
    try:
        return Decimal(s)
    except InvalidOperation:
        raise ValidationError(f"{label}: الرقم {text} مش مقروء (مثال: {example}).")


def parse_weight(text, label="الوزن"):
    """وزن من خانة الإدخال: 3 خانات عشرية بالظبط (الكيلو والجرام)."""
    return _parse(text, QTY_PLACES, label, "1.350")


def parse_money(text, label="المبلغ"):
    """مبلغ: خانتين عشريتين (الجنيه والقرش)."""
    return _parse(text, MONEY_PLACES, label, "222.75")


def parse_price(text, label="سعر الكيلو"):
    """سعر الكيلو: 4 خانات عشرية كحد أقصى."""
    return _parse(text, PRICE_PLACES, label, "165.25")


def fmt_qty(value, trim=True):
    """عرض الوزن. trim=False يعرض الـ 3 خانات كاملة (للتقارير و Excel)."""
    d = qty(value)
    s = f"{d:,.3f}"
    if trim:
        s = s.rstrip("0").rstrip(".") if "." in s else s
    return _with_sign(s, d)


def fmt_money(value):
    d = money(value)
    return _with_sign(f"{d:,.2f}", d)


def fmt_price(value):
    """سعر الكيلو بيتعرض بخانتين (التخزين 4)."""
    d = money(value)
    return _with_sign(f"{d:,.2f}", d)


def _with_sign(text, value):
    # العلامة السالبة على الشمال حتى في الاتجاه العربي
    return ("\u200e" if value < 0 else "") + text


def line_total(weight, unit_price):
    """قيمة السطر = الوزن × سعر الكيلو، وبعدين money() (التقريب للفلوس بس)."""
    return money(D(weight) * D(unit_price))
