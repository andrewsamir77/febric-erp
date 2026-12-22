"""اختبار تشغيل قاعدة البيانات المدمجة: الفصل عن الكونسول وتنضيف بقايا postmaster.

مش محتاج PostgreSQL — بيستخدم pg_ctl مزيف (سكربت بيرجع الأكواد اللي عايزينها).
"""
import os
import stat
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


from app import embedded_db as e  # noqa: E402

# 1) أعلام الفصل عن الكونسول (ويندوز)
check("DETACHED_PROCESS = 0x8", e._DETACHED_PROCESS == 0x00000008)
check("CREATE_NEW_PROCESS_GROUP = 0x200", e._CREATE_NEW_PROCESS_GROUP == 0x00000200)
if os.name != "nt":
    check("على لينكس مفيش أعلام ويندوز", e._detach_flags() == 0)
else:
    check("على ويندوز الاتنين مع بعض",
          e._detach_flags() == (0x8 | 0x200), e._detach_flags())

# 2) مسار ملف الـ pid
check("مسار postmaster.pid صح",
      e._pid_file("/x/pgdata").endswith(os.path.join("pgdata", "postmaster.pid")))

# 3) كشف الملفات التالفة (بايتات صفر)
tmp = tempfile.mkdtemp()
bad = os.path.join(tmp, "bad.bki")
open(bad, "wb").write(b"create x\x00\xe3\x00\xe1\n")
good = os.path.join(tmp, "good.bki")
open(good, "wb").write(b"create x 1 2 3\n")
check("بيكشف ملف فيه بايتات صفر", e._has_nul(bad) is True)
check("الملف السليم بيعدي", e._has_nul(good) is False)
check("ملف مش موجود = مش تالف", e._has_nul(os.path.join(tmp, "nope")) is False)

# 4) بيئة نضيفة لأدوات PostgreSQL
os.environ["PGCLIENTENCODING"] = "ARABIC"
os.environ["PGDATA"] = "/should/be/removed"
os.environ["LANG"] = "ar_EG.UTF-8"
env = e._child_env()
check("LC_ALL = C", env.get("LC_ALL") == "C")
check("LANG اتشال واستبدل بـ C", env.get("LANG") == "C")
check("PGDATA الموروث اتشال", "PGDATA" not in env)
check("PGCLIENTENCODING بقى UTF8", env.get("PGCLIENTENCODING") == "UTF8")
os.environ.pop("PGDATA", None)
os.environ.pop("LANG", None)
os.environ.pop("PGCLIENTENCODING", None)

# 5) تنضيف postmaster.pid قديم (pg_ctl مزيف: status بيرجع 1، stop بيرجع 0)
fakebin = os.path.join(tmp, "bin")
os.makedirs(fakebin)
pgctl = os.path.join(fakebin, "pg_ctl")
with open(pgctl, "w", encoding="utf-8") as f:
    f.write("#!/bin/sh\n"
            "for a in \"$@\"; do\n"
            "  if [ \"$a\" = status ]; then echo 'no server running'; exit 1; fi\n"
            "  if [ \"$a\" = start ]; then echo started; exit 0; fi\n"
            "done\n"
            "echo stopped\nexit 0\n")
os.chmod(pgctl, os.stat(pgctl).st_mode | stat.S_IEXEC)

datadir = os.path.join(tmp, "pgdata")
os.makedirs(datadir)
pid = e._pid_file(datadir)
open(pid, "w", encoding="utf-8").write("999999\n")

check("فيه postmaster.pid قبل التنضيف", os.path.exists(pid))
cleaned = e._clear_orphan(fakebin, datadir)
check("اتنضّف", cleaned is True and not os.path.exists(pid))

# 6) لو السيرفر شغال فعلًا، مينضّفش وميلمسش حاجة
with open(pgctl, "w", encoding="utf-8") as f:
    f.write("#!/bin/sh\nfor a in \"$@\"; do\n"
            "  if [ \"$a\" = status ]; then exit 0; fi\ndone\nexit 0\n")
os.chmod(pgctl, os.stat(pgctl).st_mode | stat.S_IEXEC)
open(pid, "w", encoding="utf-8").write("123\n")
cleaned2 = e._clear_orphan(fakebin, datadir)
check("سيرفر شغال = مفيش تنضيف", cleaned2 is False and os.path.exists(pid))

