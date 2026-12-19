import hashlib
import hmac
import os

from app import db
from app.screens import SCREENS as _SCREEN_DEFS

# كل شاشات البرنامج (الشاشات اللي لسه ما اتبنتش متسجلة من دلوقتي علشان الصلاحيات)
# القايمة نفسها في app/screens.py علشان البرنامج وشاشة الصلاحيات ما يختلفوش.
SCREENS = [
    (s.key, f"{s.number}. {s.title}" if s.number else s.title)
    for s in _SCREEN_DEFS
]


def hash_password(pw, iterations=200_000):
    salt = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, iterations)
    return f"pbkdf2${iterations}${salt.hex()}${h.hex()}"


def verify_password(pw, stored):
    try:
        _, it, salt, h = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(calc.hex(), h)
    except Exception:
        return False


class Session:
    def __init__(self, user, perms):
        self.user_id = user["id"]
        self.username = user["username"]
        self.email = user.get("email") or ""
        self.full_name = user["full_name"]
        self.role_name = user["role_name"]
        self.is_admin = user["is_admin"]
        self._see_prices = user["see_prices"]
        self.must_change_password = bool(user.get("must_change_password"))
        self.perms = perms

    @property
    def see_prices(self):
        return self.is_admin or self._see_prices

    # الإجراءات الأربعة اللي ممكن تتعمل على أي شاشة
    ACTIONS = ("inquire", "add", "edit", "cancel")

    def can(self, key, action="inquire"):
        """الصلاحية على إجراء معين في شاشة معينة. المدير بيعمل كل حاجة."""
        if self.is_admin:
            return True
        p = self.perms.get(key)
        if not p:
            return False
        return bool(p.get(action))

    def can_view(self, key):
        """يقدر يفتح الشاشة (عرض/استفسار)."""
        return self.can(key, "inquire")

    def can_edit(self, key):
        """أي أمر بيكتب: إضافة أو تعديل أو إلغاء."""
        return (self.can(key, "add") or self.can(key, "edit")
                or self.can(key, "cancel"))


def login(identity, password):
    """الدخول بالإيميل أو باسم المستخدم (الاسم لسه شغال للمستخدمين القدام)."""
    identity = (identity or "").strip()
    rows = db.query(
        "SELECT u.id, u.username, u.full_name, u.password_hash, u.active, "
        "u.email, u.must_change_password, "
        "r.id AS role_id, r.name AS role_name, r.is_admin, r.see_prices "
        "FROM users u JOIN roles r ON r.id = u.role_id "
        "WHERE lower(u.email) = lower(%s) OR u.username = %s",
        (identity, identity),
    )
    if not rows:
        return None
    u = rows[0]
    if not u["active"] or not verify_password(password, u["password_hash"]):
        return None
    perms = {
        r["screen_key"]: {
            "inquire": r["can_inquire"] or r["can_view"],
            "add": r["can_add"],
            "edit": r["can_edit"],
            "cancel": r["can_cancel"],
        }
        for r in db.query(
            "SELECT screen_key, can_view, can_inquire, can_add, can_edit, can_cancel "
            "FROM role_permissions WHERE role_id = %s",
            (u["role_id"],),
        )
    }
    db.query("UPDATE users SET last_login_at = now() WHERE id = %s", (u["id"],))
    return Session(u, perms)


def change_password(user_id, old_password, new_password, confirm=None):
    """تغيير كلمة المرور بعد التحقق من القديمة."""
    from app.errors import BusinessError
    if confirm is not None and new_password != confirm:
        raise BusinessError("كلمتا المرور الجديدتين مش زي بعض")
    if len(new_password or "") < 6:
        raise BusinessError("كلمة المرور لازم 6 حروف أو أرقام على الأقل")
    if new_password == old_password:
        raise BusinessError("كلمة المرور الجديدة لازم تختلف عن القديمة")
    rows = db.query("SELECT password_hash FROM users WHERE id = %s", (user_id,))
    if not rows or not verify_password(old_password, rows[0]["password_hash"]):
        raise BusinessError("كلمة المرور الحالية غلط")
    with db.transaction() as cur:
        cur.execute(
            "UPDATE users SET password_hash = %s, must_change_password = FALSE WHERE id = %s",
            (hash_password(new_password), user_id))
        from app.services import audit
        audit.record(cur, "edit", "users", entity_id=user_id,
                     details="تغيير كلمة المرور")
    return True


