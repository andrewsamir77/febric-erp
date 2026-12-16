"""المستخدمون والأدوار والصلاحيات."""

from app import db


def roles():
    return db.query("SELECT id, name, is_admin, see_prices FROM roles ORDER BY id")


def users():
    return db.query(
        "SELECT u.id, u.username, u.full_name, u.role_id, u.active, r.name AS role_name "
        "FROM users u JOIN roles r ON r.id = u.role_id ORDER BY u.id")


def get_user(user_id):
    rows = db.query("SELECT * FROM users WHERE id = %s", (user_id,))
    return rows[0] if rows else None


def insert_user(cur, username, full_name, password_hash, role_id, active=True):
    cur.execute(
        "INSERT INTO users(username, full_name, password_hash, role_id, active) "
        "VALUES (%s,%s,%s,%s,%s) RETURNING id",
        (username, full_name, password_hash, role_id, active))
    return cur.fetchone()["id"]


def update_user(cur, user_id, username, full_name, role_id, active):
    cur.execute("UPDATE users SET username=%s, full_name=%s, role_id=%s, active=%s "
                "WHERE id=%s", (username, full_name, role_id, active, user_id))


def set_password(cur, user_id, password_hash):
    cur.execute("UPDATE users SET password_hash=%s WHERE id=%s", (password_hash, user_id))


def permissions(role_id):
    return db.query("SELECT screen_key, can_view, can_edit FROM role_permissions "
                    "WHERE role_id = %s", (role_id,))


def set_permission(cur, role_id, screen_key, can_view, can_edit):
    cur.execute(
        "INSERT INTO role_permissions(role_id, screen_key, can_view, can_edit) "
        "VALUES (%s,%s,%s,%s) ON CONFLICT (role_id, screen_key) DO UPDATE "
        "SET can_view = EXCLUDED.can_view, can_edit = EXCLUDED.can_edit",
        (role_id, screen_key, can_view, can_edit))


def insert_role(cur, name):
    cur.execute("INSERT INTO roles(name) VALUES (%s) RETURNING id", (name,))
    return cur.fetchone()["id"]


def rename_role(cur, role_id, name):
    cur.execute("UPDATE roles SET name=%s WHERE id=%s", (name, role_id))


def user_count():
    return db.query("SELECT count(*) AS c FROM users")[0]["c"]