# 7) مفيش pid = مفيش تنضيف
os.remove(pid)
check("مفيش pid = مفيش تنضيف", e._clear_orphan(fakebin, datadir) is False)

# 8) التشغيل بيمرر أعلام الفصل (على لينكس = 0، بس بنتأكد إن الكود بيستخدم detach)
src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "app", "embedded_db.py"), encoding="utf-8").read()
check("التشغيل بيفصل عن الكونسول", "_detach_flags()" in src)
check("بيشغّل postgres مباشرة مش pg_ctl start", '"postgres")' in src and "Popen" in src)
check("فيه إعادة محاولة عند shared memory", "shared memory" in src)

# 9) الانتظار بقى عندنا مش pg_ctl -w (اللي كان بيعلّق 120 ثانية على ويندوز)
check("فيه READY_TIMEOUT", getattr(e, "READY_TIMEOUT", 0) >= 20, getattr(e, "READY_TIMEOUT", None))
check("مفيش pg_ctl -w في التشغيل", '"-w"' not in src)
check("الانتظار بيعمل SELECT 1 بنفسه", "def _probe" in src and "SELECT 1" in src)
check("فيه اختبار منفذ TCP", "def _tcp_open" in src)

fakebin2 = os.path.join(tmp, "bin2")
os.makedirs(fakebin2)
psql = os.path.join(fakebin2, "psql")
with open(psql, "w", encoding="utf-8") as f:
    f.write("#!/bin/sh\nexit 1\n")
os.chmod(psql, os.stat(psql).st_mode | stat.S_IEXEC)
pg2 = os.path.join(fakebin2, "pg_ctl")
with open(pg2, "w", encoding="utf-8") as f:
    f.write("#!/bin/sh\nexit 0\n")
os.chmod(pg2, os.stat(pg2).st_mode | stat.S_IEXEC)
check("psql فاشل = مش جاهز", e._probe(fakebin2) is False)
import time as _time
t0 = _time.time()
ready = e._wait_ready(fakebin2, datadir, os.path.join(tmp, "x.log"), seconds=2)
took = _time.time() - t0
check("الانتظار بيرجع False بسرعة لو مفيش سيرفر", ready is False and took < 10, round(took, 1))
check("منفذ مقفول = False", e._tcp_open(port=1) is False)

# 10) البرنامج بيفتح نافذة حتى لو قاعدة البيانات فشلت
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
main_src = open(os.path.join(root, "main.py"), encoding="utf-8").read()
check("main.py فيه prepare_database", "def prepare_database" in main_src)
check("main.py بيعرض StartupErrorDialog مش رسالة بس",
      "StartupErrorDialog" in main_src)
check("فيه سجل تشغيل", os.path.exists(os.path.join(root, "app", "startup_log.py")))

# 11) ممنوع مسح بيانات سليمة، ومسح الناقصة بس لما السيرفر مش شغال
tmpl = os.path.join(tmp, "tmpl")
os.makedirs(tmpl)
open(os.path.join(tmpl, "PG_VERSION"), "w", encoding="utf-8").write("16\n")
open(os.path.join(tmpl, "marker.txt"), "w", encoding="utf-8").write("template\n")
os.environ["FABRIC_PG_TEMPLATE"] = tmpl

good_dir = os.path.join(tmp, "good_data")
os.makedirs(good_dir)
open(os.path.join(good_dir, "PG_VERSION"), "w", encoding="utf-8").write("16\n")
keep = os.path.join(good_dir, "keepme.txt")
open(keep, "w", encoding="utf-8").write("data\n")
e._prepare_datadir(fakebin, good_dir)
check("مجلد فيه PG_VERSION مبيتمسحش", os.path.exists(keep))

# مجلد pg_ctl بيرجع «مش شغال» (status = 1)
stopped_bin = os.path.join(tmp, "bin_stopped")
os.makedirs(stopped_bin)
pg_stop = os.path.join(stopped_bin, "pg_ctl")
with open(pg_stop, "w", encoding="utf-8") as f:
    f.write("#!/bin/sh\nexit 1\n")