def flag_default_admin_password():
    """لو admin لسه على كلمة المرور الافتراضية، لازم يغيّرها أول دخول."""
    rows = db.query(
        "SELECT id, password_hash FROM users WHERE username = 'admin' AND active")
    if not rows:
        return False
    if verify_password("admin", rows[0]["password_hash"]):
        db.query("UPDATE users SET must_change_password = TRUE WHERE id = %s",
                 (rows[0]["id"],))
        return True
    return False


def seed_defaults():
    """أدوار افتراضية + مستخدم admin / admin (غيّر كلمة المرور بعد أول دخول)."""
    if db.query("SELECT 1 FROM roles LIMIT 1"):
        return
    keys = [k for k, _ in SCREENS if k != "users_admin"]
    codes = keys[:7]

    def add_role(name, admin=False, prices=False, view=(), edit=()):
        rid = db.query(
            "INSERT INTO roles(name, is_admin, see_prices) VALUES (%s,%s,%s) RETURNING id",
            (name, admin, prices),
        )[0]["id"]
        for k in set(view) | set(edit):
            db.query(
                "INSERT INTO role_permissions(role_id, screen_key, can_view, can_inquire,"
                " can_add, can_edit, can_cancel) VALUES (%s,%s,TRUE,TRUE,%s,%s,%s)",
                (rid, k, k in edit, k in edit, k in edit),
            )
        return rid

    admin = add_role("مدير", admin=True, prices=True)
    add_role("محاسب", prices=True, view=keys, edit=keys)
    add_role("أمين مخزن", view=codes + ["po_ready", "po_raw", "dye_receipt", "lot_card"],
             edit=["po_ready", "dye_receipt"])
    add_role("مبيعات", prices=True,
             view=["products_colors", "customers", "sales_reps", "sales_invoice",
                   "lot_card"],
             edit=["sales_invoice"])
    db.query(
        "INSERT INTO users(username, full_name, password_hash, role_id) VALUES (%s,%s,%s,%s)",
        ("admin", "المدير", hash_password("admin"), admin),
    )


# صلاحيات الشاشات الجديدة (12 إلى 16) بتتضاف مرة واحدة بس للأدوار الافتراضية،
# وبعد كده تقدر تعدلها من شاشة الأدوار والصلاحيات عادي.
PHASE3_KEYS = ["ret_supplier_raw", "ret_supplier_ready", "ret_customer",
               "transfer_wh", "transfer_dye"]


def migrate_permissions():
    if not db.query("SELECT 1 FROM app_meta WHERE key = 'perm_pricing2' LIMIT 1"):
        _migrate_pricing()
        db.query("INSERT INTO app_meta(key, value) VALUES ('perm_pricing2', '1') "
                 "ON CONFLICT DO NOTHING")
    if not db.query("SELECT 1 FROM app_meta WHERE key = 'perm_phase3' LIMIT 1"):
        _migrate_phase3()
    if not db.query("SELECT 1 FROM app_meta WHERE key = 'perm_lot_card' LIMIT 1"):
        _migrate_lot_card()
    if not db.query("SELECT 1 FROM app_meta WHERE key = 'perm_samples' LIMIT 1"):
        _migrate_samples()
    if not db.query("SELECT 1 FROM app_meta WHERE key = 'perm_cash' LIMIT 1"):
        _migrate_cash()
    if not db.query("SELECT 1 FROM app_meta WHERE key = 'perm_opening' LIMIT 1"):
        _migrate_opening()
    if not db.query("SELECT 1 FROM app_meta WHERE key = 'perm_financials' LIMIT 1"):
        _migrate_financials()
    if not db.query("SELECT 1 FROM app_meta WHERE key = 'perm_yarn' LIMIT 1"):
        _migrate_yarn()
    if not db.query("SELECT 1 FROM app_meta WHERE key = 'perm_mfg' LIMIT 1"):
        _migrate_mfg()
    if not db.query("SELECT 1 FROM app_meta WHERE key = 'perm_plan' LIMIT 1"):
        _migrate_plan()
    if not db.query("SELECT 1 FROM app_meta WHERE key = 'perm_shaping' LIMIT 1"):
        _migrate_shaping()
    if not db.query("SELECT 1 FROM app_meta WHERE key = 'perm_adjustment' LIMIT 1"):
        _migrate_adjustment()
    if not db.query("SELECT 1 FROM app_meta WHERE key = 'perm_revaluation' LIMIT 1"):
        _migrate_revaluation()
    if not db.query("SELECT 1 FROM app_meta WHERE key = 'perm_currency' LIMIT 1"):
        _migrate_currency()
    if not db.query("SELECT 1 FROM app_meta WHERE key = 'perm_small_ops' LIMIT 1"):
        _migrate_small_ops()


