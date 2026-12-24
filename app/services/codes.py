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


def quick_customer(name, phone="", code=None, screen="sales_invoice"):
    """عميل من جوه مستند (فاتورة بيع أو مرتجع عميل): الاسم والكود بس.

    • الاسم موجود قبل كده → بيرجّع كود العميل ده (مش بيعمل عميل تاني بنفس الاسم).
    • الاسم جديد → بيتسجل بالاسم، وبالكود اللي اتكتب لو فيه، وإلا كود جديد.
    • الكود اللي اتكتب مستخدم قبل كده → بيترفض برسالة، مش بيتخمّن.
    الباقي (التليفون وحد الائتمان) بيتعدل بعدين من شاشة العملاء.

    الصلاحية المطلوبة صلاحية إضافة المستند نفسه — مش صلاحية شاشة العملاء.
    """
    perm.require(screen, "add")
    name = (name or "").strip()
    if not name:
        raise ValidationError("اكتب اسم العميل.")
    phone = (phone or "").strip()
    code_val = None
    if code is not None and str(code).strip() != "":
        text = str(code).strip()
        if not text.isdigit():
            raise ValidationError("كود العميل لازم يكون رقم.")
        code_val = int(text)
        if code_val <= 0:
            raise ValidationError("كود العميل لازم يكون رقم أكبر من صفر.")

    with db.transaction() as cur:
        cur.execute("SELECT id FROM customers WHERE name = %s", (name,))
        row = cur.fetchone()
        if row:
            return row["id"]
        if code_val is not None:
            cur.execute("SELECT id, name FROM customers WHERE id = %s", (code_val,))
            taken = cur.fetchone()
            if taken:
                raise BusinessError(
                    f"الكود {code_val} مستخدم قبل كده للعميل «{taken['name']}». "
                    "سيب خانة الكود فاضية والبرنامج هيديله كود جديد، أو اكتب كود تاني.")
            cur.execute(
                "INSERT INTO customers (id, name, phone) VALUES (%s,%s,%s) "
                "ON CONFLICT DO NOTHING RETURNING id", (code_val, name, phone))
        else:
            cur.execute(
                "INSERT INTO customers (name, phone) VALUES (%s,%s) "
                "ON CONFLICT (name) DO NOTHING RETURNING id", (name, phone))
        got = cur.fetchone()
        if got is None:
            cur.execute("SELECT id FROM customers WHERE name = %s", (name,))
            row = cur.fetchone()
            if row is None:
                raise BusinessError("تعذر تسجيل العميل — جرّب تاني.")
            return row["id"]
        new_id = got["id"]
        if code_val is not None:
            # السيريال يتظبط على أكبر كود موجود علشان الأكواد الجديدة ماتتصادمش
            cur.execute("SELECT setval(pg_get_serial_sequence('customers','id'), "
                        "(SELECT MAX(id) FROM customers))")
        audit.record(cur, "create", "customers", new_id, name,
                     "إضافة سريعة من مستند" + (f" — كود {code_val}" if code_val else ""))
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