os.chmod(pg_stop, os.stat(pg_stop).st_mode | stat.S_IEXEC)

broken = os.path.join(tmp, "broken_data")
os.makedirs(broken)
open(os.path.join(broken, "junk.txt"), "w", encoding="utf-8").write("x\n")
e._prepare_datadir(stopped_bin, broken)
check("مجلد ناقص بيتعاد بناؤه من القالب",
      os.path.exists(os.path.join(broken, "PG_VERSION"))
      and not os.path.exists(os.path.join(broken, "junk.txt")))

busy = os.path.join(tmp, "busy_data")
os.makedirs(busy)
busy_file = os.path.join(busy, "junk2.txt")
open(busy_file, "w", encoding="utf-8").write("x\n")
pg3 = os.path.join(fakebin, "pg_ctl")
with open(pg3, "w", encoding="utf-8") as f:
    f.write("#!/bin/sh\nexit 0\n")
os.chmod(pg3, os.stat(pg3).st_mode | stat.S_IEXEC)
e._prepare_datadir(fakebin, busy)
check("سيرفر شغال من المجلد = ممنوع المسح", os.path.exists(busy_file))
os.environ.pop("FABRIC_PG_TEMPLATE", None)

# 12) استرجاع القاعدة في نص الشغل
check("فيه recover()", hasattr(e, "recover"))
check("recover بترجع False لو مش مدمجة", e.recover() is False)

from app import db  # noqa: E402
check("db فيه إعادة محاولة تشغيل القاعدة", hasattr(db, "_recover_embedded"))

from app.ui import errors  # noqa: E402
import psycopg2  # noqa: E402
check("بيعرف خطأ الاتصال (OperationalError)",
      errors.is_connection_error(psycopg2.OperationalError("connection refused")) is True)
check("بيعرف نص Connection refused",
      errors.is_connection_error(Exception("could not connect: Connection refused")) is True)
check("خطأ عادي مش اتصال", errors.is_connection_error(ValueError("الكمية غلط")) is False)

# 13) مفيش نوافذ CMD بتلمع: كل عملية كونسول بتتشغّل من غير نافذة
check("CREATE_NO_WINDOW = 0x08000000", e._CREATE_NO_WINDOW == 0x08000000)
if os.name != "nt":
    check("على لينكس مفيش أعلام نوافذ", e._hidden_flags() == 0)
check("_run بيستخدم أعلام إخفاء النافذة", "_hidden_flags()" in src)
check("تشغيل السيرفر بيستخدم أعلام detach", "flags = _detach_flags()" in src)
check("postgres بيشتغل من غير نافذة", "_CREATE_NO_WINDOW" in src and "Popen" in src)
check("مفيش shell=True في تشغيل القاعدة", "shell=True" not in src)

# 14) الأصول (الصور) لازم تتبني مع البرنامج — من غيرها أيقونات سوداء
root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
be_src = open(os.path.join(root_dir, "tools", "build_exe.py"), encoding="utf-8").read()
check("البناء بيضيف app/ui/assets", "ui" in be_src and "assets" in be_src)

from app.ui import theme  # noqa: E402
check("_asset بيرجع فاضي لو الملف مش موجود",
      theme._asset("definitely_missing_xyz.png") == "")
q = theme.qss()
check("مفيش image: url فارغ في الاستايل", 'url("")' not in q)
check("الأيقونات موجودة في الاستايل", "arrow_down.png" in q)


# ---------- نوافذ الكونسول المخفية (شكوى العميل: نوافذ سودة وقت الفتح) ----------
import io as _io
_src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "app", "embedded_db.py"), encoding="utf-8").read()
check("كل استدعاء subprocess.run بيمر على _hide", _src.count("subprocess.run(args, **_hide(kwargs))") == 2,
      _src.count("subprocess.run(args, **_hide(kwargs))"))
check("تشغيل السيرفر بيمر على _hide", "_hide(kwargs)\n    try:" in _src)
check("DETACHED مش متحطوط مع CREATE_NO_WINDOW (ويندوز بيتجاهلها ساعتها)",
      "_DETACHED_PROCESS | _CREATE_NEW_PROCESS_GROUP | _CREATE_NO_WINDOW" not in _src)
