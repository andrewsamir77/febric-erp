"""استيراد الأرصدة الافتتاحية: تكرار كود الطرف، ورسالة العمود الناقص."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openpyxl import Workbook

from app import auth, db
from app.errors import BusinessError
from app.services import codes, context, importer

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
context.set_user(auth.login("admin", "admin"))

partner = codes.save("partners", None, {"name": "شريك الفحص"})
cust = codes.save("customers", None, {"name": "عميل الفحص"})
sup = codes.save("suppliers", None, {"name": "مورد الفحص"})
dh = codes.save("dyehouses", None, {"name": "مصبغة الفحص"})
tr = codes.save("treasuries", None, {"name": "خزينة الفحص", "kind": "cash"})
KINDS = [("opening_customers", cust), ("opening_suppliers", sup),
         ("opening_dyehouses", dh), ("opening_treasuries", tr),
         ("opening_partners", partner)]


def build(path, headers, rows):
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(list(r))
    wb.save(path)


def refused(fn):
    try:
        fn()
    except BusinessError as ex:
        return str(ex)
    return None


for kind, ref in KINDS:
    hdr = importer.TEMPLATES[kind]
    path = "/tmp/opn_dup_%s.xlsx" % kind
    build(path, hdr, [(ref, 1000), (ref, 1000)])
    before = db.query("SELECT count(*) AS n FROM opening_docs")[0]["n"]
    msg = refused(lambda: importer.import_file(kind, path, "2026-11-01", "dup.xlsx"))
    after = db.query("SELECT count(*) AS n FROM opening_docs")[0]["n"]
    check("%s: تكرار الكود بيترفض" % kind, msg is not None, msg)
    check("%s: الرسالة فيها الكود" % kind, msg is not None and str(ref) in msg, msg)
    check("%s: الرسالة فيها رقمي الصفين" % kind,
          msg is not None and "سطر 2" in msg and "سطر 3" in msg, msg)
    check("%s: ولا حاجة اتسجلت" % kind, before == after, (before, after))

# نفس الملف بعد التصحيح (سطر واحد) بيتقبل
kind, ref = "opening_customers", cust
path = "/tmp/opn_dup_fixed.xlsx"
build(path, importer.TEMPLATES[kind], [(ref, 2000)])
check("الملف بعد ما اتصلح بيتقبل",
      refused(lambda: importer.import_file(kind, path, "2026-11-02", "ok.xlsx")) is None)

# عمود ناقص: الرسالة بتسمّي العمود
kind = "opening_customers"
hdr = importer.TEMPLATES[kind]
path = "/tmp/opn_missing_col.xlsx"
build(path, hdr[:1], [(cust,)])
msg = refused(lambda: importer.import_file(kind, path, "2026-11-03", "bad.xlsx"))
check("العمود الناقص بيترفض", msg is not None, msg)
check("الرسالة بتسمّي العمود الناقص", msg is not None and hdr[1] in msg, msg)

# ترتيب مختلف: رسالة بتقول إن الترتيب مختلف وبتعرض الترتيب الصح
path = "/tmp/opn_order.xlsx"
build(path, list(reversed(hdr)), [(1000, cust)])
msg = refused(lambda: importer.import_file(kind, path, "2026-11-03", "order.xlsx"))
check("الترتيب المختلف بيترفض", msg is not None, msg)
check("الرسالة بتتكلم عن الترتيب", msg is not None and "ترتيب" in msg, msg)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
