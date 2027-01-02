"""النسخة التجريبية: المدة والقفل وعلامة «نسخة تجريبية».

• النسخة التجريبية بتتعرف من ملف `trial.flag` جنب البرنامج (أو FABRIC_TRIAL=1).
• أول تشغيل بيكتب بصمة موقّعة فيها تاريخ أول تشغيل + رقم تركيب عشوائي، في تلات
  أماكن: مجلد بيانات المستخدم + الريجستري على ويندوز + جوه مجلد البرنامج نفسه
  (جنب trial.flag)، فمسح واحد مش بيرجّع المدة، وكمان نقل المجلد لجهاز تاني
  بيمشي ومعاه تاريخ أول تشغيل (العداد مبيبدأش من جديد).
• لو فيه أكتر من بصمة، البرنامج بياخد أقدم تاريخ منهم كلبداية.
• بعد 7 أيام البرنامج بيرفض يفتح. ولو تاريخ الجهاز رجع لورا أكتر من يوم، بيتقفل كمان.
• ده قفل إداري كافي لصاحب عمل، مش حماية ضد حد فاهم تقنيًا — ومكتوب كده في تقرير التسليم.
"""

import hashlib
import hmac
import json
import os
import secrets
import sys
from datetime import datetime, timedelta

# مدة النسخة التجريبية (بالأيام).
# الرقم بيتحدد وقت البناء من build_win\build.bat، اللي بيكتب ملف app\trial_build.py
# والملف ده بيتحوّل لـ pyc جوه الـ exe نفسه — مش ملف نصي جنب البرنامج يقدر العميل يعدّله.
# في التطوير/الاختبار (مفيش trial_build.py) بتبقى 7 أيام.
DEFAULT_TRIAL_DAYS = 7
try:
    from app.trial_build import TRIAL_DAYS as _build_days
except Exception:
    _build_days = DEFAULT_TRIAL_DAYS
TRIAL_DAYS = int(_build_days)

# بصمة البناء: رقم بيتغيّر مع كل بناء (build.bat بيكتبه في trial_build.py).
# أي بصمة أول تشغيل قديمة (بناء أقدم، أو تجربة على جهاز البناء) بتتجاهل، فالنسخة
# الجديدة بتبدأ عدّها من أول تشغيل ليها. من غير الرقم ده كانت أي علامة قديمة على
# الجهاز بتخلّي النسخة الجديدة تفتح منتهية.
try:
    from app.trial_build import BUILD_ID as _build_id
except Exception:
    _build_id = "dev"
BUILD_ID = str(_build_id)

_SECRET = b"algehanytex-demo-2026-7b1f0c4a9d2e"
_APP_DIR = "AlGehanyTex"
_REG_KEY = r"Software\AlGehanyTex\Demo"
FILE_NAME = "trial.dat"


def base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def is_trial():
    if os.environ.get("FABRIC_TRIAL") == "1":
        return True
    return os.path.exists(os.path.join(base_dir(), "trial.flag"))


def _sign(payload):
    return hmac.new(_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()


def _pack(first_run, install_id, seen):
    payload = json.dumps({"b": BUILD_ID, "f": first_run, "i": install_id,
                          "s": seen}, separators=(",", ":"), sort_keys=True)
    return payload + "|" + _sign(payload)


def _unpack(text):
    if not text or "|" not in text:
        return None
    payload, _, sig = text.rpartition("|")
    if not hmac.compare_digest(_sign(payload), sig):
        return None
    try:
        data = json.loads(payload)
        return (str(data.get("b", "")), str(data["f"]), str(data["i"]),
                str(data["s"]))
    except Exception:
        return None


class Store:
    """مكانين للتخزين: ملف في مجلد بيانات المستخدم + ملف تاني (أو الريجستري)."""

    def __init__(self, folder=None):
        if folder is None:
            folder = os.environ.get("FABRIC_TRIAL_DIR") or _user_dir()
        self.folder = folder
        self.file = os.path.join(folder, FILE_NAME)
        self.backup = os.path.join(folder, "trial2.dat")

    def read(self):
        for path in (self.file, self.backup):
            try:
                with open(path, encoding="utf-8") as f:
                    got = _unpack(f.read().strip())
                if got:
                    return got
            except Exception:
                continue
        reg = _reg_read()
        return _unpack(reg) if reg else None

    def write(self, first_run, install_id, seen):
        # أي فشل في الكتابة (مجلد مقفول/قرص ممتلئ) مينفعش يوقف البرنامج
        try:
            os.makedirs(self.folder, exist_ok=True)
        except Exception:
            pass
        text = _pack(first_run, install_id, seen)
        for path in (self.file, self.backup):
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
            except Exception:
                pass
        _reg_write(text)


def _user_dir():
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
    if not base:
        base = os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, _APP_DIR, "demo")


def _reg_read():
    if os.name != "nt":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_KEY) as k:
            value, _ = winreg.QueryValueEx(k, "mark")
            return value
    except Exception:
        return None


