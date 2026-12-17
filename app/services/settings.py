"""إعدادات البرنامج: قيم بيغيّرها المدير من غير ما نلمس الكود."""

from app import db
from app.errors import BusinessError, NotAllowed
from app.services import audit, context

KNOWN = {
    "company_name": "اسم الشركة",
    "currency": "العملة",
    "bounced_cheque_to_customer": "الشيك المرتجع بيرجع الدين على العميل (1 = آه، 0 = لأ)",
    "default_warehouse_id": "المخزن الافتراضي",
    "weight_decimals": "خانات الوزن",
    "lock_date": "تاريخ القفل (ما ينفعش تعدل قبله)",
    "label_width_cm": "عرض ملصق الباركود (سم)",
    "label_height_cm": "طول ملصق الباركود (سم)",
    "paper_size": "مقاس ورق المستندات",
}


def get(key, default=""):
    rows = db.query("SELECT value FROM settings WHERE key = %s", (key,))
    return rows[0]["value"] if rows else default


def get_int(key, default=0):
    try:
        return int(get(key, "") or default)
    except (TypeError, ValueError):
        return default


def get_bool(key, default=False):
    v = get(key, "")
    if v == "":
        return default
    return v.strip() in ("1", "true", "True", "آه", "نعم")


def all():
    return db.query("SELECT key, value, label FROM settings ORDER BY key")


def set(key, value, label=None):
    """بيغيّر إعداد ويسجله في سجل التدقيق."""
    if key not in KNOWN and label is None:
        raise BusinessError(f"إعداد غير معروف: {key}")
    if key == "weight_decimals":
        raise BusinessError("خانات الوزن ثابتة على 3 — الكيلو والجرام، ما ينفعش تتغير")
    if key == "bounced_cheque_to_customer" and str(value) not in ("0", "1"):
        raise NotAllowed("الشيك المرتجع: اكتب 1 (يرجع الدين على العميل) أو 0")
    with db.transaction() as cur:
        cur.execute("SELECT value FROM settings WHERE key = %s", (key,))
        row = cur.fetchone()
        old = row["value"] if row else ""
        cur.execute(
            "INSERT INTO settings(key, value, label, updated_at) VALUES (%s, %s, %s, now()) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
            (key, str(value), label or KNOWN.get(key, "")))
        audit.record(cur, "edit", "settings", doc_no=key,
                     details=f"{old} → {value}")
    return True
