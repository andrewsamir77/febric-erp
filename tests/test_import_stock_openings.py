"""استيراد أرصدة المخزون الافتتاحية من Excel: مخزون جاهز وخام عند المصابغ."""
import os
import sys
import tempfile
from decimal import Decimal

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


def make_file(headers, rows, name="t.xlsx"):
    wb = Workbook()
    ws = wb.active
    ws.sheet_view.rightToLeft = True
    ws.append(headers)
    for r in rows:
        ws.append(r)
    path = os.path.join(tempfile.mkdtemp(), name)
    wb.save(path)
    return path


def refused(fn):
    try:
        fn()
    except BusinessError as ex:
        return str(ex)
    return None


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
context.set_user(auth.login("admin", "admin"))

H = importer.TEMPLATES["opening_stock_ready"]
HR = importer.TEMPLATES["opening_raw_at_dyers"]

# ---------- 1) عمود ناقص ----------
bad = make_file(H[:-1], [[1, 1, "L-1", 10, 1, 50]], "missing_col.xlsx")
msg = refused(lambda: importer.import_file("opening_stock_ready", bad, "2026-12-10"))
check("عمود ناقص: الملف بيترفض", msg is not None, msg)
check("عمود ناقص: الرسالة بتقول القالب مش مطابق",
      msg is not None and "القالب" in msg, msg)

# ---------- 2) كود صنف مش موجود ----------
p1 = make_file(H, [[999, 1, "L-1", 10, 1, 50, 1]], "bad_product.xlsx")
msg = refused(lambda: importer.import_file("opening_stock_ready", p1, "2026-12-10"))
check("صنف مش موجود: الملف بيترفض", msg is not None, msg)
check("صنف مش موجود: الرسالة فيها رقم الصف",
      msg is not None and "سطر 2" in msg, msg)
check("صنف مش موجود: الرسالة فيها الكود",
      msg is not None and "999" in msg, msg)

# ---------- 3) رقم لوط مكرر في نفس الملف ----------
p2 = make_file(H, [[1, 1, "L-9", 10, 1, 50, 1],
                   [1, 1, "L-9", 5, 1, 50, 1]], "dup_row.xlsx")
msg = refused(lambda: importer.import_file("opening_stock_ready", p2, "2026-12-10"))
check("لوط مكرر: الملف بيترفض", msg is not None, msg)
check("لوط مكرر: الرسالة بتقول مكرر ورقم الصف",
      msg is not None and "مكرر" in msg and "سطر 3" in msg, msg)

# ---------- 4) تكلفة سالبة ----------
p3 = make_file(H, [[1, 1, "L-N", 10, 1, -5, 1]], "neg.xlsx")
msg = refused(lambda: importer.import_file("opening_stock_ready", p3, "2026-12-10"))
check("تكلفة سالبة: الملف بيترفض", msg is not None, msg)
check("تكلفة سالبة: الرسالة بتقول سالبة",
      msg is not None and "سالب" in msg, msg)

# ---------- 5) مخزن مش موجود ----------
p4 = make_file(H, [[1, 1, "L-W", 10, 1, 50, "مخزن مش موجود"]], "bad_wh.xlsx")
msg = refused(lambda: importer.import_file("opening_stock_ready", p4, "2026-12-10"))
check("مخزن مش موجود: الملف بيترفض", msg is not None, msg)

# ---------- 6) كيلو صفر ----------
p5 = make_file(H, [[1, 1, "L-Z", 0, 1, 50, 1]], "zero.xlsx")
msg = refused(lambda: importer.import_file("opening_stock_ready", p5, "2026-12-10"))
check("كيلو صفر: الملف بيترفض", msg is not None, msg)

check("مفيش ولا لوط اتسجل من الملفات المرفوضة",
      db.query("SELECT count(*) AS n FROM lots WHERE lot_no IN "
               "('L-1','L-9','L-N','L-W','L-Z')")[0]["n"] == 0)

