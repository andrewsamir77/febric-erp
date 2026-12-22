"""سجل تشغيل: بيكتب كل خطوة قبل ما النافذة تظهر، في ملف.

مهم جدًا للنسخة المجمّعة (--windowed): لو حصل خطأ قبل ما النافذة تظهر، مفيش
كونسول بيشوفه حد، والبرنامج بيبان كأنه «مش بيفتح». الملف ده بيقول وقف فين
وبأي خطأ بالظبط.

المسار: %LOCALAPPDATA%\\AlGehanyTex\\startup.log (وعلى لينكس ~/.local/share/...)
"""

import os
import sys
import threading
import time
import traceback
from datetime import datetime

_fault_file = None
_current = "البداية"


def _dir():
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
    if not base:
        base = os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "AlGehanyTex")


def path():
    return os.path.join(_dir(), "startup.log")


def write(msg):
    """بيكتب سطر في السجل. أي فشل هنا بيتجاهل — السجل مش المفروض يعطّل البرنامج."""
    global _fault_file
    try:
        os.makedirs(_dir(), exist_ok=True)
        with open(path(), "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}\n")
        if _fault_file is not None:
            _fault_file.flush()
    except Exception:
        pass


def _maybe_console():
    """لو FABRIC_DEBUG_CONSOLE=1: بيفتح كونسول ويوصّل print/traceback بيه.

    مفيد في النسخة المجمّعة (--windowed) اللي مالها كونسول: تشغّلها من CMD
    بالمتغير ده فتشوف الأخطاء على الشاشة بدل ما تدوّر في السجل.
    """
    if os.environ.get("FABRIC_DEBUG_CONSOLE") != "1":
        return
    if os.name != "nt":
        return
    # النسخة المجمّعة اللي بتتسلّم للعميل مابتعملش كونسول أبدًا — حتى لو المتغير
    # اتحط بالغلط. الأداة دي للتطوير بس (تشغيل من السورس).
    if getattr(sys, "frozen", False):
        return
    try:
        import ctypes
        ctypes.windll.kernel32.AllocConsole()
        sys.stdout = open("CONOUT$", "w", encoding="utf-8", errors="replace")
        sys.stderr = open("CONOUT$", "w", encoding="utf-8", errors="replace")
        print("=== FABRIC_DEBUG_CONSOLE ===")
    except Exception:
        pass


def install():
    """بيكتب بداية التشغيل، وبيوجّه أي خطأ غير متوقع للسجل (ومش بيخفي الرسالة)."""
    global _fault_file
    try:
        os.makedirs(_dir(), exist_ok=True)
        # نحتفظ بالملف مفتوح لـ faulthandler (بيمسك الانهيارات الصلبة كمان)
        _fault_file = open(path(), "a", encoding="utf-8")
        import faulthandler
        faulthandler.enable(file=_fault_file, all_threads=True)
    except Exception:
        _fault_file = None

    _maybe_console()
    write("=== تشغيل جديد ===")
    write(f"exe: {sys.executable}")
    write(f"frozen: {getattr(sys, 'frozen', False)}  cwd: {os.getcwd()}")

    original = sys.excepthook

    def hook(exc_type, exc, tb):
        write("EXCEPTION:\n" + "".join(traceback.format_exception(exc_type, exc, tb)))
        try:
            original(exc_type, exc, tb)
        except Exception:
            pass

    sys.excepthook = hook


def step(msg):
    """بيسجل الخطوة الحالية (وبتتكتب كل شوية لو البرنامج اتحن في مكان)."""
    global _current
    _current = msg
    write(msg)


def watchdog(seconds=20, rounds=15):
    """ثريد بيراقب: لو البرنامج حن أكتر من 20 ثانية، بيكتب هو واقف فين."""
    def loop():
        for _ in range(rounds):
            time.sleep(seconds)
            write(f"... لسه شغال عند: {_current}")

    try:
        t = threading.Thread(target=loop, daemon=True, name="startup-watchdog")
        t.start()
    except Exception:
        pass