check("فيه STARTUPINFO بـ SW_HIDE كحزام تاني", "STARTF_USESHOWWINDOW" in _src and "SW_HIDE" in _src)
check("الـ psql مش بيتشغّل كل ثانية وقت الإقلاع", "next_probe" in _src)
check("recover ليها تهدئة علشان مايتعملش عشرين عملية ورا بعض", "_recover_at" in _src)

# سجل تشغيل العمليات (تشخيص النوافذ السودا)
_tmp_log = os.path.join(tempfile.mkdtemp(), "spawn.log")
os.environ.pop(e.SPAWN_LOG_ENV, None)
check("السجل مقفول افتراضيًا", e.spawn_log_path() == "")
from app import startup_log as _sl
_sl_before = 0
try:
    _sl_before = len(open(_sl.path(), encoding="utf-8").read().splitlines())
except Exception:
    pass
e._log_spawn(["C:/x/pg_ctl.exe"], 0x08000000, pid=42, rc=0)
check("مفيش ملف spawn.log من غير المتغير", not os.path.exists(_tmp_log))
_sl_lines = open(_sl.path(), encoding="utf-8").read().splitlines()
check("كل عملية بتتسجل في سجل التشغيل دايمًا",
      len(_sl_lines) == _sl_before + 1 and "spawn: pg_ctl.exe" in _sl_lines[-1],
      _sl_lines[-1] if _sl_lines else "")
os.environ[e.SPAWN_LOG_ENV] = _tmp_log
e._log_spawn(["C:/x/pg_ctl.exe"], 0x08000000, pid=42, rc=0)
e._log_spawn(["C:/x/postgres.exe"], 0x00000208, pid=43)
_lines = open(_tmp_log, encoding="utf-8").read().strip().splitlines()
check("السجل بيكتب سطر لكل عملية", len(_lines) == 2, _lines)
check("السطر فيه اسم العملية والأعلام والـ PID",
      "pg_ctl.exe" in _lines[0] and "0x08000000" in _lines[0] and "pid=42" in _lines[0],
      _lines[0])
check("السطر التاني للـ postgres", "postgres.exe" in _lines[1], _lines[1])
os.environ.pop(e.SPAWN_LOG_ENV, None)
check("CREATE_NO_WINDOW مش بيتحط مع DETACHED_PROCESS",
      (e._detach_flags() & e._CREATE_NO_WINDOW) == 0, hex(e._detach_flags()))

# أعلام السيرفر: الافتراضي CREATE_NO_WINDOW (مفيش نافذة، ومش مربوط بكونسول البرنامج)
_sf = e._server_flags()
_lg = e._server_flags(legacy=True)
if os.name == "nt":
    check("السيرفر افتراضيًا بـ CREATE_NO_WINDOW",
          _sf & e._CREATE_NO_WINDOW, hex(_sf))
    check("السيرفر مش شغّال DETACHED في الوضع الافتراضي",
          not (_sf & e._DETACHED_PROCESS), hex(_sf))
    check("السيرفر في مجموعة عمليات خاصة", _sf & e._CREATE_NEW_PROCESS_GROUP, hex(_sf))
    check("الوضع القديم لسه موجود كخطة بديلة",
          _lg == (e._DETACHED_PROCESS | e._CREATE_NEW_PROCESS_GROUP), hex(_lg))
else:
    check("على غير ويندوز مفيش أعلام", _sf == 0 and _lg == 0)
check("فيه إعادة محاولة تلقائية بالأعلام القديمة", "legacy=True" in _src)
# بوابة الأمان: مفيش تشغيل تاني قبل إثبات وقوف الأول
_sd = os.path.join(tmp, "safe")
os.makedirs(_sd, exist_ok=True)
# pg_ctl مزيف خاص بالبلوك ده: status بيقول «مش شغال» (زي الحالة الحقيقية)
_sbin = os.path.join(tmp, "safe_bin")
os.makedirs(_sbin, exist_ok=True)
_spg = os.path.join(_sbin, "pg_ctl")
with open(_spg, "w", encoding="utf-8") as _f:
    _f.write("#!/bin/sh\n"
             "for a in \"$@\"; do\n"
             "  if [ \"$a\" = status ]; then echo 'no server running'; exit 1; fi\n"
             "done\nexit 0\n")
