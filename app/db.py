import configparser
import os
import sys
import threading
from contextlib import contextmanager

import psycopg2
from psycopg2.extras import RealDictCursor

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# اتصال لكل thread: الواجهة بتشتغل على الـ main thread، وأي شغل في الخلفية
# بياخد اتصاله لوحده، فمفيش اتصال مشترك بين اتنين.
_local = threading.local()

MIGRATIONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "migrations")


def _read_ini(path):
    p = configparser.ConfigParser()
    p.read(path, encoding="utf-8")
    return p


def _cfg():
    """بيقرا config.ini، ولو فيه config.local.ini بيقراه ويغلب عليه.
    config.local.ini ده ملف كل جهاز لوحده (بيانات السيرفر الحقيقية) وما بيتبعتش
    مع النسخة اللي بتتوزع."""
    p = _read_ini(os.path.join(BASE_DIR, "config.ini"))
    local_path = os.path.join(BASE_DIR, "config.local.ini")
    if os.path.exists(local_path):
        local = _read_ini(local_path)
        for section in local.sections():
            if not p.has_section(section):
                p.add_section(section)
            for key, value in local.items(section):
                p.set(section, key, value)
    s = p["database"] if p.has_section("database") else {}
    cfg = dict(
        host=s.get("host", "localhost"),
        port=int(s.get("port", 5432)),
        dbname=s.get("name", "fabric"),
        user=s.get("user", "fabric_user"),
        password=s.get("password", ""),
    )
    # قاعدة البيانات المدمجة (نسخة الديمو) بتغلب على الإعدادات
    if os.environ.get("FABRIC_DB_HOST"):
        cfg.update(
            host=os.environ["FABRIC_DB_HOST"],
            port=int(os.environ.get("FABRIC_DB_PORT", "55433")),
            dbname=os.environ.get("FABRIC_DB_NAME", "fabric_demo"),
            user=os.environ.get("FABRIC_DB_USER", "fabric"),
            password="",
        )
    return cfg


def _recover_embedded():
    """لو القاعدة مدمجة (نسخة العميل) وقطعت، نحاول نشغّلها تاني مرة واحدة."""
    try:
        from app import embedded_db
        ok = bool(embedded_db.recover())
        if ok:
            try:
                from app import startup_log
                startup_log.write("قاعدة البيانات اشتغلت تاني بعد قطع الاتصال")
            except Exception:
                pass
        return ok
    except Exception:
        return False


def conn():
    c = getattr(_local, "conn", None)
    if c is not None and not c.closed:
        return c
    try:
        c = psycopg2.connect(connect_timeout=5, **_cfg())
    except psycopg2.OperationalError:
        if not _recover_embedded():
            raise
        c = psycopg2.connect(connect_timeout=5, **_cfg())
    _local.conn = c
    return c


def reset():
    c = getattr(_local, "conn", None)
    try:
        if c is not None:
            c.close()
    except Exception:
        pass
    _local.conn = None
    _local.tx_depth = 0


def in_transaction():
    """هل فيه معاملة مفتوحة على الاتصال الحالي؟"""
    return getattr(_local, "tx_depth", 0) > 0


def query(sql, params=None):
    """ينفذ استعلام ويرجع صفوف كـ dict. يعيد الاتصال مرة لو السيرفر قطع.

    جوه معاملة مفتوحة الاستعلام بيمشي على نفس الاتصال من غير commit: القرار
    (الحفظ أو الرجوع) للمعاملة الخارجية بس. قبل كده كان بيحفظ في نص المعاملة،
    فأي خطأ بعديه كان بيسيب المستند نصّ مرجّل.
    """
    if in_transaction():
        c = conn()
        with c.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            return cur.fetchall() if cur.description else []
    for attempt in (1, 2):
        c = None
        try:
            c = conn()
            with c.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(sql, params)
                rows = cur.fetchall() if cur.description else []
            c.commit()
            return rows
        except (psycopg2.OperationalError, psycopg2.InterfaceError):
            reset()
            if attempt == 2:
                raise
            _recover_embedded()
        except Exception:
            if c is not None:
                c.rollback()
            raise


@contextmanager
def transaction():
    """لعمليات متعددة الخطوات (فواتير، استلام): يا كلها تتحفظ يا ولا حاجة.

    المعاملات بتتقبل بعضها: الداخلية ما بتحفظش، والحفظ والرجوع بيحصلوا على
    الخارجية بس — فأي خطأ في أي مستوى بيرجّع المستند كله.
    """
    c = conn()
    depth = getattr(_local, "tx_depth", 0)
    _local.tx_depth = depth + 1
    try:
        with c.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
        if depth == 0:
            c.commit()
    except Exception:
        if depth == 0:
            try:
                c.rollback()
            except Exception:
                reset()
        raise
    finally:
        _local.tx_depth = depth


def migrations():
    """ملفات الترقية المرقّمة: [(رقم, اسم الملف)] مرتبة."""
    if not os.path.isdir(MIGRATIONS_DIR):
        return []
    out = []
    for name in os.listdir(MIGRATIONS_DIR):
        if not name.endswith(".sql"):
            continue
        try:
            version = int(name.split("_", 1)[0])
        except ValueError:
            continue
        out.append((version, name))
    return sorted(out)


def schema_version():
    rows = query("SELECT COALESCE(MAX(version), 0) AS v FROM schema_version")
    return int(rows[0]["v"]) if rows else 0


def migrate():
    """بيطبّق أي ترقية لسه ما اتطبقتش، كل ملف في معاملة واحدة، وبيسجلها
    في schema_version. آمن لو اتشغل أكتر من مرة."""
    applied = []
    with transaction() as cur:
        cur.execute(
            "CREATE TABLE IF NOT EXISTS schema_version ("
            " version INT PRIMARY KEY, name TEXT NOT NULL,"
            " applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        cur.execute("SELECT COALESCE(MAX(version), 0) AS v FROM schema_version")
        current = int(cur.fetchone()["v"])
        for version, name in migrations():
            if version <= current:
                continue
            with open(os.path.join(MIGRATIONS_DIR, name), encoding="utf-8") as f:
                cur.execute(f.read())
            cur.execute("INSERT INTO schema_version(version, name) VALUES (%s, %s)",
                        (version, name))
            applied.append(name)
    return applied


def init_schema():
    """بيجهّز قاعدة البيانات: يطبّق الترقيات الناقصة، ويحط الأدوار والمستخدم
    الافتراضي لو القاعدة جديدة."""
    migrate()
    from app import auth
    try:
        auth.seed_defaults()
    except psycopg2.errors.UniqueViolation:
        pass  # جهاز تاني سبقنا في التهيئة
    try:
        auth.migrate_permissions()
    except psycopg2.errors.UniqueViolation:
        pass
    auth.flag_default_admin_password()
