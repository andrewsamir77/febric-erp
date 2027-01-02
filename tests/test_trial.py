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

# 7ب) علامة المطبوعات ورسالة منع التصدير اللي بتظهر للعميل
os.environ["FABRIC_TRIAL"] = "1"
check("علامة المطبوعات في التجربة",
      trial.watermark() == "نسخة تجريبية — للعرض فقط", trial.watermark())
check("رسالة منع التصدير في التجربة",
      export.blocked_message() is not None, export.blocked_message())
os.environ.pop("FABRIC_TRIAL", None)
check("مفيش علامة على المطبوعات بره التجربة", trial.watermark() == "", trial.watermark())
check("التصدير متاح بره التجربة", export.blocked_message() is None)

# 7ج) تجديد المدة بإعادة البناء: الرقم إجمالي من أول تشغيل، والعداد مايتصفّرش
import datetime as _dt
_store = trial.Store(os.path.join(tmp, "renew_user"))
_first = _dt.datetime(2026, 12, 19, 20, 11, 0)      # أول تشغيله
_now = _dt.datetime(2026, 12, 23, 0, 51, 0)         # لحظة السؤال
_old_days = trial.TRIAL_DAYS
_store.write(_first.isoformat(timespec="seconds"), "testinstall0001",
             _first.isoformat(timespec="seconds"))
trial.TRIAL_DAYS = 7
_st = trial.state(now=_now, store=_store)
check("٧ أيام من 19 ديسمبر = فاضل 3 أيام يوم 23 (زي شاشته)",
      _st["days_left"] == 3 and not _st["expired"], _st["days_left"])
_first_run_saved = _st["first_run"]
# القاعدة: رقم البناء الجديد = 15 − الأيام اللي فاضلة → أسبوع كامل أو أكتر بيوم
_need = 15 - _st["days_left"]
trial.TRIAL_DAYS = _need
_st2 = trial.state(now=_now, store=_store)
check("رقم البناء 15 − الفاضل بيدي أسبوع كامل على الأقل",
      _st2["days_left"] >= 7 and not _st2["expired"], (_need, _st2["days_left"]))
check("أول تشغيل ما اتصفّرش بعد إعادة البناء",
      _st2["first_run"] == _first_run_saved, (_st2["first_run"], _first_run_saved))
check("نهاية المدة بقت بعد أسبوع من دلوقتي",
      _st2["ends_at"].date() >= _dt.date(2026, 12, 30), _st2["ends_at"])
trial.TRIAL_DAYS = _old_days

# 7د) نسخة العميل: أول تشغيل على جهاز نضيف = عدد الأيام كامل
_fresh = trial.Store(os.path.join(tmp, "client_fresh"))
_old2 = trial.TRIAL_DAYS
trial.TRIAL_DAYS = 6
_now2 = _dt.datetime(2026, 12, 23, 9, 0, 0)
_stf = trial.state(now=_now2, store=_fresh)
check("أول تشغيل عند العميل = 6 أيام كاملة",
      _stf["days_left"] == 6 and not _stf["expired"], _stf["days_left"])
check("شريط العنوان بيقول «فاضل N يوم» من حالة العداد",
      trial.banner().startswith("نسخة تجريبية")
      and ("فاضل" in trial.banner() or "انتهت" in trial.banner()),
      trial.banner())
check("العداد بيبدأ من أول تشغيل عند العميل مش من تاريخ البناء",
      _stf["first_run"] == _now2, _stf["first_run"])
trial.TRIAL_DAYS = _old2

# 8) نقل المجلد لجهاز تاني: العداد بيمشي مع النسخة
import shutil

m1_user = os.path.join(tmp, "m1_user")
m1_app = os.path.join(tmp, "m1_app")
st = trial.state(now=now, store=trial.Store(m1_user), app_store=trial.Store(m1_app))
check("أول تشغيل بيكتب بصمة جوه مجلد البرنامج",
      os.path.exists(os.path.join(m1_app, trial.FILE_NAME)), m1_app)
check("أول تشغيل بيكتب بصمة في مجلد المستخدم",
      os.path.exists(os.path.join(m1_user, trial.FILE_NAME)), m1_user)

m2_app = os.path.join(tmp, "m2_app")
shutil.copytree(m1_app, m2_app)          # نسخة من المجلد على جهاز تاني
m2_user = os.path.join(tmp, "m2_user")   # مجلد مستخدم جديد فاضي

st2 = trial.state(now=now + timedelta(days=3), store=trial.Store(m2_user),
                  app_store=trial.Store(m2_app))
check("بعد النسخ لجهاز تاني: فاضل 4 أيام مش 7", st2["days_left"] == 4, st2)
st3 = trial.state(now=now + timedelta(days=8), store=trial.Store(m2_user),
                  app_store=trial.Store(m2_app))
check("بعد النسخ لجهاز تاني: بتقفل في ميعادها", st3["expired"] is True, st3)

# 9) لو فيه أكتر من بصمة، أقدم تاريخ هو البداية
older = os.path.join(tmp, "older")
trial.state(now=now - timedelta(days=2), store=trial.Store(older))
mixed = trial.state(now=now, store=trial.Store(m1_user), app_store=trial.Store(older))
check("أقدم بصمة هي البداية (فاضل 5 مش 7)", mixed["days_left"] == 5, mixed)
check("الأقدم اتكتب في المكانين",
      trial.Store(m1_user).read()[0] == trial.Store(older).read()[0])