os.chmod(_spg, os.stat(_spg).st_mode | stat.S_IEXEC)
_orig_tcp = e._tcp_open
_orig_clear = e._clear_orphan
_orig_start_once = e._start_once
_orig_wait = e._wait_ready
_orig_responding = e._server_responding
_orig_ensure = e._ensure_stopped

e._tcp_open = lambda *a, **k: False
e._clear_orphan = lambda *a, **k: None
check("بيعتبره واقف لما مفيش pid والمنفذ مقفول",
      e._ensure_stopped(_sbin, _sd, tries=2) is True)

_pid2 = e._pid_file(_sd)
open(_pid2, "w", encoding="utf-8").write("12345\n")
check("مش بيعتبره واقف ولسه فيه postmaster.pid",
      e._ensure_stopped(_sbin, _sd, tries=2) is False)
os.remove(_pid2)

_calls = {"start": 0}
def _fake_start(bindir, datadir, logpath, legacy=False):
    _calls["start"] += 1
    return None
e._start_once = _fake_start
e._wait_ready = lambda *a, **k: False
e._server_responding = lambda *a, **k: False
e._ensure_stopped = lambda *a, **k: False
try:
    e._start(_sbin, _sd, os.path.join(_sd, "pg.log"))
    _raised = False
except RuntimeError as ex:
    _raised = "نسخة تانية" in str(ex) or "postmaster.pid" in str(ex)
check("لو الأول مش متأكد إنه وقف: مفيش تشغيل تاني + خطأ واضح",
      _raised and _calls["start"] == 1, (_raised, _calls["start"]))

_calls["start"] = 0
_seen = []
def _fake_start2(bindir, datadir, logpath, legacy=False):
    _calls["start"] += 1
    _seen.append(legacy)
    return None
e._start_once = _fake_start2
_waits = {"n": 0}
def _fake_wait(*a, **k):
    _waits["n"] += 1
    return _waits["n"] >= 2
e._wait_ready = _fake_wait
e._ensure_stopped = lambda *a, **k: True
e._start(_sbin, _sd, os.path.join(_sd, "pg.log"))
check("بعد إثبات الوقوف: محاولة تانية بالوضع القديم بس",
      _calls["start"] == 2 and _seen == [False, True], (_calls["start"], _seen))

# (هـ) عملية حقيقية: التشغيل ثم التأكد من الوقوف بيقتل العملية فعلًا
_pbin = os.path.join(tmp, "proc_bin")
os.makedirs(_pbin, exist_ok=True)
_pg = os.path.join(_pbin, "postgres")
with open(_pg, "w", encoding="utf-8") as _f:
    _f.write("#!/bin/sh\nexec sleep 30\n")
os.chmod(_pg, os.stat(_pg).st_mode | stat.S_IEXEC)
_pctl = os.path.join(_pbin, "pg_ctl")
with open(_pctl, "w", encoding="utf-8") as _f:
    _f.write("#!/bin/sh\nfor a in \"$@\"; do\n"
             "  if [ \"$a\" = status ]; then exit 1; fi\ndone\nexit 0\n")
os.chmod(_pctl, os.stat(_pctl).st_mode | stat.S_IEXEC)
_pd = os.path.join(tmp, "proc_pgdata")
os.makedirs(_pd, exist_ok=True)
_orig_start_once(_pbin, _pd, os.path.join(tmp, "proc.log"))
_alive_before = e._proc is not None and e._proc.poll() is None
_stopped_ok = _orig_ensure(_pbin, _pd, tries=3)
_alive_after = e._proc is not None and e._proc.poll() is None
check("العملية بتشتغل فعلًا وبعدين تتأكد إنها واقفة",
      _alive_before and _stopped_ok and not _alive_after,
      (_alive_before, _stopped_ok, _alive_after))

e._tcp_open = _orig_tcp
e._clear_orphan = _orig_clear
e._start_once = _orig_start_once
e._wait_ready = _orig_wait
e._server_responding = _orig_responding
e._ensure_stopped = _orig_ensure

check("النسخة المجمّعة مابتعملش كونسول تشخيص",
      'getattr(sys, "frozen", False)' in open(
          os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "app", "startup_log.py"), encoding="utf-8").read())

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