# ---------- 7) ملف سليم: مخزون جاهز ----------
good = make_file(H, [[1, 1, "IMP-1", 30, 3, 45, 1],
                     [1, 2, "IMP-2", 20, 2, 60, 2]], "good.xlsx")
res = importer.import_file("opening_stock_ready", good, "2026-12-10",
                           filename="good.xlsx")
check("ملف سليم: اتستورد سطرين", res["rows"] == 2, res)
lots = db.query("SELECT l.id, l.lot_no, l.kilos, l.cost_per_kg, l.stage, "
                "b.warehouse_id, b.kilos AS bal FROM lots l "
                "JOIN stock_balances b ON b.lot_id = l.id "
                "WHERE l.lot_no IN ('IMP-1','IMP-2') ORDER BY l.lot_no")
check("ملف سليم: اللوطين اتعملوا", len(lots) == 2, len(lots))
check("ملف سليم: اللوط الأول جاهز في مخزن 1 بكيلو 30",
      lots[0]["stage"] == "ready" and lots[0]["warehouse_id"] == 1
      and Decimal(str(lots[0]["bal"])) == 30, dict(lots[0]))
check("ملف سليم: التكلفة اتسجلت",
      Decimal(str(lots[0]["cost_per_kg"])) == 45, lots[0]["cost_per_kg"])
ent = db.query("SELECT count(*) AS n FROM journal_entries WHERE source_type = "
               "'opening'")[0]["n"]
check("ملف سليم: القيد الافتتاحي اتسجل", ent == 1, ent)
inv = db.query("SELECT COALESCE(sum(l.debit), 0) AS d FROM journal_lines l "
               "JOIN accounts a ON a.id = l.account_id "
               "JOIN journal_entries e ON e.id = l.entry_id "
               "WHERE a.code = '1300' AND e.source_type = 'opening'")[0]["d"]
check("ملف سليم: مدين المخزون = 30*45 + 20*60", Decimal(str(inv)) == 2550,
      inv)

# ---------- 8) نفس الملف تاني ----------
msg = refused(lambda: importer.import_file("opening_stock_ready", good, "2026-12-10"))
check("نفس الملف تاني: بيترفض بالبصمة",
      msg is not None and "اتستورد قبل كده" in msg, msg)

# ---------- 9) خام عند المصابغ ----------
raw = make_file(HR, [[1, "", "IMP-R1", 40, 4, 35, "مصبغة النور"]], "raw.xlsx")
res = importer.import_file("opening_raw_at_dyers", raw, "2026-12-10")
check("خام عند المصابغ: اتستورد", res["rows"] == 1, res)
lot = db.query("SELECT l.stage, l.dyehouse_id, l.received, l.kilos, l.color_id "
               "FROM lots l WHERE l.lot_no = 'IMP-R1'")[0]
check("خام عند المصابغ: اللوط خام وعند المصبغة ومن غير لون",
      lot["stage"] == "raw" and lot["dyehouse_id"] is not None
      and lot["received"] is False and lot["color_id"] is None, dict(lot))
check("خام عند المصابغ: مفيش حركة مخزن (بيتعرف من اللوط نفسه)",
      db.query("SELECT count(*) AS n FROM stock_ledger WHERE lot_id = "
               "(SELECT id FROM lots WHERE lot_no = 'IMP-R1')")[0]["n"] == 0)

# ---------- 10) القوالب موجودة ----------
base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for name in ("opening_stock_ready.xlsx", "opening_raw_at_dyers.xlsx"):
    path = os.path.join(base, "templates", name)
    check(f"القالب {name} موجود", os.path.exists(path), path)
    if os.path.exists(path):
        from openpyxl import load_workbook
        ws = load_workbook(path).active
        head = [str(c.value or "") for c in ws[1]]
        check(f"القالب {name} فيه العناوين الصح",
              head == importer.TEMPLATES[name.replace(".xlsx", "")], head)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
