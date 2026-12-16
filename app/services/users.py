"""المستخدمون والأدوار والصلاحيات (شاشة الإدارة)."""

from app import auth, db
from app.errors import BusinessError, ValidationError
from app.repos import users as repo
from app.services import audit


def roles():
    return repo.roles()


def users():
    return repo.users()


def permissions(role_id):
    return repo.permissions(role_id)


def save_user(user_id, username, full_name, role_id, active, password=None):
    username = (username or "").strip()
    if not username:
        raise ValidationError("اكتب اسم المستخدم.")
    if not role_id:
        raise ValidationError("اختار الدور.")
    existing = [u for u in repo.users() if u["username"] == username and u["id"] != user_id]
    if existing:
        raise BusinessError(f"اسم المستخدم «{username}» موجود قبل كده.")
    with db.transaction() as cur:
        if user_id:
            repo.update_user(cur, user_id, username, full_name or "", role_id, bool(active))
            if password:
                repo.set_password(cur, user_id, auth.hash_password(password))
            audit.record(cur, "edit", "users", user_id, username, "تعديل مستخدم")
            return user_id
        new_id = repo.insert_user(cur, username, full_name or "",
                                  auth.hash_password(password or "123456"), role_id,
                                  bool(active))
        audit.record(cur, "create", "users", new_id, username, "إضافة مستخدم")
        return new_id


def save_permission(role_id, screen_key, can_view, can_edit, can_add=None,
                    can_inquire=None, can_cancel=None):
    with db.transaction() as cur:
        repo.set_permission(cur, role_id, screen_key, bool(can_view), bool(can_edit),
                            can_add=can_add, can_inquire=can_inquire,
                            can_cancel=can_cancel)
        audit.record(cur, "permission", "roles", role_id, screen_key,
                     f"عرض={bool(can_view)} تعديل={bool(can_edit)}")


def save_role(role_id, name):
    name = (name or "").strip()
    if not name:
        raise ValidationError("اكتب اسم الدور.")
    with db.transaction() as cur:
        if role_id:
            repo.rename_role(cur, role_id, name)
            audit.record(cur, "permission", "roles", role_id, name, "تغيير اسم دور")
            return role_id
        new_id = repo.insert_role(cur, name)
        audit.record(cur, "permission", "roles", new_id, name, "إضافة دور")
        return new_id


def count():
    return repo.user_count()


def roles_full():
    return repo.roles()


def role(role_id):
    rows = [r for r in repo.roles() if r["id"] == role_id]
    if not rows:
        raise NotFound("الدور مش موجود.")
    return rows[0]


def create_role(name):
    with db.transaction() as cur:
        new_id = repo.insert_role(cur, name)
        audit.record(cur, "permission", "roles", new_id, name, "إضافة دور")
    return new_id


def save_role_full(role_id, name, see_prices, perms):
    """perms: [(screen_key, can_view, can_edit)] أو
    [(screen_key, can_inquire, can_add, can_edit, can_cancel)] —
    بيستبدل صلاحيات الدور."""
    name = (name or "").strip()
    if not name:
        raise ValidationError("اكتب اسم الدور.")
    with db.transaction() as cur:
        cur.execute("UPDATE roles SET name=%s, see_prices=%s WHERE id=%s",
                    (name, bool(see_prices), role_id))
        cur.execute("DELETE FROM role_permissions WHERE role_id=%s", (role_id,))
        for item in perms:
            if len(item) == 5:
                key, inquire, add, edit, cancel = item
                if not (inquire or add or edit or cancel):
                    continue
                repo.set_permission(cur, role_id, key, True, edit, can_add=add,
                                    can_inquire=inquire, can_cancel=cancel)
            else:
                key, view, edit = item
                if view or edit:
                    repo.set_permission(cur, role_id, key, True, bool(edit))
        audit.record(cur, "permission", "roles", role_id, name,
                     f"صلاحيات: {len(perms)} شاشة — يشوف الأسعار={bool(see_prices)}")
