"""اختبار النسخة التجريبية: المدة والقفل ومنع التصدير."""
import os
import sys
import tempfile
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


from app import trial

tmp = tempfile.mkdtemp()
store = trial.Store(tmp)
now = datetime(2026, 12, 19, 12, 0, 0).astimezone()

# 1) أول تشغيل
st = trial.state(now=now, store=store)
check("أول تشغيل: فاضل 7 أيام", st["days_left"] == 7, st)
check("أول تشغيل: مش منتهية", st["expired"] is False)
check("البصمة اتكتبت في مكانين",
      os.path.exists(store.file) and os.path.exists(store.backup))

# 2) بعد 6 أيام
st = trial.state(now=now + timedelta(days=6), store=store)
check("بعد 6 أيام: فاضل يوم", st["days_left"] == 1, st)
check("بعد 6 أيام: لسه شغالة", st["expired"] is False)

# 3) بعد 8 أيام
st = trial.state(now=now + timedelta(days=8), store=store)
check("بعد 8 أيام: انتهت", st["expired"] is True, st)
check("رسالة الانتهاء فيها تاريخ", "خلصت" in trial.message(st), trial.message(st))

# 4) رجوع التاريخ لورا
st2 = trial.state(now=now + timedelta(days=9), store=trial.Store(tmp + "/x"))
st3 = trial.state(now=now - timedelta(days=3), store=trial.Store(tmp + "/x"))
check("تاريخ رجع لورا = تلاعب", st3["tampered"] is True, st3)
check("رسالة التلاعب", "اتغيّر" in trial.message(st3), trial.message(st3))

# 5) ملف تالف = تركيب جديد
with open(store.file, "w", encoding="utf-8") as f:
    f.write("بعبصة")
with open(store.backup, "w", encoding="utf-8") as f:
    f.write("بعبصة")
st4 = trial.state(now=now + timedelta(days=30), store=store)
check("ملف تالف بيتعامل كتركيب جديد (مش بيقفل غلط)", st4["expired"] is False, st4)

# 6) علامة النسخة التجريبية
os.environ.pop("FABRIC_TRIAL", None)
check("مش نسخة تجريبية افتراضيًا", trial.is_trial() is False)
os.environ["FABRIC_TRIAL"] = "1"
check("FABRIC_TRIAL=1 بيخليها تجريبية", trial.is_trial() is True)
check("شاشة الإعدادات مقفولة في التجربة", trial.blocked("settings") is True)
check("شاشة البيع مفتوحة في التجربة", trial.blocked("sales_invoice") is False)

# 7) التصدير مقفول
from app.errors import BusinessError
from app import export
try:
    export.write_sheet(os.path.join(tmp, "x.xlsx"), ["a"], [])
    check("التصدير مقفول في التجربة", False)
except BusinessError as ex:
    check("التصدير مقفول في التجربة", "التصدير" in str(ex), str(ex)[:40])
os.environ.pop("FABRIC_TRIAL", None)
path = export.write_sheet(os.path.join(tmp, "ok.xlsx"), ["a"], [])
check("التصدير شغال في النسخة العادية", os.path.exists(path))

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
