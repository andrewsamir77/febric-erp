"""اختبار استعلام المخزون والأكواد الجديدة.

• استعلام المخزون: فلتر بالصنف/اللون/المخزن، الكيلو والعدد صح، والقيمة
  بتظهر للي معاه صلاحية الأسعار بس.
• البضاعة غير المسعّرة مش موجودة في الاستعلام (لأنها مش داخلة المخزن).
• تصدير Excel بيكتب ملف فيه السطور والإجمالي.
• الخزائن وأنواع المصروفات والشركاء: إضافة وتعديل وإيقاف.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db, export
from app.services import codes, context, purchases, sales, stock_inquiry, users

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not db.query("SELECT 1 FROM suppliers LIMIT 1"):
    with open(os.path.join(root, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())

WH1, WH2, SUP, CUS, REP = 1, 2, 1, 1, 1
admin = auth.login("admin", "admin")
context.set_user(admin)

# ---------- 1) الأكواد الجديدة ----------
tid = codes.save("treasuries", None, {"name": "خزينة الفرع", "kind": "cheques"})
check("الخزينة اتضافت", tid is not None)
row = [r for r in codes.rows("treasuries") if r["id"] == tid][0]
check("نوع الخزينة اتسجل", row["kind"] == "cheques", row["kind"])
eid = codes.save("expense_types", None, {"name": "إيجار"})
check("نوع المصروف اتضاف", eid is not None)
pid = codes.save("partners", None, {"name": "شريك أول"})
check("الشريك اتضاف", pid is not None)
try:
    codes.save("partners", None, {"name": "شريك أول"})
    check("الاسم المكرر بيترفض", False)
except Exception as ex:
    check("الاسم المكرر بيترفض", "موجود" in str(ex), str(ex)[:40])
codes.toggle("expense_types", eid)
check("الإيقاف شغال", not [r for r in codes.rows("expense_types")
                          if r["id"] == eid][0]["active"])
check("الموقوف مش في الاختيار",
      eid not in [r["id"] for r in codes.active("expense_types")])

# ---------- 1-ب) الحقول الجديدة على الأكواد القديمة (§4) ----------
def _row(table, rid):
    return [r for r in codes.rows(table) if r["id"] == rid][0]


pr = codes.save("products", None, {"name": "قطن مخلوط", "min_kilos": "12.5"})
check("الحد الأدنى للصنف اتسجل", _row("products", pr)["min_kilos"] == Decimal("12.500"),
      _row("products", pr)["min_kilos"])
pr2 = codes.save("products", None, {"name": "صنف بلا حد", "min_kilos": ""})
check("حد أدنى فاضي = NULL مش صفر", _row("products", pr2)["min_kilos"] is None,
      _row("products", pr2)["min_kilos"])
pr3 = codes.save("products", None, {"name": "صنف هندي", "min_kilos": "١٢.٥"})
check("أرقام هندية في الحد الأدنى", _row("products", pr3)["min_kilos"] == Decimal("12.500"),
      _row("products", pr3)["min_kilos"])
for bad, why in (("-5", "سالب"), ("كبير", "نص")):
    try:
        codes.save("products", None, {"name": f"صنف {why}", "min_kilos": bad})
        check(f"الحد الأدنى {why} بيترفض", False)
    except Exception as ex:
        check(f"الحد الأدنى {why} بيترفض", True, str(ex)[:40])

cu = codes.save("customers", None, {"name": "عميل حد خمسين", "phone": "0100",
                                    "credit_limit": "50000"})
check("حد الائتمان اتسجل", _row("customers", cu)["credit_limit"] == Decimal("50000.00"),
      _row("customers", cu)["credit_limit"])
cu2 = codes.save("customers", None, {"name": "عميل بلا حد ائتمان", "phone": "",
                                     "credit_limit": ""})
check("حد ائتمان فاضي = بلا حد", _row("customers", cu2)["credit_limit"] is None,
      _row("customers", cu2)["credit_limit"])
cu3 = codes.save("customers", None, {"name": "عميل حد صفر", "credit_limit": "0"})
check("حد ائتمان صفر مسموح", _row("customers", cu3)["credit_limit"] == Decimal("0.00"),
      _row("customers", cu3)["credit_limit"])
try:
    codes.save("customers", None, {"name": "عميل حد سالب", "credit_limit": "-1"})
    check("حد ائتمان سالب بيترفض", False)
except Exception as ex:
    check("حد ائتمان سالب بيترفض", True, str(ex)[:40])

# أساس الصباغة بقى على المصبغة نفسها (قرار العميل 25 ديسمبر: مصبغة بتحاسب على
# الكيلو الخام ومصبغة على الجاهز)
from app.repos import codes as codes_repo
from app.services import importer as importer_svc
dh = codes.save("dyehouses", None, {"name": "مصبغة الخام", "address": "الشارع",
                                    "dye_basis": "raw"})
check("المصبغة بتتسجل بالاسم والعنوان",
      _row("dyehouses", dh)["name"] == "مصبغة الخام", _row("dyehouses", dh))
check("أساس الصباغة بيتخزن على المصبغة", _row("dyehouses", dh)["dye_basis"] == "raw",
      _row("dyehouses", dh)["dye_basis"])
check("أساس الصباغة عمود في شاشة المصابغ",
      "dye_basis" in codes_repo.CODE_TABLES["dyehouses"][1],
      codes_repo.CODE_TABLES["dyehouses"][1])
dh_def = codes.save("dyehouses", None, {"name": "مصبغة بلا أساس", "address": "شارع"})
check("أساس الصباغة الافتراضي كيلو جاهز",
      _row("dyehouses", dh_def)["dye_basis"] == "ready",
      _row("dyehouses", dh_def)["dye_basis"])
_ui = open(os.path.join(root, "app/ui/main_window.py"), encoding="utf-8").read()
check("أساس الصباغة ظاهر في تعريف شاشة الأكواد", "dye_basis" in _ui)

# ---------- 2) بضاعة في مخزنين + لونين ----------
p1 = purchases.create_purchase("ready", "2026-12-17", SUP, WH1, "P-INV", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10, "price": "80",
     "sale_price": "150"},
    {"product_id": 2, "color_id": 2, "kilos": 50, "count_tops": 5, "price": "120",
     "sale_price": "180"}])
p2 = purchases.create_purchase("ready", "2026-12-17", SUP, WH2, "P-INV2", "", [
    {"product_id": 1, "color_id": 1, "kilos": 30, "count_tops": 3, "price": "80",
     "sale_price": "150"}])
# بضاعة غير مسعّرة (لازم ما تظهرش)
p3 = purchases.create_purchase("ready", "2026-12-17", SUP, WH1, "P-INV3", "", [
    {"product_id": 1, "color_id": 1, "kilos": 999, "count_tops": 99}])

rows, tot = stock_inquiry.inquiry()
check("الاستعلام بيرجع سطور المخزون", len(rows) == 3, len(rows))
check("إجمالي الكيلو صح", str(tot["kilos"]) == "180.000", tot["kilos"])
check("إجمالي العدد صح", tot["count_tops"] == 18, tot["count_tops"])
check("البضاعة غير المسعّرة مش في الاستعلام",
      all(str(r["kilos"]) != "999.000" for r in rows), [str(r["kilos"]) for r in rows])
check("القيمة محسوبة للمدير", tot["value"] is not None, tot["value"])
# 100×80 + 50×120 + 30×80 = 8000 + 6000 + 2400 = 16400
check("القيمة الإجمالية صح", Decimal(str(tot["value"])) == Decimal("16400"),
      tot["value"])

rows_p1, tot_p1 = stock_inquiry.inquiry(product_id=1)
check("فلتر الصنف شغال", all(r["product"] == "قطن سادة" for r in rows_p1),
      [r["product"] for r in rows_p1])
check("فلتر الصنف بيجمع صح", str(tot_p1["kilos"]) == "130.000", tot_p1["kilos"])
rows_c2, tot_c2 = stock_inquiry.inquiry(color_id=2)
check("فلتر اللون شغال", len(rows_c2) == 1 and str(tot_c2["kilos"]) == "50.000",
      (len(rows_c2), tot_c2["kilos"]))
rows_w2, tot_w2 = stock_inquiry.inquiry(warehouse_id=WH2)
check("فلتر المخزن شغال", len(rows_w2) == 1 and str(tot_w2["kilos"]) == "30.000",
      (len(rows_w2), tot_w2["kilos"]))
rows_all, _ = stock_inquiry.inquiry(product_id=1, color_id=1, warehouse_id=WH1)
check("أكتر من فلتر مع بعض", len(rows_all) == 1 and str(rows_all[0]["kilos"]) == "100.000",
      [str(r["kilos"]) for r in rows_all])

# ---------- 3) القيمة مخفية للي ما يشوفش الأسعار ----------
rid = users.create_role("مخزن بلا أسعار (استعلام)")
users.save_role_full(rid, "مخزن بلا أسعار (استعلام)", False,
                     [("stock_inquiry", True, False, False, False)])
users.save_user(None, "inv_keeper", "أمين مخزن", rid, True, "123456")
keeper = auth.login("inv_keeper", "123456")
context.set_user(keeper)
rows_k, tot_k = stock_inquiry.inquiry()
check("الكميات ظاهرة لأمين المخزن", str(tot_k["kilos"]) == "180.000", tot_k["kilos"])
check("القيمة مخفية", tot_k["value"] is None and all(
    r.get("value") is None for r in rows_k))
check("تكلفة الكيلو مخفية كمان", all(r.get("cost_per_kg") is None for r in rows_k))
context.set_user(admin)

# ---------- 4) تصدير Excel ----------
tmp = os.path.join(tempfile.gettempdir(), "stock_inquiry_test.xlsx")
export.write_sheet(tmp, ["الصنف", "اللون", "اللوط", "المخزن", "كيلو", "عدد", "القيمة"],
                   [[r["product"], r["color"], r["lot_no"], r["warehouse"],
                     r["kilos"], r["count_tops"], r.get("value")] for r in rows],
                   title="استعلام المخزون",
                   totals=["الإجمالي", "", "", "", tot["kilos"], tot["count_tops"],
                           tot["value"]])
check("ملف Excel اتكتب", os.path.exists(tmp) and os.path.getsize(tmp) > 0,
      os.path.getsize(tmp) if os.path.exists(tmp) else 0)
from openpyxl import load_workbook
wb = load_workbook(tmp)
ws = wb.active
check("الملف فيه عنوان", ws["A1"].value == "استعلام المخزون", ws["A1"].value)
check("الملف فيه الهيدر", ws["A2"].value == "الصنف", ws["A2"].value)
check("الملف فيه السطور والإجمالي", ws.max_row == 2 + len(rows) + 1, ws.max_row)
check("الإجمالي في آخر سطر", ws.cell(row=ws.max_row, column=1).value == "الإجمالي",
      ws.cell(row=ws.max_row, column=1).value)

# ---------- 5) المبيعات بتقلل المخزون في الاستعلام ----------
sales.create_sale("2026-12-17", CUS, REP, "cash", "S-INV", "", [
    {"lot_id": db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s LIMIT 1",
                        (p1["doc_id"],))[0]["lot_id"],
     "kilos": 10, "count_tops": 1, "price": "150"}], warehouse_id=WH1)
_, tot_after = stock_inquiry.inquiry()
check("البيع قلّل إجمالي الكيلو", str(tot_after["kilos"]) == "170.000",
      tot_after["kilos"])

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
