"""الأكواد (منتجات، ألوان، موردين، عملاء، مخازن، مصابغ، فروع، مناديب)."""

from psycopg2 import sql

from app import db
from app.errors import NotFound

# اسم الجدول المسموح لكل شاشة أكواد
CODE_TABLES = {
    "products": ("products", ["name", "min_kilos"]),
    "colors": ("colors", ["name"]),
    "suppliers": ("suppliers", ["name", "phone"]),
    "customers": ("customers", ["name", "phone", "credit_limit"]),
    "warehouses": ("warehouses", ["name", "address"]),
    "dyehouses": ("dyehouses", ["name", "address", "dye_basis"]),
    "branches": ("branches", ["name"]),
    "sales_reps": ("sales_reps", ["name", "phone"]),
    "treasuries": ("treasuries", ["name", "kind"]),
    "expense_types": ("expense_types", ["name"]),
    "partners": ("partners", ["name"]),
}


# أعمدة رقمية: الفاضي بيتخزن NULL مش نص فاضي
NUMERIC_COLS = {"min_kilos", "credit_limit"}

# أعمدة ليها قيمة افتراضية لو اتسابت فاضية
DEFAULTS = {"dye_basis": "ready"}


def _clean(cols, values):
    out = []
    for c in cols:
        v = values.get(c, "")
        if c in NUMERIC_COLS and (v is None or str(v).strip() == ""):
            out.append(None)
        elif c in DEFAULTS and (v is None or str(v).strip() == ""):
            out.append(DEFAULTS[c])
        else:
            out.append("" if v is None else v)
    return tuple(out)


def _table(key):
    if key not in CODE_TABLES:
        raise NotFound("الشاشة المطلوبة مش موجودة.")
    return CODE_TABLES[key]


def list_rows(key, active_only=False):
    table, cols = _table(key)
    query = sql.SQL("SELECT * FROM {} {} ORDER BY id").format(
        sql.Identifier(table), sql.SQL("WHERE active" if active_only else ""))
    return db.query(query)


def list_active(key):
    table, cols = _table(key)
    return db.query(sql.SQL("SELECT id, name FROM {} WHERE active ORDER BY name")
                    .format(sql.Identifier(table)))


def get(key, row_id):
    table, cols = _table(key)
    rows = db.query(sql.SQL("SELECT * FROM {} WHERE id = %s")
                    .format(sql.Identifier(table)), (row_id,))
    return rows[0] if rows else None


def insert(cur, key, values):
    table, cols = _table(key)
    cur.execute(
        sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING id").format(
            sql.Identifier(table),
            sql.SQL(", ").join(sql.Identifier(c) for c in cols),
            sql.SQL(", ").join(sql.Placeholder() for _ in cols)),
        _clean(cols, values))
    return cur.fetchone()["id"]


def update(cur, key, row_id, values):
    table, cols = _table(key)
    cur.execute(
        sql.SQL("UPDATE {} SET {} WHERE id = %s").format(
            sql.Identifier(table),
            sql.SQL(", ").join(sql.SQL("{} = {}").format(sql.Identifier(c),
                                                         sql.Placeholder()) for c in cols)),
        _clean(cols, values) + (row_id,))


def toggle(cur, key, row_id):
    table, cols = _table(key)
    cur.execute(sql.SQL("UPDATE {} SET active = NOT active WHERE id = %s")
                .format(sql.Identifier(table)), (row_id,))


def name_exists(key, name, exclude_id=None):
    table, cols = _table(key)
    rows = db.query(sql.SQL("SELECT id FROM {} WHERE name = %s")
                    .format(sql.Identifier(table)), (name,))
    return any(r["id"] != exclude_id for r in rows)


def count(key):
    table, cols = _table(key)
    return db.query(sql.SQL("SELECT count(*) AS c FROM {}")
                    .format(sql.Identifier(table)))[0]["c"]


def colors():
    return db.query("SELECT id, name FROM colors WHERE active ORDER BY name")


def products():
    return db.query("SELECT id, name FROM products WHERE active ORDER BY name")


def suppliers():
    return db.query("SELECT id, name FROM suppliers ORDER BY name")


def customers():
    return db.query("SELECT id, name FROM customers ORDER BY name")


def warehouses():
    return db.query("SELECT id, name FROM warehouses ORDER BY name")


def dyehouses():
    return db.query("SELECT id, name FROM dyehouses ORDER BY name")


def reps():
    return db.query("SELECT id, name FROM sales_reps ORDER BY name")
