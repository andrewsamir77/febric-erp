"""الاستيراد من Excel (§11): قالب لكل نوع ← معاينة وفحص ← تأكيد في معاملة واحدة.

الاستيراد بيمنع تكرار نفس الملف (بصمة الملف)، وبيرفض الملف كله لو فيه أي خطأ.
"""

import hashlib

from openpyxl import Workbook, load_workbook

from app import db
from app.errors import BusinessError
from app.services import codes as codes_svc
from app.services import opening, perm

# نوع الاستيراد: (القالب بالأعمدة، الشاشة)
TEMPLATES = {
    "products": ["الاسم", "الحد الأدنى (كيلو)"],
    "colors": ["الاسم"],
    "suppliers": ["الاسم", "التليفون"],
    "customers": ["الاسم", "التليفون", "حد الائتمان"],
    "dyehouses": ["الاسم", "العنوان"],
    "warehouses": ["الاسم", "العنوان"],
    "sales_reps": ["الاسم", "التليفون"],
    "treasuries": ["الاسم", "النوع"],
    "opening_customers": ["كود العميل", "المبلغ"],
    "opening_suppliers": ["كود المورد", "المبلغ"],
    "opening_dyehouses": ["كود المصبغة", "المبلغ"],
    "opening_treasuries": ["كود الخزينة", "المبلغ"],
    "opening_partners": ["كود الشريك", "المبلغ"],
}

LABELS = {
    "products": "المنتجات",
    "colors": "الألوان",
    "suppliers": "الموردين",
    "customers": "العملاء",
    "dyehouses": "المصابغ",
    "warehouses": "المخازن",
    "sales_reps": "مناديب البيع",
    "treasuries": "الخزائن",
    "opening_customers": "أرصدة افتتاحية — عملاء",
    "opening_suppliers": "أرصدة افتتاحية — موردين",
    "opening_dyehouses": "أرصدة افتتاحية — مصابغ",
    "opening_treasuries": "أرصدة افتتاحية — خزائن",
    "opening_partners": "أرصدة افتتاحية — شركاء",
}

OPENING_KIND = {
    "opening_customers": "customers",
    "opening_suppliers": "suppliers",
    "opening_dyehouses": "dyehouses",
    "opening_treasuries": "treasuries",
    "opening_partners": "partners",
}

CODE_KEY = {"products": "products", "colors": "colors", "suppliers": "suppliers",
            "customers": "customers", "dyehouses": "dyehouses",
            "warehouses": "warehouses", "sales_reps": "sales_reps",
            "treasuries": "treasuries"}


