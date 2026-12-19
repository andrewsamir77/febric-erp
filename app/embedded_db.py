"""قاعدة البيانات المدمجة في نسخة الويندوز (الديمو).

البرنامج بيلاقي ملفات PostgreSQL جوه مجلده (`pgsql/bin`)، وأول تشغيل بيعمل قاعدة
في مجلد بيانات المستخدم، ويشغّلها على 127.0.0.1:55433 بس (مش مفتوحة على الشبكة)،
وبيقفلها لما البرنامج يقفل.

في التطوير أو على السيرفر: مفيش أي حاجة بتتنفذ (بيستخدم config.ini زي العادي).
للاختبار على لينكس: FABRIC_EMBEDDED=1 و FABRIC_PG_BIN=<مجلد bin>.
"""

import atexit
import os
import shutil
import subprocess
import sys
import time

PORT = "55433"
DBNAME = "fabric_demo"
DBUSER = "fabric"
_started = False


def _app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _bin_dir():
    env = os.environ.get("FABRIC_PG_BIN")
    if env and os.path.isdir(env):
        return env
    for name in ("pgsql", "postgres", "pgsql-win"):
        cand = os.path.join(_app_dir(), name, "bin")
        if os.path.isdir(cand):
            return cand
    return None


def _data_dir():
    env = os.environ.get("FABRIC_PG_DATA")
    if env:
        return env
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"),
                                                          ".local", "share")
    return os.path.join(base, "AlGehanyTex", "pgdata")


def _exe(bindir, name):
    for suffix in (".exe", ""):
        path = os.path.join(bindir, name + suffix)
        if os.path.exists(path):
            return path
    return os.path.join(bindir, name)


def _run(args, timeout=120):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)


def ensure_started():
    """بيشغّل قاعدة البيانات المدمجة لو إحنا في نسخة ويندوز. بيرجع True لو اشتغلت."""
    global _started
    if os.environ.get("FABRIC_DB_HOST"):
        return True
    if os.name != "nt" and os.environ.get("FABRIC_EMBEDDED") != "1":
        return False
    bindir = _bin_dir()
    if not bindir:
        return False
    datadir = _data_dir()
    logpath = os.path.join(os.path.dirname(datadir), "postgres.log")
    os.makedirs(os.path.dirname(datadir), exist_ok=True)

    if not os.path.exists(os.path.join(datadir, "PG_VERSION")):
        # مجلد ناقص من محاولة فاشلة قبل كده — بنمسحه علشان initdb يقبل
        if os.path.isdir(datadir) and os.listdir(datadir):
            shutil.rmtree(datadir, ignore_errors=True)
        os.makedirs(datadir, exist_ok=True)
        sharedir = os.path.abspath(os.path.join(bindir, "..", "share"))
        args = [_exe(bindir, "initdb"), "-D", datadir, "-U", DBUSER,
                "-A", "trust", "-E", "UTF8", "--locale=C"]
        if os.path.exists(os.path.join(sharedir, "postgres.bki")):
            args += ["-L", sharedir]
        res = _run(args)
        if res.returncode != 0:
            raise RuntimeError(
                f"initdb فشل ({_exe(bindir, 'initdb')}): {res.stderr[-700:]}")

    started = _run([_exe(bindir, "pg_ctl"), "-D", datadir, "status"])
    if started.returncode != 0:
        res = _run([_exe(bindir, "pg_ctl"), "-D", datadir, "-l", logpath,
                    "-o", f"-p {PORT} -c listen_addresses=127.0.0.1", "-w", "start"])
        if res.returncode != 0:
            raise RuntimeError(f"تشغيل قاعدة البيانات فشل: {res.stderr[-500:]}")
        _started = True
        atexit.register(_stop, bindir, datadir)
        for _ in range(20):
            if _run([_exe(bindir, "pg_ctl"), "-D", datadir, "status"]).returncode == 0:
                break
            time.sleep(0.5)

    # تأكيد إن السيرفر شغال فعلًا — لو مش شغال بنطلع رسالة فيها آخر اللوج
    ready = False
    for _ in range(15):
        probe = _run([_exe(bindir, "psql"), "-h", "127.0.0.1", "-p", PORT,
                      "-U", DBUSER, "-d", "postgres", "-tAc", "SELECT 1"], timeout=20)
        if probe.returncode == 0 and "1" in (probe.stdout or ""):
            ready = True
            break
        time.sleep(1)
    if not ready:
        tail = ""
        try:
            with open(logpath, encoding="utf-8", errors="replace") as f:
                tail = f.read()[-800:]
        except Exception:
            pass
        raise RuntimeError(
            f"قاعدة البيانات ما اشتغلتش على المنفذ {PORT}.\n"
            f"ملف السجل: {logpath}\n\n{tail or 'مفيش سجل'}")

    res = _run([_exe(bindir, "psql"), "-h", "127.0.0.1", "-p", PORT, "-U", DBUSER,
                "-d", "postgres", "-tAc",
                f"SELECT 1 FROM pg_database WHERE datname = '{DBNAME}'"])
    if "1" not in (res.stdout or ""):
        _run([_exe(bindir, "createdb"), "-h", "127.0.0.1", "-p", PORT, "-U", DBUSER,
              DBNAME])

    os.environ["FABRIC_DB_HOST"] = "127.0.0.1"
    os.environ["FABRIC_DB_PORT"] = PORT
    os.environ["FABRIC_DB_NAME"] = DBNAME
    os.environ["FABRIC_DB_USER"] = DBUSER
    return True


def _stop(bindir, datadir):
    try:
        _run([_exe(bindir, "pg_ctl"), "-D", datadir, "-m", "fast", "stop"], timeout=60)
    except Exception:
        pass