PRICING_SCREENS = ("pricing_raw", "pricing_ready", "pricing_dye")


def _migrate_pricing():
    """شاشات التسعير التلاتة: كل دور بيشوف الأسعار بياخدها مرة واحدة (المحاسبة)."""
    for r in db.query("SELECT id, is_admin, see_prices FROM roles"):
        if r["is_admin"] or not r["see_prices"]:
            continue
        for key in PRICING_SCREENS:
            db.query(
                "INSERT INTO role_permissions(role_id, screen_key, can_view, can_inquire,"
                " can_add, can_edit, can_cancel) VALUES (%s,%s,TRUE,TRUE,TRUE,FALSE,FALSE)"
                " ON CONFLICT (role_id, screen_key) DO NOTHING", (r["id"], key))
    db.query("INSERT INTO app_meta(key, value) VALUES ('perm_pricing', '1') "
             "ON CONFLICT DO NOTHING")


def _migrate_phase3():
    grants = {
        "محاسب": {k: (True, True) for k in PHASE3_KEYS},
        "أمين مخزن": {"ret_supplier_raw": (True, True), "ret_supplier_ready": (True, True),
                      "transfer_wh": (True, True), "transfer_dye": (True, True),
                      "ret_customer": (True, False)},
        "مبيعات": {"ret_customer": (True, True)},
    }
    for role_name, perms in grants.items():
        rows = db.query("SELECT id, is_admin FROM roles WHERE name = %s", (role_name,))
        if not rows or rows[0]["is_admin"]:
            continue
        rid = rows[0]["id"]
        for key, (view, edit) in perms.items():
            db.query(
                "INSERT INTO role_permissions(role_id, screen_key, can_view, can_edit) "
                "VALUES (%s,%s,%s,%s) ON CONFLICT (role_id, screen_key) DO NOTHING",
                (rid, key, view, edit))
    db.query("INSERT INTO app_meta(key, value) VALUES ('perm_phase3', '1') "
             "ON CONFLICT DO NOTHING")


def _migrate_yarn():
    """مخزن الخيوط: أمين المخزن بيسجل الوارد والصرف، والمحاسبة بتسعّر وتشوف القيمة."""
    grants = {
        "أمين مخزن": {"yarns": "view", "factories": "view",
                      "yarn_purchase": "add", "yarn_issue": "add",
                      "yarn_return": "add", "yarn_balance": "view"},
        "محاسب": {"yarns": "add", "factories": "add", "yarn_purchase": "add",
                  "yarn_issue": "add", "yarn_return": "add", "yarn_balance": "view",
                  "yarn_pricing": "add"},
    }
    for role_name, perms in grants.items():
        rows = db.query("SELECT id, is_admin FROM roles WHERE name = %s", (role_name,))
        if not rows or rows[0]["is_admin"]:
            continue
        rid = rows[0]["id"]
        for key, level in perms.items():
            add = level == "add"
            db.query(
                "INSERT INTO role_permissions(role_id, screen_key, can_view, can_inquire,"
                " can_add, can_edit, can_cancel) VALUES (%s,%s,TRUE,TRUE,%s,FALSE,FALSE)"
                " ON CONFLICT (role_id, screen_key) DO NOTHING",
                (rid, key, add))
    db.query("INSERT INTO app_meta(key, value) VALUES ('perm_yarn', '1') "
             "ON CONFLICT DO NOTHING")


