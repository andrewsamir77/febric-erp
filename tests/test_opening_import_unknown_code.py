"""استيراد رصيد افتتاحي بكود مش موجود: الملف كله يترفض برسالة فيها الصف والكود."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openpyxl import Workbook

from app import auth, db
from app.errors import BusinessError
from app.services import context, importer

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


def build(path, rows):
    wb = Workbook()
    ws = wb.active
    ws.append(importer.TEMPLATES["opening_customers"])
    for r in rows:
        ws.append(list(r))
    wb.save(path)


before = db.query("SELECT count(*) AS n FROM opening_docs")[0]["n"]
path = "/tmp/opn_bad_code.xlsx"
build(path, [(1, 1000), (999999, 500)])
try:
    importer.import_file("opening_customers", path, "2026-11-01", "bad.xlsx")
    check("الملف بكود مش موجود بيترفض", False, "اتقبل")
except BusinessError as ex:
    msg = str(ex)
    check("الملف بكود مش موجود بيترفض", True, msg[:80])
    check("الرسالة فيها رقم الصف", "سطر 3" in msg, msg[:80])
    check("الرسالة فيها الكود", "999999" in msg, msg[:80])
after = db.query("SELECT count(*) AS n FROM opening_docs")[0]["n"]
check("ولا حاجة اتسجلت", before == after, (before, after))

# كودين موجودين ومختلفين: الملف يتقبل عادي
ids = [r["id"] for r in db.query("SELECT id FROM customers ORDER BY id LIMIT 2")]
path2 = "/tmp/opn_good_code.xlsx"
build(path2, [(ids[0], 1000), (ids[1], 500)])
res = importer.import_file("opening_customers", path2, "2026-11-01", "good.xlsx")
check("الملف الصح لسه بيتقبل", res["rows"] == 2, res)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
