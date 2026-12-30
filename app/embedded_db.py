"""قاعدة البيانات المدمجة في نسخة الويندوز (الديمو).

البرنامج بيلاقي ملفات PostgreSQL جوه مجلده (`pgsql/bin`)، وأول تشغيل بيعمل قاعدة
في مجلد بيانات المستخدم، ويشغّلها على 127.0.0.1:55433 بس (مش مفتوحة على الشبكة)،
وبيقفلها لما البرنامج يقفل.

قاعدة البيانات بتتجهّز بطريقتين:
  • نسخ مجلد جاهز (`pgdata_template` جنب البرنامج) — ده الطريق في نسخة العميل،
    وinitdb مش بيتشغّل على جهاز العميل خالص.
  • أو تشغيل initdb لو مفيش قالب (وضع التطوير/الاختبار).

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


def _template_dir():
    """مجلد قاعدة بيانات جاهزة بيتبني وقت البناء (pgdata_template جنب البرنامج).

    لو موجود، البرنامج بينسخه بدل ما يشغّل initdb على جهاز العميل — initdb
    بيتشغّل مرة واحدة على جهاز البناء بس، فمشاكل اللغة/الترميز عند العميل
    مبتأثرش خالص.
    """
    env = os.environ.get("FABRIC_PG_TEMPLATE")
    if env:
        return env
    return os.path.join(_app_dir(), "pgdata_template")


def _exe(bindir, name):
    for suffix in (".exe", ""):
        path = os.path.join(bindir, name + suffix)
        if os.path.exists(path):
            return path
    return os.path.join(bindir, name)


# متغيرات بيئة بتتوارث من ويندوز وبتبوّظ initdb (لغة/ترميز/إعدادات قاعدة قديمة).
_BAD_ENV = ("PGDATA", "PGPORT", "PGHOST", "PGUSER", "PGDATABASE", "PGPASSWORD",
            "PGCLIENTENCODING", "PGOPTIONS", "PGSERVICE", "PGSERVICEFILE",
            "LC_ALL", "LC_CTYPE", "LC_COLLATE", "LC_MESSAGES", "LC_MONETARY",
            "LC_NUMERIC", "LC_TIME", "LANG", "LANGUAGE")


def _child_env():
    """بيئة نضيفة لأدوات PostgreSQL: ASCII/C بس، ومن غير أي متغيرات PG موروثة."""
    env = {k: v for k, v in os.environ.items() if k.upper() not in _BAD_ENV}
    env["LC_ALL"] = "C"
    env["LANG"] = "C"
    env["LC_CTYPE"] = "C"
    env["PGCLIENTENCODING"] = "UTF8"
    return env


# أعلام ويندوز: نفصل العملية عن كونسول الأب خالص.
# من غيرها، postgres بيبقى مربوط بكونسول اللي شغّل البرنامج، وأول Ctrl+C أو
# قفل نافذة CMD بيقتله (كود 0xC000013A) والبرنامج مالوش قاعدة بيانات.
_DETACHED_PROCESS = 0x00000008
_CREATE_NEW_PROCESS_GROUP = 0x00000200
_CREATE_NO_WINDOW = 0x08000000


def _hidden_flags():
    """تشغيل أي برنامج كونسول من غير ما تطلع نافذة سوداء تلمع.

    البرنامج نفسه مبني بـ --windowed (مالوش كونسول)، فأي عملية كونسول بيشغّلها
    ويندوز بيعملهالها كونسول جديد — اللي بيبان كـ«نافذة CMD بتفتح وتقفل».
    CREATE_NO_WINDOW بيمنع ده.
    """
    if os.name != "nt":
        return 0
    return _CREATE_NO_WINDOW


def _detach_flags():
    """للسيرفر نفسه: منفصل عن الكونسول (يعيش لو النافذة اتقفلت).

    ملاحظة مهمة: CREATE_NO_WINDOW بيتجاهله ويندوز لو اتحط مع DETACHED_PROCESS
    (كده في التوثيق الرسمي)، فمابنحطوش مع بعض. DETACHED لوحده معناه إن العملية
    بتتعمل من غير كونسول خالص، و SW_HIDE تحت بيمنع أي نافذة لو حصل عكس المتوقع.
    """
    if os.name != "nt":
        return 0
    return _DETACHED_PROCESS | _CREATE_NEW_PROCESS_GROUP


def _server_flags(legacy=False):
    """أعلام تشغيل postgres.exe نفسه.

    الافتراضي: CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
      • العملية بيكون ليها كونسول **غير مرئي** — فمفيش نافذة سودا.
      • وبرضه مش مربوطة بكونسول البرنامج، فقفل البرنامج أو Ctrl+C مايقتلهاش.
      • والكونسول الموجود (المخفي) بيمنع postgres من إنه يعمل AllocConsole،
        فالطريق ده مقفول من أصله.

    legacy=True: DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP (الوضع القديم)
      • DETACHED معناه «مفيش كونسول خالص»، وتوثيق ويندوز بيقول إن العملية
        «تقدر تنادي AllocConsole بعدين وتعمل كونسول» — واللي بيبان كنافذة سودا.
      • سايبينه كخطة بديلة تلقائية: لو CREATE_NO_WINDOW ما اشتغلتش على جهاز،
        بنعيد المحاولة بالأعلام القديمة بدل ما البرنامج يقف.
    """
    if os.name != "nt":
        return 0
    if legacy:
        return _DETACHED_PROCESS | _CREATE_NEW_PROCESS_GROUP
    return _CREATE_NO_WINDOW | _CREATE_NEW_PROCESS_GROUP


def _startupinfo():
    """SW_HIDE — حزام أمان تاني: بيخفي النافذة حتى لو الأعلام ما اشتغلتش."""
    if os.name != "nt":
        return None
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0          # SW_HIDE
    return si


SPAWN_LOG_ENV = "FABRIC_SPAWN_LOG"


def spawn_log_path():
    """مسار سجل تشغيل العمليات. بيتفعّل بمتغير بيئة، ومقفول في التشغيل العادي.

    ليه؟ علشان نثبت مين اللي بيفتح النوافذ السودا: البرنامج بيسجّل كل عملية
    بيشغّلها بنفسه (الوقت + الاسم + الـ PID + الأعلام)، فأي نافذة بتظهر في وقت
    مفيش فيه سطر في السجل ده مش من عندنا.
    """
    return (os.environ.get(SPAWN_LOG_ENV) or "").strip()


def _spawn_line(args, flags, pid=None, rc=None):
    exe = os.path.basename(str(args[0])) if args else "?"
    parts = ["spawn:", exe]
    if flags:
        parts.append("flags=0x%08X" % flags)
    if pid is not None:
        parts.append("pid=%s" % pid)
    if rc is not None:
        parts.append("rc=%s" % rc)
    return " ".join(parts)


def _log_spawn(args, flags, pid=None, rc=None):
    """بيسجّل كل عملية بنشغّلها — في سجل التشغيل دايمًا، وفي ملف تاني لو اتطلب.

    ليه؟ علشان أي نافذة كونسول تظهر (وقت الفتح أو والبرنامج شغال) يبقى فيه سطر
    مقابله بالثانية. نافذة من غير سطر = مش من عندنا.

    - سجل التشغيل: %LOCALAPPDATA%\AlGehanyTex\startup.log (موجود دايمًا)
    - ملف إضافي لو FABRIC_SPAWN_LOG متظبّط على مسار
    """
    line = _spawn_line(args, flags, pid=pid, rc=rc)
    try:
        from app import startup_log
        startup_log.write(line)
    except Exception:
        pass
    path = spawn_log_path()
    if not path:
        return
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "  " + line + "\n")
    except Exception:
        pass


def _hide(kwargs):
    """بيحط كل حاجة بتخفي النافذة على أي عملية كونسول."""
    flags = kwargs.get("creationflags") or 0
    if os.name == "nt" and not flags:
        kwargs["creationflags"] = _CREATE_NO_WINDOW
    si = _startupinfo()
    if si is not None:
        kwargs["startupinfo"] = si
    return kwargs


def _run(args, timeout=120, detach=False):
    flags = _detach_flags() if detach else _hidden_flags()
    kwargs = {"capture_output": True, "text": True, "timeout": timeout,
              "env": _child_env()}
    if flags:
        kwargs["creationflags"] = flags
    res = subprocess.run(args, **_hide(kwargs))
    _log_spawn(args, flags, rc=getattr(res, "returncode", None))
    return res


def _run_detached(args, timeout=120):
    """تشغيل منفصل عن الكونسول ومن غير pipes.

    مهم: من غير pipes خالص. لو استخدمنا capture_output مع DETACHED_PROCESS،
    الـ postmaster المنفصل بيورّث طرف الكتابة في الـ pipe، فـ communicate()
    بيستنى يقفل الـ pipe — يعني البرنامج بيفضل مستني للأبد ومفيش نافذة بتظهر.
    مخرجات pg_ctl بتتكتب في ملف السجل (-l) أصلًا.
    """
    kwargs = {"env": _child_env(), "timeout": timeout,
              "stdin": subprocess.DEVNULL,
              "stdout": subprocess.DEVNULL,
              "stderr": subprocess.DEVNULL}
    flags = _detach_flags()
    if flags:
        kwargs["creationflags"] = flags
    res = subprocess.run(args, **_hide(kwargs))
    _log_spawn(args, flags, rc=getattr(res, "returncode", None))
    return res


def _has_nul(path, size=400000):
    """True لو الملف فيه بايت صفر (علامة إنه اتفسد وهو بيتنقل كنص)."""
    try:
        with open(path, "rb") as f:
            chunk = f.read(size)
        return b"\x00" in chunk
    except Exception:
        return False


def _write_log(path, args, res):
    try:
        with open(path, "w", encoding="utf-8", errors="replace") as f:
            f.write("الأمر: " + " ".join(args) + "\n\n")
            f.write("كود الخروج: " + str(res.returncode) + "\n\n")
            f.write("--- stdout ---\n" + (res.stdout or "") + "\n")
            f.write("--- stderr ---\n" + (res.stderr or "") + "\n")
    except Exception:
        pass


def _initdb(bindir, datadir):
    """تهيئة قاعدة جديدة بـ initdb (وضع التطوير/الاختبار، أو لو مفيش قالب)."""
    sharedir = os.path.abspath(os.path.join(bindir, "..", "share"))
    bki = os.path.join(sharedir, "postgres.bki")
    if os.path.exists(bki) and _has_nul(bki):
        raise RuntimeError(
            "ملفات PostgreSQL تالفة: الملف share\\postgres.bki فيه بايتات غريبة.\n"
            "ده بيحصل لما الملفات تتنسخ أو تتفتح على ماك أو من فولدر مشترك.\n\n"
            "الحل: أعد فك ضغط ملف PostgreSQL (الـ zip) جوه ويندوز نفسه، "
            "وحط مجلد pgsql في مجلد البرنامج من جديد.")
    args = [_exe(bindir, "initdb"), "-D", datadir, "-U", DBUSER,
            "-A", "trust", "-E", "UTF8", "--locale=C"]
    if os.path.exists(bki):
        args += ["-L", sharedir]
    res = _run(args)
    if res.returncode != 0:
        logpath = os.path.join(os.path.dirname(datadir), "initdb.log")
        _write_log(logpath, args, res)
        raise RuntimeError(
            f"initdb فشل.\n\nالأمر:\n{' '.join(args)}\n\n"
            f"آخر الرسائل:\n{(res.stderr or '')[-700:]}\n\n"
            f"السجل الكامل: {logpath}")


def _pid_file(datadir):
    return os.path.join(datadir, "postmaster.pid")


def _clear_orphan(bindir, datadir):
    """بينضّف postmaster قديم سايب وراه shared memory (Windows).

    لو pg_ctl status بيقول مش شغال بس فيه postmaster.pid، ده postmaster مات
    من غير ما ينضّف (أو اتقتل مع كونسول). بنحاول نوقفه فورًا، وبعدها بنمسح الملف.
    """
    pid_file = _pid_file(datadir)
    if not os.path.exists(pid_file):
        return False
    try:
        if _run([_exe(bindir, "pg_ctl"), "-D", datadir, "status"]).returncode == 0:
            return False  # شغال فعلًا، مش هنلمسه
        _run([_exe(bindir, "pg_ctl"), "-D", datadir, "-m", "immediate", "stop"],
             timeout=60)
    except Exception:
        pass
    time.sleep(0.5)
    try:
        if os.path.exists(pid_file):
            os.remove(pid_file)
    except Exception:
        pass
    return True


READY_TIMEOUT = 60
_proc = None


def _start_once(bindir, datadir, logpath, legacy=False):
    """بيشغّل postgres.exe مباشرة — من غير pg_ctl خالص.

    ليه؟ `pg_ctl -w start` بيفضل مستني إشارة من السيرفر، ولما السيرفر يبقى
    منفصل عن الكونسول (DETACHED_PROCESS) ممكن الإشارة ما توصلهوش، فيعلّق
    دقايق ويرجع فشل والسيرفر شغال. هنا إحنا بنشغّل السيرفر وبنسأله بنفسنا
    (SELECT 1) — كل خطوة تحت سيطرتنا.
    """
    global _proc
    exe = _exe(bindir, "postgres")
    kwargs = {"env": _child_env(), "stdin": subprocess.DEVNULL,
              "close_fds": True}
    flags = _server_flags(legacy)
    if flags:
        kwargs["creationflags"] = flags
    _hide(kwargs)
    try:
        os.makedirs(os.path.dirname(logpath), exist_ok=True)
    except Exception:
        pass
    log = open(logpath, "ab", buffering=0)
    try:
        kwargs["stdout"] = log
        kwargs["stderr"] = log
        _proc = subprocess.Popen([exe, "-D", datadir, "-p", PORT,
                                  "-c", "listen_addresses=127.0.0.1"], **kwargs)
        _log_spawn([exe], flags, pid=getattr(_proc, "pid", None))
    finally:
        try:
            log.close()
        except Exception:
            pass
    return _proc


def _tcp_open(host="127.0.0.1", port=None, timeout=2):
    """اختبار بسيط: فيه حد سامع على المنفذ؟"""
    import socket
    try:
        with socket.create_connection((host, int(port or PORT)), timeout=timeout):
            return True
    except Exception:
        return False


def _probe(bindir):
    """SELECT 1 — أصدق اختبار إن السيرفر جاهز فعلًا."""
    try:
        res = _run([_exe(bindir, "psql"), "-h", "127.0.0.1", "-p", PORT,
                    "-U", DBUSER, "-d", "postgres", "-tAc", "SELECT 1"], timeout=15)
    except Exception:
        return False
    return res.returncode == 0 and "1" in (res.stdout or "")


def _wait_ready(bindir, datadir, logpath, seconds=None):
    """بيستنى السيرفر يرد بنفسه. True لو جاهز، False لو الوقت خلص أو العملية ماتت."""
    seconds = READY_TIMEOUT if seconds is None else seconds
    deadline = time.time() + seconds
    next_probe = 0.0
    while time.time() < deadline:
        if _tcp_open():
            # psql عملية كونسول — بنشغّلها كل 3 ثواني مش كل ثانية،
            # علشان مايبقاش فيه عشرين عملية ورا بعض وقت الإقلاع
            if time.time() >= next_probe:
                if _probe(bindir):
                    return True
                next_probe = time.time() + 3
        if _proc is not None and _proc.poll() is not None:
            return _probe(bindir)  # العملية قفلت — مفيش فايدة من الانتظار
        # 0.1 ثانية مش ثانية: السيرفر عادةً بيرد في أقل من نص ثانية، والثانية
        # كاملة كانت بتضيف تأخير ثابت على كل تشغيل.
        time.sleep(0.1)
    return _probe(bindir)


def _log_tail(logpath, size=2000):
    try:
        with open(logpath, encoding="utf-8", errors="replace") as f:
            return f.read()[-size:]
    except Exception:
        return ""


def _ensure_stopped(bindir, datadir, tries=12):
    """بنتأكد إن السيرفر **واقف فعلًا** قبل أي محاولة تشغيل تانية.

    ليه ده مهم: تشغيل نسختين من postgres على نفس مجلد البيانات خطر (نفس ملف
    postmaster.pid ونفس الذاكرة المشتركة). فقبل أي إعادة محاولة لازم دليل على الوقوف:

    1. العملية اللي شغّلناها بنفسنا: نوقفها ونستنى خروجها.
    2. بقايا postmaster: `_clear_orphan` (pg_ctl stop -m immediate + مسح ملف pid).
    3. **دليل ثلاثي**: مفيش ملف `postmaster.pid`، و`pg_ctl status` مش شغال،
       والمنفذ 55433 مش سامع.

    بيرجع True لو ثبت إنه واقف، وFalse لو لسه فيه أثر (وساعتها مش بنشغّل تاني).
    """
    global _proc
    if _proc is not None and _proc.poll() is None:
        try:
            _proc.terminate()
            _proc.wait(timeout=10)
        except Exception:
            try:
                _proc.kill()
                _proc.wait(timeout=10)
            except Exception:
                pass
    pid_file = os.path.join(datadir, "postmaster.pid")
    for _ in range(tries):
        _clear_orphan(bindir, datadir)
        if not os.path.exists(pid_file) and not _tcp_open():
            try:
                st = _run([_exe(bindir, "pg_ctl"), "-D", datadir, "status"])
                if st.returncode != 0:
                    return True
            except Exception:
                return True
        time.sleep(0.5)
    return False


def _start(bindir, datadir, logpath):
    """بيشغّل السيرفر منفصل عن كونسول البرنامج، وبيتعامل مع بقايا postmaster قديم."""
    global _started
    if _server_responding(bindir):
        # سيرفر من جلسة قديمة شغال وبيرد — نستخدمه زي ما هو
        _started = True
        atexit.register(_stop, bindir, datadir)
        return

    _clear_orphan(bindir, datadir)
    res = _start_once(bindir, datadir, logpath)
    ready = _wait_ready(bindir, datadir, logpath)

    used_legacy = False
    if not ready:
        # «pre-existing shared memory block is still in use» أو بقايا postmaster،
        # وأحيانًا أعلام تشغيل السيرفر نفسها على جهاز معيّن — فبنجرب الوضع القديم.
        # بس **بشرط** نثبت إن المحاولة الأولى واقفة فعلًا، وإلا مش بنشغّل نسخة تانية.
        try:
            from app import startup_log as _sl
            _sl.write("السيرفر ما ردّش — بنتأكد إنه واقف قبل المحاولة التانية")
        except Exception:
            pass
        if not _ensure_stopped(bindir, datadir):
            raise RuntimeError(
                "قاعدة البيانات ما ردّتش، ولسه فيه أثر لسيرفر شغّال (ملف postmaster.pid "
                "أو المنفذ 55433 سامع). مش هنشغّل نسخة تانية على نفس البيانات.\n\n"
                f"آخر السجل ({logpath}):\n{_log_tail(logpath, 800) or 'مفيش سجل'}")
        res = _start_once(bindir, datadir, logpath, legacy=True)
        used_legacy = True
        ready = _wait_ready(bindir, datadir, logpath)

    if not ready:
        logpath_s = os.path.join(os.path.dirname(datadir), "pgctl.log")
        _write_log(logpath_s, [os.path.join(bindir, "pg_ctl"), "-D", datadir], res)
        raise RuntimeError(
            f"قاعدة البيانات ما اشتغلتش في {READY_TIMEOUT} ثانية على المنفذ {PORT}.\n\n"
            f"آخر السجل ({logpath}):\n{_log_tail(logpath, 800) or 'مفيش سجل'}\n\n"
            f"السجل الكامل: {logpath_s}")

    _started = True
    try:
        from app import startup_log as _sl
        _sl.write("قاعدة البيانات شغالة"
                  + (" (الوضع القديم DETACHED — بعد فشل CREATE_NO_WINDOW)"
                     if used_legacy else " (CREATE_NO_WINDOW)"))
    except Exception:
        pass
    atexit.register(_stop, bindir, datadir)


def _server_responding(bindir):
    """بيرد فعلًا؟ بنسأل المنفذ الأول (من غير أي عملية) وبعدين psql."""
    if not _tcp_open():
        return False
    return _probe(bindir)


def _server_running(bindir, datadir):
    """السيرفر شغال من المجلد ده؟ (سؤال بس، مش بيمسح ولا بيغيّر حاجة)"""
    if _server_responding(bindir):
        return True
    try:
        return _run([_exe(bindir, "pg_ctl"), "-D", datadir, "status"]).returncode == 0
    except Exception:
        return False


def _prepare_datadir(bindir, datadir):
    """بتتأكد إن مجلد البيانات جاهز. **مبتمسحش أي بيانات سليمة أبدًا.**

    - مجلد فيه PG_VERSION → بنسيبه زي ما هو (حتى لو السيرفر مش شغال؛ الإصلاح
      بيبقى بالتشغيل مش بالمسح).
    - مجلد فيه بيانات بس مفيش PG_VERSION (محاولة فاشلة) والسيرفر مش شغال منه
      → بنعيد بناءه من القالب/initdb.
    - السيرفر شغال من المجلد → مش بنلمسه خالص.
    """
    version = os.path.join(datadir, "PG_VERSION")
    if os.path.exists(version):
        return
    if os.path.isdir(datadir) and os.listdir(datadir):
        if _server_running(bindir, datadir):
            # فيه سيرفر شغال من المجلد ده — ممنوع نلمسه
            return
        shutil.rmtree(datadir, ignore_errors=True)
    template = _template_dir()
    if template and os.path.exists(os.path.join(template, "PG_VERSION")):
        if os.path.exists(datadir):
            shutil.rmtree(datadir, ignore_errors=True)
        try:
            shutil.copytree(template, datadir)
        except Exception as ex:
            raise RuntimeError(
                f"نسخ قاعدة البيانات الجاهزة فشل ({template} ← {datadir}): {ex}")
    else:
        os.makedirs(datadir, exist_ok=True)
        _initdb(bindir, datadir)


def _set_env():
    os.environ["FABRIC_DB_HOST"] = "127.0.0.1"
    os.environ["FABRIC_DB_PORT"] = PORT
    os.environ["FABRIC_DB_NAME"] = DBNAME
    os.environ["FABRIC_DB_USER"] = DBUSER


def _ensure_database(bindir):
    """بيعمل قاعدة fabric_demo لو مش موجودة."""
    res = _run([_exe(bindir, "psql"), "-h", "127.0.0.1", "-p", PORT, "-U", DBUSER,
                "-d", "postgres", "-tAc",
                f"SELECT 1 FROM pg_database WHERE datname = '{DBNAME}'"])
    if "1" not in (res.stdout or ""):
        _run([_exe(bindir, "createdb"), "-h", "127.0.0.1", "-p", PORT, "-U", DBUSER,
              DBNAME])


def embedded_mode():
    """إحنا شغالين على القاعدة المدمجة؟"""
    if os.environ.get("FABRIC_DB_HOST"):
        return os.environ.get("FABRIC_DB_PORT") == PORT
    if os.name != "nt" and os.environ.get("FABRIC_EMBEDDED") != "1":
        return False
    return _bin_dir() is not None


_recover_at = 0.0


def recover():
    """بيحاول يشغّل قاعدة البيانات تاني بعد ما قطعت في نص الشغل.

    بيترجع True لو بقت شغالة وبترد. مفيش أي مسح لبيانات هنا.
    محاولة واحدة كل 15 ثانية بالكتير — علشان لو القاعدة بتقع وترجع،
    البرنامج مايشغّلش عشرين عملية كونسول ورا بعض في ثانية.
    """
    global _recover_at
    if not embedded_mode():
        return False
    now = time.time()
    if now - _recover_at < 15:
        return False
    _recover_at = now
    bindir = _bin_dir()
    if not bindir:
        return False
    if _probe(bindir):
        _set_env()
        return True
    datadir = _data_dir()
    logpath = os.path.join(os.path.dirname(datadir), "postgres.log")
    try:
        os.makedirs(os.path.dirname(datadir), exist_ok=True)
        if not os.path.exists(os.path.join(datadir, "PG_VERSION")):
            return False  # البيانات نفسها مش موجودة — مش مكان إصلاح تلقائي
        _start(bindir, datadir, logpath)
        if not _probe(bindir):
            return False
        _ensure_database(bindir)
        _set_env()
        return True
    except Exception:
        return False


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

    _prepare_datadir(bindir, datadir)

    if not os.path.exists(os.path.join(datadir, "PG_VERSION")):
        raise RuntimeError(f"مجلد البيانات مش جاهز: {datadir}")

    _start(bindir, datadir, logpath)

    _ensure_database(bindir)
    _set_env()
    return True


def _stop(bindir, datadir):
    try:
        _run_detached([_exe(bindir, "pg_ctl"), "-D", datadir, "-m", "fast", "stop"],
                      timeout=60)
    except Exception:
        pass