def _reg_write(text):
    if os.name != "nt":
        return
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _REG_KEY) as k:
            winreg.SetValueEx(k, "mark", 0, winreg.REG_SZ, text)
    except Exception:
        pass


def _now():
    return datetime.now().astimezone()


def _stores(store=None, app_store=None):
    """أماكن البصمة: مجلد المستخدم + مجلد البرنامج (والتاني بيتنقل مع النسخة)."""
    if store is not None:
        out = [store]
        if app_store is not None:
            out.append(app_store)
        return out
    user = Store()
    out = [user]
    try:
        inside = Store(base_dir())
        if os.path.abspath(inside.folder) != os.path.abspath(user.folder):
            out.append(inside)
    except Exception:
        pass
    return out


def _safe_state(now):
    """حالة افتراضية لو أي حاجة في التخزين فشلت — البرنامج يفتح ولا يقف."""
    return {
        "first_run": now,
        "ends_at": now + timedelta(days=TRIAL_DAYS),
        "days_left": TRIAL_DAYS,
        "expired": False,
        "tampered": False,
    }


def state(now=None, store=None, app_store=None):
    """بيرجع أول تشغيل وكام يوم فاضل وهل انتهت أو فيه تلاعب في التاريخ."""
    now = now or _now()
    try:
        return _state(now, store, app_store)
    except Exception as ex:
        # مجلد مقفول أو قرص فيه مشكلة: منمنعش البرنامج يفتح بسبب كده
        try:
            from app import startup_log
            startup_log.write("تعذر قراءة/كتابة حالة النسخة التجريبية: " + repr(ex))
        except Exception:
            pass
        return _safe_state(now)


def _state(now, store, app_store):
    stores = _stores(store, app_store)

    marks = []
    for st in stores:
        got = st.read()
        # بصمة بناء تانية = مش بتاعتنا: بناء أقدم أو تجربة على جهاز البناء.
        # بنتجاهلها ونبدأ عدّ من جديد بدل ما النسخة تفتح منتهية.
        if got is None or got[0] != BUILD_ID:
            continue
        try:
            marks.append((datetime.fromisoformat(got[1]),
                          datetime.fromisoformat(got[3]), got))
        except Exception:
            continue

    if not marks:
        install_id = secrets.token_hex(8)
        first_s = now.isoformat(timespec="seconds")
        for st in stores:
            st.write(first_s, install_id, first_s)
        first = seen = now
        seen_s = first_s
    else:
        first, _, got = min(marks, key=lambda m: m[0])
        _build, first_s, install_id, seen_s = got
        seen = max([m[1] for m in marks] + [datetime.fromisoformat(seen_s)])
        if now > seen:
            seen = now
            seen_s = now.isoformat(timespec="seconds")
        for st in stores:
            st.write(first_s, install_id, seen_s)

    tampered = now < seen - timedelta(days=1)
    end = first + timedelta(days=TRIAL_DAYS)
    # الأيام الكاملة الفاضلة (زي ما الشاشة بتعرضها): أول يوم بيظهر 6 لأن
    # اللحظة اللي بعد أول تشغيل بتبقى 6.99 يوم، والاختبار بيقفل الرقم ده.
    left = (end - now).days if end > now else 0
    return {
        "first_run": first,
        "ends_at": end,
        "days_left": left,
        "expired": now >= end,
        "tampered": tampered,
    }


def message(st):
    if st.get("tampered"):
        return ("تاريخ الجهاز اتغيّر لورا، والنسخة التجريبية اتقفلت.\n"
                "لو محتاج مدة زيادة كلّم صاحب البرنامج.")
    return (f"مدة النسخة التجريبية ({TRIAL_DAYS} أيام) خلصت يوم "
            f"{st['ends_at']:%Y-%m-%d}.\nلو عايز تكمل، كلّم صاحب البرنامج.")


# المقفول في النسخة التجريبية: الإعدادات الحساسة بس (والتصدير مقفول من app.export).
# أي إدخال عادي (أصناف، لوطات، عملاء، موردين، مصابغ، فواتير) شغال عادي.
BLOCKED_SCREENS = ("settings",)


def blocked(key):
    """شاشات مقفولة في النسخة التجريبية (إعدادات، استيراد، مستخدمين وصلاحيات)."""
    return is_trial() and key in BLOCKED_SCREENS


def watermark():
    """نص علامة النسخة التجريبية على المطبوعات، أو '' في النسخة العادية."""
    return "نسخة تجريبية — للعرض فقط" if is_trial() else ""


def banner():
    """نص الشريط اللي فوق في النسخة التجريبية."""
    try:
        st = state()
    except Exception:
        return "نسخة تجريبية"
    if st["expired"]:
        return "نسخة تجريبية — انتهت المدة"
    return f"نسخة تجريبية — فاضل {st['days_left']} يوم"