def _migrate_shaping():
    """التشكيل: أمين المخزن بيرسل ويستلم، والمحاسبة بتسعّر."""
    grants = {
        "أمين مخزن": {"shaping_send": "edit", "shaping_receipt": "add"},
        "محاسب": {"shaping_send": "view", "shaping_receipt": "add",
                  "shaping_pricing": "add"},
    }
    for role_name, perms in grants.items():
        rows = db.query("SELECT id, is_admin FROM roles WHERE name = %s", (role_name,))
        if not rows or rows[0]["is_admin"]:
            continue
        rid = rows[0]["id"]
        for key, level in perms.items():
            db.query(
                "INSERT INTO role_permissions(role_id, screen_key, can_view, can_inquire,"
                " can_add, can_edit, can_cancel) VALUES (%s,%s,TRUE,TRUE,%s,%s,FALSE)"
                " ON CONFLICT (role_id, screen_key) DO NOTHING",
                (rid, key, True, level == "edit"))
    db.query("INSERT INTO app_meta(key, value) VALUES ('perm_shaping', '1') "
             "ON CONFLICT DO NOTHING")


def _migrate_adjustment():
    """تسوية المخزون: أمين المخزن بيعملها، والمحاسبة بتشوفها وتعملها كمان."""
    grants = {"أمين مخزن": "add", "محاسب": "add"}
    for role_name, level in grants.items():
        rows = db.query("SELECT id, is_admin FROM roles WHERE name = %s", (role_name,))
        if not rows or rows[0]["is_admin"]:
            continue
        rid = rows[0]["id"]
        db.query(
            "INSERT INTO role_permissions(role_id, screen_key, can_view, can_inquire,"
            " can_add, can_edit, can_cancel) VALUES (%s,%s,TRUE,TRUE,%s,%s,FALSE)"
            " ON CONFLICT (role_id, screen_key) DO NOTHING",
            (rid, "stock_adjustment", True, level == "edit"))
    db.query("INSERT INTO app_meta(key, value) VALUES ('perm_adjustment', '1') "
             "ON CONFLICT DO NOTHING")


def _migrate_revaluation():
    """إعادة التقييم للمحاسبة بس (بتحتاج صلاحية الأسعار كمان)."""
    rows = db.query("SELECT id, is_admin FROM roles WHERE name = 'محاسب'")
    if rows and not rows[0]["is_admin"]:
        db.query(
            "INSERT INTO role_permissions(role_id, screen_key, can_view, can_inquire,"
            " can_add, can_edit, can_cancel) VALUES (%s,%s,TRUE,TRUE,TRUE,TRUE,FALSE)"
            " ON CONFLICT (role_id, screen_key) DO NOTHING",
            (rows[0]["id"], "stock_revaluation"))
    db.query("INSERT INTO app_meta(key, value) VALUES ('perm_revaluation', '1') "
             "ON CONFLICT DO NOTHING")


def _migrate_currency():
    """العملات وأسعار الصرف للمحاسبة، والبيع والمرتجع بالعملة للمبيعات."""
    grants = {
        "محاسب": {"currencies": "edit", "currency_sale": "view",
                  "currency_return": "view"},
        "مبيعات": {"currency_sale": "add", "currency_return": "add"},
    }
    for role_name, perms in grants.items():
        rows = db.query("SELECT id, is_admin FROM roles WHERE name = %s", (role_name,))
        if not rows or rows[0]["is_admin"]:
            continue
        rid = rows[0]["id"]
        for key, level in perms.items():
            db.query(
                "INSERT INTO role_permissions(role_id, screen_key, can_view, can_inquire,"
                " can_add, can_edit, can_cancel) VALUES (%s,%s,TRUE,TRUE,%s,%s,FALSE)"
                " ON CONFLICT (role_id, screen_key) DO NOTHING",
                (rid, key, True, level == "edit"))
    db.query("INSERT INTO app_meta(key, value) VALUES ('perm_currency', '1') "
             "ON CONFLICT DO NOTHING")