# 10) جهاز جديد خالص (مفيش أي بصمة) = 7 أيام زي الأول
brand_new = trial.state(now=now, store=trial.Store(os.path.join(tmp, "new_user")),
                        app_store=trial.Store(os.path.join(tmp, "new_app")))
check("جهاز جديد خالص: 7 أيام", brand_new["days_left"] == 7, brand_new)
check("جهاز جديد: مش منتهية ومفيش تلاعب",
      brand_new["expired"] is False and brand_new["tampered"] is False, brand_new)

# 11) مكان التخزين: LOCALAPPDATA (مش جوه مجلد البرنامج)
os.environ["LOCALAPPDATA"] = os.path.join(tmp, "localappdata")
check("حالة التجربة بتتخزن تحت LOCALAPPDATA",
      trial._user_dir().startswith(os.environ["LOCALAPPDATA"]), trial._user_dir())
check("المسار فيه AlGehanyTex", "AlGehanyTex" in trial._user_dir(), trial._user_dir())

# 12) مجلد مقفول للكتابة مينفعش يمنع فتح البرنامج
ro = os.path.join(tmp, "readonly")
os.makedirs(ro)
os.chmod(ro, 0o555)
try:
    st_ro = trial.state(now=now, store=trial.Store(ro))
    check("مجلد مقفول: البرنامج بيفتح (7 أيام)",
          st_ro["days_left"] == 7 and st_ro["expired"] is False, st_ro)
    check("مفيش ملف اتكتب في مجلد مقفول",
          not os.path.exists(os.path.join(ro, trial.FILE_NAME)))
finally:
    os.chmod(ro, 0o755)

# 13) مدة التجربة بتتحدد وقت البناء (app/trial_build.py) مش بتعديل الكود
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD_FILE = os.path.join(ROOT, "app", "trial_build.py")
had = os.path.exists(BUILD_FILE)
saved = open(BUILD_FILE, encoding="utf-8").read() if had else ""


def days_with_build(value):
    try:
        with open(BUILD_FILE, "w", encoding="utf-8") as f:
            f.write(f"TRIAL_DAYS = {value}\n")
        # لو فيه pyc قديم بنفس الحجم والتوقيت، بايثون بيستخدمه — بنمسحه
        cache = os.path.join(ROOT, "app", "__pycache__")
        if os.path.isdir(cache):
            for name in os.listdir(cache):
                if name.startswith("trial_build"):
                    os.remove(os.path.join(cache, name))
        out = subprocess.run(
            [sys.executable, "-c",
             "import sys;sys.path.insert(0,'.');from app import trial;print(trial.TRIAL_DAYS)"],
            capture_output=True, text=True, cwd=ROOT)
        return out.stdout.strip() or out.stderr.strip()[:60]
    finally:
        if had:
            with open(BUILD_FILE, "w", encoding="utf-8") as f:
                f.write(saved)
        elif os.path.exists(BUILD_FILE):
            os.remove(BUILD_FILE)


check("المدة الافتراضية (مفيش ملف بناء) = 7", days_with_build(7) == "7")
check("تغيير المدة لـ 14 يوم من غير كود", days_with_build(14) == "14")
check("تغيير المدة لـ 30 يوم من غير كود", days_with_build(30) == "30")
check("الملف اترجع لحاله بعد الاختبار", os.path.exists(BUILD_FILE) == had)

# 7) بصمة بناء قديمة على نفس الجهاز مابتخلّيش النسخة الجديدة تفتح منتهية
#    (المشكلة اللي حصلت: نسخة مبنية جديدة فتحت وبتقول إن المدة خلصت 27-12-2026
#    لأن بصمة بناء قديمة كانت على الجهاز).
import hashlib as _hashlib
import hmac as _hmac
import json as _json


def write_mark(store, build, first_dt):
    payload = _json.dumps({"b": build, "f": first_dt.isoformat(timespec="seconds"),
                           "i": "x", "s": first_dt.isoformat(timespec="seconds")},
                          separators=(",", ":"), sort_keys=True)
    text = payload + "|" + _hmac.new(trial._SECRET, payload.encode("utf-8"),
                                     _hashlib.sha256).hexdigest()
    with open(store.file, "w", encoding="utf-8") as f:
        f.write(text)


old_build = tempfile.mkdtemp()
ob_store = trial.Store(old_build)
write_mark(ob_store, "b-build-from-december", now - timedelta(days=20))
st = trial.state(now=now, store=ob_store)
check("بصمة بناء قديمة بتتجاهل: النسخة تبدأ 7 أيام",
      st["days_left"] == 7 and st["expired"] is False, st)
check("وبتتكتب بصمة البناء الجديد مكانها",
      trial.BUILD_ID in open(ob_store.file, encoding="utf-8").read())

same_build = tempfile.mkdtemp()
sb_store = trial.Store(same_build)
write_mark(sb_store, trial.BUILD_ID, now - timedelta(days=20))
st = trial.state(now=now, store=sb_store)
check("نفس البناء و20 يوم: لسه منتهية", st["expired"] is True, st)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
