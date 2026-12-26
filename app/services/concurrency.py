"""رسالة عربية واضحة بدل خطأ قاعدة خام لما عمليتين يتخانقوا على نفس السطور.

Postgres بيقتل واحدة من العمليتين (deadlock) أو بيطلب إعادة المحاولة
(serialization) — المستخدم لازم يشوف «جرّب تاني» مش اسم جدول أو قيد.
"""
import functools

import psycopg2

from app.errors import BusinessError

MSG = ("فيه عملية تانية على نفس المستند أو اللوط في نفس اللحظة — "
       "مفيش حاجة اتسجلت من العملية دي، جرّب تاني.")


def friendly_concurrency(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except psycopg2.errors.DeadlockDetected:
            raise BusinessError(MSG)
        except psycopg2.errors.SerializationFailure:
            raise BusinessError(MSG)
        except psycopg2.errors.LockNotAvailable:
            raise BusinessError(MSG)
        except psycopg2.errors.UniqueViolation:
            raise BusinessError(MSG)
    return wrapper