def _migrate_small_ops():
    """تحديث الإضافات للمحاسبة، وتحديث بيانات اللوط لأمين المخزن."""
    grants = {"محاسب": {"dye_update": "add"},
              "أمين مخزن": {"lot_edit": "edit", "dye_update": "view"}}
    for role_name, perms in grants.items():
        rows = db.query("SELECT id, is_admin FROM roles WHERE name = %s", (role_name,))
        if not rows or rows[0]["is_admin"]:
            continue
        rid = rows[0]["id"]
        for key, level in perms.items():
            db.query(
                "INSERT INTO role_permissions(role_id, screen_key, can_view, can_inquire,"
                " can_add, can_edit, can_cancel) VALUES (%s,%s,TRUE,TRUE,%s,%s,FALSE)"
                " ON CONFLICT (role_id, screen_key) DO NOTHING",
                (rid, key, True, level == "edit"))
    db.query("INSERT INTO app_meta(key, value) VALUES ('perm_small_ops', '1') "
             "ON CONFLICT DO NOTHING")


def _migrate_plan():
    """التخطيط: المبيعات بتكتب الأوامر، والمحاسبة وأمين المخزن بيشوفوها."""
    grants = {"مبيعات": "edit", "محاسب": "view", "أمين مخزن": "view"}
    for role_name, level in grants.items():
        rows = db.query("SELECT id, is_admin FROM roles WHERE name = %s", (role_name,))
        if not rows or rows[0]["is_admin"]:
            continue
        db.query(
            "INSERT INTO role_permissions(role_id, screen_key, can_view, can_inquire,"
            " can_add, can_edit, can_cancel) VALUES (%s,'plan_orders',TRUE,TRUE,%s,%s,"
            "FALSE) ON CONFLICT (role_id, screen_key) DO NOTHING",
            (rows[0]["id"], level == "edit", level == "edit"))
    db.query("INSERT INTO app_meta(key, value) VALUES ('perm_plan', '1') "
             "ON CONFLICT DO NOTHING")


def _migrate_mfg():
    """التصنيع: أمين المخزن بيسجل الأوامر والاستلام والمرتجع، والمحاسبة بتسعّر."""
    grants = {
        "أمين مخزن": {"mfg_order": "edit", "mfg_receipt": "add",
                      "mfg_return": "add"},
        "محاسب": {"mfg_order": "edit", "mfg_receipt": "add", "mfg_return": "add",
                  "mfg_pricing": "add"},
    }
    for role_name, perms in grants.items():
        rows = db.query("SELECT id, is_admin FROM roles WHERE name = %s", (role_name,))
        if not rows or rows[0]["is_admin"]:
            continue
        rid = rows[0]["id"]
        for key, level in perms.items():
            db.query(
                "INSERT INTO role_permissions(role_id, screen_key, can_view, can_inquire,"
                " can_add, can_edit, can_cancel) VALUES (%s,%s,TRUE,TRUE,%s,%s,FALSE)"
                " ON CONFLICT (role_id, screen_key) DO NOTHING",
                (rid, key, True, level == "edit"))
    db.query("INSERT INTO app_meta(key, value) VALUES ('perm_mfg', '1') "
             "ON CONFLICT DO NOTHING")


