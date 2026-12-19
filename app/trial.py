"""النسخة التجريبية: المدة والقفل وعلامة «نسخة تجريبية».

• النسخة التجريبية بتتعرف من ملف `trial.flag` جنب البرنامج (أو FABRIC_TRIAL=1).
• أول تشغيل بيكتب بصمة موقّعة فيها تاريخ أول تشغيل + رقم تركيب عشوائي، في مكانين
  (مجلد بيانات المستخدم + الريجستري على ويندوز)، فمسح واحد مش بيرجّع المدة.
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
    payload = json.dumps({"f": first_run, "i": install_id, "s": seen},
                         separators=(",", ":"), sort_keys=True)
    return payload + "|" + _sign(payload)


def _unpack(text):
    if not text or "|" not in text:
        return None
    payload, _, sig = text.rpartition("|")
    if not hmac.compare_digest(_sign(payload), sig):
        return None
    try:
        data = json.loads(payload)
        return (str(data["f"]), str(data["i"]), str(data["s"]))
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
        os.makedirs(self.folder, exist_ok=True)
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


def state(now=None, store=None):
    """بيرجع أول تشغيل وكام يوم فاضل وهل انتهت أو فيه تلاعب في التاريخ."""
    store = store or Store()
    now = now or _now()
    got = store.read()
    if got is None:
        install_id = secrets.token_hex(8)
        first = now.isoformat(timespec="seconds")
        store.write(first, install_id, first)
        got = (first, install_id, first)
    first_s, install_id, seen_s = got
    try:
        first = datetime.fromisoformat(first_s)
        seen = datetime.fromisoformat(seen_s)
    except Exception:
        first = seen = now
    tampered = now < seen - timedelta(days=1)
    if now > seen:
        store.write(first_s, install_id, now.isoformat(timespec="seconds"))
    end = first + timedelta(days=TRIAL_DAYS)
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


def banner():
    """نص الشريط اللي فوق في النسخة التجريبية."""
    try:
        st = state()
    except Exception:
        return "نسخة تجريبية"
    if st["expired"]:
        return "نسخة تجريبية — انتهت المدة"
    return f"نسخة تجريبية — فاضل {st['days_left']} يوم"
