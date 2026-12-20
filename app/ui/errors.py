"""عرض الأخطاء للعميل: رسالة مفهومة بدل نص psycopg2 الخام.

لو الخطأ اتصال بقاعدة البيانات، بنحاول نشغّلها تاني مرة واحدة الأول:
- نجحت → رسالة «رجعت، جرّب تاني» (من غير ما نضيّع شغل المستخدم).
- فشلت → رسالة واضحة فيها مكان سجل التشغيل.
"""

import psycopg2
from PySide6.QtWidgets import QMessageBox

from app import startup_log

_CONN_HINTS = (
    "connection refused",
    "could not connect",
    "connection to server",
    "server closed the connection",
    "terminating connection",
    "connection already closed",
    "no connection to the server",
    "the database system is starting up",
    "the database system is shutting down",
)


def is_connection_error(ex):
    if isinstance(ex, (psycopg2.OperationalError, psycopg2.InterfaceError)):
        return True
    text = str(ex).lower()
    return any(hint in text for hint in _CONN_HINTS)


def _recover():
    try:
        from app import embedded_db
        return bool(embedded_db.recover())
    except Exception:
        return False


def show_error(parent, title, ex):
    """بديل QMessageBox.critical للأخطاء اللي ممكن تكون قاعدة البيانات."""
    if not is_connection_error(ex):
        QMessageBox.critical(parent, title, str(ex))
        return False

    startup_log.write("خطأ اتصال: " + repr(ex))
    if _recover():
        startup_log.write("قاعدة البيانات اشتغلت تاني تلقائيًا")
        QMessageBox.information(
            parent, "قاعدة البيانات رجعت",
            "قاعدة البيانات المحلية كانت وقفت، واشتغلت تاني.\n"
            "جرّب نفس العملية مرة كمان.")
        return True

    startup_log.write("قاعدة البيانات مش راجعة — المستخدم شاف رسالة الخطأ")
    QMessageBox.critical(
        parent, "قاعدة البيانات المحلية وقفت",
        "الاتصال بقاعدة البيانات وقف ومقدرناش نشغّلها تاني.\n\n"
        "حاول تقفل البرنامج وتفتحه من جديد — بياناتك محفوظة.\n"
        "لو المشكلة استمرت، ابعت الملف ده لصاحب البرنامج:\n"
        f"{startup_log.path()}\n\n"
        f"تفاصيل: {str(ex)[:300]}")
    return False