def _migrate_financials():
    """القوائم المالية: المحاسب بس (صلاحية التقارير المالية)."""
    rows = db.query("SELECT id, is_admin FROM roles WHERE name = 'محاسب'")
    if rows and not rows[0]["is_admin"]:
        db.query(
            "INSERT INTO role_permissions(role_id, screen_key, can_view, can_inquire,"
            " can_add, can_edit, can_cancel) VALUES (%s,'financials',TRUE,TRUE,FALSE,FALSE,FALSE)"
            " ON CONFLICT (role_id, screen_key) DO NOTHING", (rows[0]["id"],))
    db.query("INSERT INTO app_meta(key, value) VALUES ('perm_financials', '1') "
             "ON CONFLICT DO NOTHING")


def _migrate_opening():
    """الأرصدة الافتتاحية والاستيراد: المحاسب بيدخل، والمدير بس بيستورد ويعدّل."""
    for role_name in ("محاسب",):
        rows = db.query("SELECT id, is_admin FROM roles WHERE name = %s", (role_name,))
        if not rows or rows[0]["is_admin"]:
            continue
        for key in ("opening", "import"):
            db.query(
                "INSERT INTO role_permissions(role_id, screen_key, can_view, can_inquire,"
                " can_add, can_edit, can_cancel) VALUES (%s,%s,TRUE,TRUE,TRUE,FALSE,FALSE)"
                " ON CONFLICT (role_id, screen_key) DO NOTHING", (rows[0]["id"], key))
    db.query("INSERT INTO app_meta(key, value) VALUES ('perm_opening', '1') "
             "ON CONFLICT DO NOTHING")


def _migrate_cash():
    """السندات والمصروفات وسحب الشركاء والشيكات: المحاسب كله، وأمين المخزن الشيكات."""
    keys = ["receipts", "payments", "expenses", "partner_withdrawals", "cheques"]
    grants = {"محاسب": {k: True for k in keys},
              "أمين مخزن": {"cheques": True},
              "مبيعات": {"receipts": True}}
    for role_name, perms in grants.items():
        rows = db.query("SELECT id, is_admin FROM roles WHERE name = %s", (role_name,))
        if not rows or rows[0]["is_admin"]:
            continue
        for key in perms:
            db.query(
                "INSERT INTO role_permissions(role_id, screen_key, can_view, can_inquire,"
                " can_add, can_edit, can_cancel) VALUES (%s,%s,TRUE,TRUE,TRUE,TRUE,FALSE)"
                " ON CONFLICT (role_id, screen_key) DO NOTHING", (rows[0]["id"], key))
    db.query("INSERT INTO app_meta(key, value) VALUES ('perm_cash', '1') "
             "ON CONFLICT DO NOTHING")


def _migrate_samples():
    """العينات: المبيعات بتطلع عينات، وأمين المخزن بيشوفها، والمحاسب كمان."""
    for role_name in ("مبيعات", "أمين مخزن", "محاسب"):
        rows = db.query("SELECT id, is_admin FROM roles WHERE name = %s", (role_name,))
        if not rows or rows[0]["is_admin"]:
            continue
        db.query(
            "INSERT INTO role_permissions(role_id, screen_key, can_view, can_inquire,"
            " can_add, can_edit, can_cancel) VALUES (%s,'samples',TRUE,TRUE,TRUE,FALSE,FALSE)"
            " ON CONFLICT (role_id, screen_key) DO NOTHING", (rows[0]["id"],))
    db.query("INSERT INTO app_meta(key, value) VALUES ('perm_samples', '1') "
             "ON CONFLICT DO NOTHING")


def _migrate_lot_card():
    """كارت اللوط: عرض لكل الأدوار مرة واحدة (شاشة عرض بس، مفيش تعديل)."""
    for r in db.query("SELECT id, is_admin FROM roles"):
        if r["is_admin"]:
            continue
        db.query(
            "INSERT INTO role_permissions(role_id, screen_key, can_view, can_edit) "
            "VALUES (%s,'lot_card',TRUE,FALSE) ON CONFLICT (role_id, screen_key) DO NOTHING",
            (r["id"],))
    db.query("INSERT INTO app_meta(key, value) VALUES ('perm_lot_card', '1') "
             "ON CONFLICT DO NOTHING")
