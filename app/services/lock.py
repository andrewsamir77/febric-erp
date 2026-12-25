"""القفل الاختياري لتاريخ (§8.4): لو الأدمن قفل لحد تاريخ، مفيش مستند جديد أو تعديل قبله."""

from datetime import date, timedelta

from app import db
from app.errors import BusinessError
from app.services import audit, perm, settings


def lock_date():
    value = settings.get("lock_date", "")
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def check(doc_date):
    """بيرمي رسالة عربية لو التاريخ مقفول. التاريخ ممكن ييجي نص أو date."""
    locked = lock_date()
    if not locked or not doc_date:
        return True
    if isinstance(doc_date, str):
        try:
            doc_date = date.fromisoformat(doc_date[:10])
        except ValueError:
            return True
    if doc_date <= locked:
        raise BusinessError(
            f"التاريخ {doc_date} مقفول (القفل لحد {locked}) — كلّم المدير لو لازم يتفتح.")
    return True


def first_open_date():
    """أول يوم بعد القفل — تاريخ القيود اللي بتتعمل على مستندات قديمة (تسعير)."""
    locked = lock_date()
    return locked + timedelta(days=1) if locked else None


def is_locked(doc_date):
    locked = lock_date()
    if not locked or not doc_date:
        return False
    if isinstance(doc_date, str):
        try:
            doc_date = date.fromisoformat(doc_date[:10])
        except ValueError:
            return False
    return doc_date <= locked


def set_lock(new_date, user=None):
    perm.require("settings", "edit")
    settings.set("lock_date", str(new_date) if new_date else "", "تاريخ القفل")
    with db.transaction() as cur:
        audit.record(cur, "edit", "settings", 0, "lock_date", f"قفل لحد {new_date}")
    return new_date
