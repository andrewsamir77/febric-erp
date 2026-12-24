"""الأكواد (شاشات 1 إلى 7): عرض وإضافة وتعديل وإيقاف."""

from decimal import Decimal, InvalidOperation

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
    values = _check_extra(key, values)
    with db.transaction() as cur:
        if row_id:
            repo.update(cur, key, row_id, values)
            audit.record(cur, "edit", key, row_id, name, "تعديل بيانات")
            new_id = row_id
        else:
            new_id = repo.insert(cur, key, values)
            audit.record(cur, "create", key, new_id, name, "إضافة")
    return new_id


def quick_customer(name, phone="", screen="sales_invoice"):
    """عميل جديد من داخل فاتورة البيع: اسم وتليفون بس، والباقي يتعدل بعدين
    من شاشة العملاء.

    الصلاحية المطلوبة هي صلاحية إضافة الفاتورة نفسها — الموظف اللي بيكتب
    الفاتورة مش لازم يكون معاه صلاحية شاشة العملاء.
    """
    perm.require(screen, "add")
    name = (name or "").strip()
    if not name:
        raise ValidationError("اكتب اسم العميل.")
    if repo.name_exists("customers", name):
        raise BusinessError(f"العميل «{name}» موجود قبل كده — اختاره من القايمة.")
    with db.transaction() as cur:
        new_id = repo.insert(cur, "customers", {"name": name,
                                                "phone": (phone or "").strip(),
                                                "credit_limit": None})
        audit.record(cur, "create", "customers", new_id, name,
                     "إضافة سريعة من فاتورة البيع")
    return new_id


# حقول اختيارية بتزيد على الأكواد: الحد الأدنى للصنف، وحد الائتمان


def _num(value, label):
    """رقم اختياري: الفاضي = مفيش حد، والسالب والنص بيترفضوا. الأرقام الهندية مقبولة."""
    text = ("" if value is None else str(value)).strip()
    if text == "":
        return None
    for src, dst in (("٠", "0"), ("١", "1"), ("٢", "2"), ("٣", "3"), ("٤", "4"),
                     ("٥", "5"), ("٦", "6"), ("٧", "7"), ("٨", "8"), ("٩", "9")):
        text = text.replace(src, dst)
    text = text.replace(",", "").replace("٬", "").replace("٫", ".")
    try:
        number = Decimal(text)
    except (InvalidOperation, ValueError):
        raise ValidationError(f"{label} لازم يكون رقم.")
    if number < 0:
        raise ValidationError(f"{label} مش ممكن يكون سالب.")
    return number


def _check_extra(key, values):
    if key == "products":
        values["min_kilos"] = _num(values.get("min_kilos"), "الحد الأدنى بالكيلو")
    if key == "customers":
        values["credit_limit"] = _num(values.get("credit_limit"), "حد الائتمان")
    return values


def toggle(key, row_id):
    perm.require(screen_of(key), "edit")
    with db.transaction() as cur:
        repo.toggle(cur, key, row_id)
        audit.record(cur, "edit", key, row_id, "", "إيقاف/تفعيل")


def count(key):
    return repo.count(key)
