import configparser
import os
import sys
from contextlib import contextmanager

import psycopg2
from psycopg2.extras import RealDictCursor

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_conn = None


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
    return dict(
        host=s.get("host", "localhost"),
        port=int(s.get("port", 5432)),
        dbname=s.get("name", "fabric"),
        user=s.get("user", "fabric_user"),
        password=s.get("password", ""),
    )


def conn():
    global _conn
    if _conn is None or _conn.closed:
        _conn = psycopg2.connect(connect_timeout=5, **_cfg())
    return _conn


def reset():
    global _conn
    try:
        if _conn is not None:
            _conn.close()
    except Exception:
        pass
    _conn = None


def query(sql, params=None):
    """ينفذ استعلام ويرجع صفوف كـ dict. يعيد الاتصال مرة لو السيرفر قطع."""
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
        except Exception:
            if c is not None:
                c.rollback()
            raise


@contextmanager
def transaction():
    """لعمليات متعددة الخطوات (فواتير، استلام): يا كلها تتحفظ يا ولا حاجة."""
    c = conn()
    try:
        with c.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
        c.commit()
    except Exception:
        c.rollback()
        raise


def init_schema():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")
    with open(path, encoding="utf-8") as f:
        query(f.read())
    from app import auth
    try:
        auth.seed_defaults()
    except psycopg2.errors.UniqueViolation:
        pass  # جهاز تاني سبقنا في التهيئة
    try:
        auth.migrate_permissions()
    except psycopg2.errors.UniqueViolation:
        pass