def template_bytes(kind):
    """قالب Excel بالعربي للتحميل."""
    if kind not in TEMPLATES:
        raise BusinessError("نوع الاستيراد مش معروف.")
    wb = Workbook()
    ws = wb.active
    ws.title = "البيانات"
    ws.sheet_view.rightToLeft = True
    ws.append(TEMPLATES[kind])
    for cell in ws[1]:
        cell.font = cell.font.copy(bold=True)
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 20
    if len(TEMPLATES[kind]) > 2:
        ws.column_dimensions["C"].width = 20
    import io
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _read(path):
    wb = load_workbook(path, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return [], []
    return [str(c or "").strip() for c in rows[0]], rows[1:]


def preview(kind, path):
    """معاينة + فحص: بيرجع السطور والأخطاء (صف برقمه)."""
    if kind not in TEMPLATES:
        raise BusinessError("نوع الاستيراد مش معروف.")
    headers, rows = _read(path)
    expected = TEMPLATES[kind]
    if headers[:len(expected)] != expected:
        raise BusinessError("قالب الملف مش مطابق — نزّل القالب واستخدمه.")
    parsed, errors = [], []
    for i, row in enumerate(rows, 2):
        if all(c in (None, "") for c in row):
            continue
        values = [row[j] if j < len(row) else None for j in range(len(expected))]
        if values[0] in (None, ""):
            errors.append((i, "السطر فاضي في العمود الأول"))
            continue
        parsed.append((i, values))
    return parsed, errors


def import_file(kind, path, doc_date=None, filename=""):
    """تنفيذ الاستيراد في معاملة واحدة، ومنع نفس الملف مرتين."""
    parsed, errors = preview(kind, path)
    if errors:
        raise BusinessError("; ".join(f"سطر {r}: {m}" for r, m in errors[:5]))
    if not parsed:
        raise BusinessError("الملف مفيهوش سطور.")
    perm.require("import", "add")
    with open(path, "rb") as f:
        checksum = hashlib.sha256(f.read()).hexdigest()
    if db.query("SELECT 1 FROM import_log WHERE kind = %s AND checksum = %s",
                (kind, checksum)):
        raise BusinessError("الملف ده اتستورد قبل كده.")
    with db.transaction() as cur:
        if kind in CODE_KEY:
            _import_codes(kind, parsed)
        else:
            _import_opening(kind, parsed, doc_date)
        cur.execute(
            "INSERT INTO import_log(kind, filename, rows, checksum) VALUES (%s,%s,%s,%s)",
            (kind, filename or "", len(parsed), checksum))
    return {"rows": len(parsed)}


def _import_codes(kind, parsed):
    table = CODE_KEY[kind]
    for i, values in parsed:
        data = {}
        labels = TEMPLATES[kind]
        for j, label in enumerate(labels):
            v = values[j]
            if v in (None, ""):
                continue
            if label == "الاسم":
                data["name"] = str(v).strip()
            elif label == "التليفون":
                data["phone"] = str(v).strip()
            elif label == "العنوان":
                data["address"] = str(v).strip()
            elif label == "حد الائتمان":
                data["credit_limit"] = v
            elif label == "الحد الأدنى (كيلو)":
                data["min_kilos"] = v
            elif label == "النوع":
                name = str(v).strip()
                data["kind"] = {"نقدية": "cash", "شيكات": "cheques",
                                "بنك": "bank"}.get(name, name)
        if not data.get("name"):
            raise BusinessError(f"سطر {i}: اكتب الاسم.")
        codes_svc.save(table, None, data)


REF_TABLE = {"customers": "customers", "suppliers": "suppliers",
             "dyehouses": "dyehouses", "treasuries": "treasuries",
             "partners": "partners"}

REF_EXISTS = {
    "customers": "SELECT 1 FROM customers WHERE id = %s",
    "suppliers": "SELECT 1 FROM suppliers WHERE id = %s",
    "dyehouses": "SELECT 1 FROM dyehouses WHERE id = %s",
    "treasuries": "SELECT 1 FROM treasuries WHERE id = %s",
    "partners": "SELECT 1 FROM partners WHERE id = %s",
}


def _import_opening(kind, parsed, doc_date):
    target = OPENING_KIND[kind]
    lines = []
    table = REF_TABLE[target]
    for i, values in parsed:
        ref = values[0]
        amount = values[1]
        try:
            ref_id = int(str(ref).strip())
        except (TypeError, ValueError):
            raise BusinessError(f"سطر {i}: الكود لازم يكون رقم.")
        try:
            amount = float(str(amount).replace(",", ""))
        except (TypeError, ValueError):
            raise BusinessError(f"سطر {i}: المبلغ لازم يكون رقم.")
        # الملف كله بيترفض لو فيه كود مش موجود — برقم الصف والكود
        if not db.query(REF_EXISTS[table], (ref_id,)):
            raise BusinessError(
                f"سطر {i}: الكود {ref_id} مش موجود في {LABELS[kind]} — "
                "صحّح الكود في الملف أو سجّله الأول.")
        lines.append({"ref_id": ref_id, "amount": amount})
    opening.save_opening(target, doc_date, lines, f"استيراد من Excel ({kind})")
