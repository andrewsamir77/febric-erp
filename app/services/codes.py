"""الأكواد (شاشات 1 إلى 7): عرض وإضافة وتعديل وإيقاف."""

from app import db
from app.errors import BusinessError, ValidationError
from app.repos import codes as repo
from app.services import audit, perm

LABELS = {
    "products": "الصنف",
    "colors": "اللون",
    "suppliers": "المورد",
    "customers": "العميل",
    "warehouses": "المخزن",
    "dyehouses": "المصبغة",
    "branches": "الفرع",
    "sales_reps": "المندوب",
    "treasuries": "الخزينة",
    "expense_types": "نوع المصروف",
    "partners": "الشريك",
}


def rows(key, active_only=False):
    return repo.list_rows(key, active_only)


def active(key):
    return repo.list_active(key)


CODE_SCREEN = {"products": "products_colors", "colors": "products_colors"}


def screen_of(key):
    return CODE_SCREEN.get(key, key)


def save(key, row_id, values):
    """إضافة أو تعديل كود، مع منع تكرار الاسم."""
    perm.require(screen_of(key), "edit" if row_id else "add")
    name = (values.get("name") or "").strip()
    if not name:
        raise ValidationError(f"اكتب اسم {LABELS.get(key, 'السجل')}.")
    if repo.name_exists(key, name, exclude_id=row_id):
        raise BusinessError(f"الاسم «{name}» موجود قبل كده.")
    values = dict(values)
    values["name"] = name
    with db.transaction() as cur:
        if row_id:
            repo.update(cur, key, row_id, values)
            audit.record(cur, "edit", key, row_id, name, "تعديل بيانات")
            new_id = row_id
        else:
            new_id = repo.insert(cur, key, values)
            audit.record(cur, "create", key, new_id, name, "إضافة")
    return new_id


def toggle(key, row_id):
    perm.require(screen_of(key), "edit")
    with db.transaction() as cur:
        repo.toggle(cur, key, row_id)
        audit.record(cur, "edit", key, row_id, "", "إيقاف/تفعيل")


def count(key):
    return repo.count(key)
