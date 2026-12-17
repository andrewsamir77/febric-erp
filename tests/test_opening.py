"""اختبار الأرصدة الافتتاحية والاستيراد من Excel (§5.3 و§11)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import accounting, codes, context, importer, opening

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def bal(code):
    return Decimal(str(accounting.account_balance(code)))


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
admin = auth.login("admin", "admin")
context.set_user(admin)

# ---------- 1) مخزون جاهز افتتاحي ----------
opening.save_opening("ready_stock", "2026-12-01", [
    {"lot_no": "OP-001", "product_id": 1, "color_id": 1, "warehouse_id": 1,
     "kilos": Decimal("100"), "count_tops": 10, "cost_per_kg": Decimal("80")}])
check("المخزون الافتتاحي دخل 1300", bal(accounting.INVENTORY) == Decimal("8000.00"),
      bal(accounting.INVENTORY))
check("رأس المال اتقفل بالفرق", bal(accounting.CAPITAL) == Decimal("-8000.00"),
      bal(accounting.CAPITAL))
rows = db.query("SELECT kilos FROM stock_balances WHERE lot_id = "
                "(SELECT id FROM lots WHERE lot_no = 'OP-001')")
check("اللوط الافتتاحي ليه رصيد في المخزن",
      bool(rows) and Decimal(str(rows[0]["kilos"])) == Decimal("100.000"), rows)

# ---------- 2) خام عند المصابغ ----------
opening.save_opening("raw_at_dyers", "2026-12-01", [
    {"lot_no": "OP-RAW-1", "product_id": 1, "dyehouse_id": 1,
     "kilos": Decimal("500"), "count_tops": 0, "cost_per_kg": Decimal("60")}])
check("الخام الافتتاحي دخل 1310", bal(accounting.RAW_AT_DYERS) == Decimal("30000.00"),
      bal(accounting.RAW_AT_DYERS))
lot = db.query("SELECT stage, dyehouse_id FROM lots WHERE lot_no = 'OP-RAW-1'")[0]
check("اللوط الخام مسجل عند المصبغة", lot["stage"] == "raw" and lot["dyehouse_id"] == 1, lot)

# ---------- 3) أرصدة الأطراف والخزائن ----------
t_id = codes.save("treasuries", None, {"name": "خزينة افتتاحية", "kind": "cash"})
opening.save_opening("customers", "2026-12-01", [{"ref_id": 1, "amount": "5000"}])
check("مديونية العميل الافتتاحية", bal("1200-1") == Decimal("5000.00"), bal("1200-1"))
opening.save_opening("suppliers", "2026-12-01", [{"ref_id": 1, "amount": "3000"}])
check("مستحق المورد الافتتاحي", bal("2100-1") == Decimal("-3000.00"), bal("2100-1"))
opening.save_opening("treasuries", "2026-12-01", [{"ref_id": t_id, "amount": "2000"}])
check("رصيد الخزينة الافتتاحي", bal(f"1100-{t_id}") == Decimal("2000.00"),
      bal(f"1100-{t_id}"))

# ---------- 4) الميزان متوازن ----------
unbalanced = db.query(
    "SELECT e.id FROM journal_entries e JOIN journal_lines l ON l.entry_id = e.id "
    "GROUP BY e.id HAVING sum(l.debit) <> sum(l.credit)")
check("كل القيود الافتتاحية متوازنة", not unbalanced, len(unbalanced))
check("الأصول = 8000 + 30000 + 5000 + 2000",
      bal(accounting.INVENTORY) + bal(accounting.RAW_AT_DYERS) + bal("1200-1")
      + bal(f"1100-{t_id}") == Decimal("45000.00"))

# ---------- 5) التسجيل مرة واحدة (الأدمن بيعدّل) ----------
opening.save_opening("customers", "2026-12-02", [{"ref_id": 1, "amount": "999"}])
check("تعديل الأدمن استبدل الرصيد مش ضاعفه", bal("1200-1") == Decimal("999.00"),
      bal("1200-1"))
try:
    opening.save_opening("ready_stock", "2026-12-03", [
        {"lot_no": "OP-002", "product_id": 1, "warehouse_id": 1,
         "kilos": Decimal("5"), "count_tops": 1, "cost_per_kg": Decimal("10")}])
    check("أرصدة المخزون الافتتاحية مالهاش تعديل", False)
except Exception as ex:
    check("أرصدة المخزون الافتتاحية مالهاش تعديل", "تسوية" in str(ex), str(ex)[:60])

# ---------- 6) الاستيراد من Excel ----------
tmp = "/tmp/import_test.xlsx"
with open(tmp, "wb") as f:
    f.write(importer.template_bytes("suppliers"))
check("قالب الموردين اتنزّل", os.path.getsize(tmp) > 0, os.path.getsize(tmp))
from openpyxl import load_workbook

wb = load_workbook(tmp)
ws = wb.active
check("القالب فيه الأعمدة العربي", [c.value for c in ws[1]][:2] == ["الاسم", "التليفون"],
      [c.value for c in ws[1]])
ws.append(["مورد من الإكسل", "01000000000"])
ws.append(["مورد تاني", "01111111111"])
wb.save(tmp)
res = importer.import_file("suppliers", tmp, filename="suppliers.xlsx")
check("الاستيراد سجّل السطرين", res["rows"] == 2, res)
names = [r["name"] for r in codes.rows("suppliers")]
check("الموردين دخلوا بالفعل", "مورد من الإكسل" in names, names[-3:])
try:
    importer.import_file("suppliers", tmp, filename="suppliers.xlsx")
    check("نفس الملف ما بيتستوردش مرتين", False)
except Exception as ex:
    check("نفس الملف ما بيتستوردش مرتين", "قبل كده" in str(ex), str(ex)[:50])

# ---------- 7) استيراد أرصدة افتتاحية من Excel ----------
tpl = importer.template_bytes("opening_dyehouses")
with open("/tmp/imp_dye.xlsx", "wb") as f:
    f.write(tpl)
wb = load_workbook("/tmp/imp_dye.xlsx")
wb.active.append([1, 4000])
wb.save("/tmp/imp_dye.xlsx")
importer.import_file("opening_dyehouses", "/tmp/imp_dye.xlsx", doc_date="2026-12-01",
                     filename="dye.xlsx")
check("مستحق المصبغة الافتتاحي من الإكسل", bal("2200-1") == Decimal("-4000.00"),
      bal("2200-1"))

# ---------- 8) ملف بقالب غلط بيترفض ----------
wb = load_workbook("/tmp/imp_dye.xlsx")
wb.active["A1"] = "اسم غلط"
wb.save("/tmp/imp_bad.xlsx")
try:
    importer.preview("opening_dyehouses", "/tmp/imp_bad.xlsx")
    check("القالب الغلط بيترفض", False)
except Exception as ex:
    check("القالب الغلط بيترفض", "قالب" in str(ex), str(ex)[:50])

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
