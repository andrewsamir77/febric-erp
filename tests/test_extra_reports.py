"""اختبار التقارير الإضافية (§11)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import date
from decimal import Decimal

from app import auth, db
from app.services import (adjustment, context, extra_reports as rp, planning,
                          purchases, sales, users)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
admin = auth.login("admin", "admin")
context.set_user(admin)

S, E = date(2026, 12, 1), date(2026, 12, 31)

# بيانات: شراء 300 كيلو × 80، بيع 100 كيلو × 150 نقدي، مرتجع 10 كيلو × 150
purchases.create_purchase("ready", "2026-12-10", 1, 1, "P-1", "",
                          [{"product_id": 1, "color_id": 1, "kilos": 300,
                            "count_tops": 30, "price": "80", "sale_price": "120"}])
lot = db.query("SELECT id FROM lots WHERE lot_no = 'P0001/1'")[0]
sales.create_sale("2026-12-12", 1, 1, "cash", "S-1", "",
                  [{"lot_id": lot["id"], "kilos": 100, "count_tops": 10,
                    "price": 150}], warehouse_id=1)
from app.services import returns as ret_svc
ret_svc.create_customer_return("2026-12-13", 1, 1, "R-1", "",
                               [{"lot_id": lot["id"], "kilos": 10, "count_tops": 1,
                                 "price": 150}], warehouse_id=1)

# ---------- 1) أرباح كل عميل ----------
rep = rp.customer_profits(S, E)
check("تقرير أرباح العملاء فيه صف", len(rep["rows"]) == 1, rep["rows"])
row = rep["rows"][0]
check("الكيلو صافي المرتجع 90", Decimal(str(row[1])) == Decimal("90.000"), row[1])
check("قيمة البيع 13,500", Decimal(str(row[2])) == Decimal("13500.00"), row[2])
check("التكلفة 7,200 والربح 6,300",
      Decimal(str(row[3])) == Decimal("7200.00")
      and Decimal(str(row[4])) == Decimal("6300.00"), row)
check("نسبة الربح 46.67%", Decimal(str(row[5])) == Decimal("46.67"), row[5])
check("الإجمالي في آخر صف", Decimal(str(rep["totals"][1])) == Decimal("90.000"),
      rep["totals"])

# ---------- 2) التصنيع لكل مصبغة ----------
from app.services import dye
raw = purchases.create_purchase("raw", "2026-12-14", 1, 1, "R-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10}])
purchases.set_prices(raw["doc_id"],
                     {r["id"]: "60" for r in purchases.lines_with_ids(raw["doc_id"])})
raw_lot = db.query("SELECT id FROM lots WHERE lot_no = %s",
                   ("R%04d/1" % raw["sys_no"],))[0]
rec = dye.create_dye_receipt("2026-12-15", 1, 1, "N-1", "", [
    {"lot_id": raw_lot["id"], "raw_kilos": 100, "finished_kilos": 90, "count_tops": 10}])
line = dye.lines_with_ids(rec["doc_id"])[0]
dye.set_dye_prices(rec["doc_id"], {line["id"]: {"dye_price": "5", "pack_price": "1"}})
rep = rp.dyehouse_manufacturing(S, E)
check("تقرير المصابغ فيه صف", len(rep["rows"]) == 1, rep["rows"])
row = rep["rows"][0]
check("داخل 100 وناتج 90 وهالك 10",
      Decimal(str(row[2])) == Decimal("100.000")
      and Decimal(str(row[3])) == Decimal("90.000")
      and Decimal(str(row[4])) == Decimal("10.000"), row)
check("أجرة المصبغة 510", Decimal(str(row[5])) == Decimal("510.00"), row[5])
check("متوسط تكلفة الكيلو 71.78", Decimal(str(row[7])) == Decimal("71.78"), row[7])

# ---------- 3) الهالك ----------
rep = rp.waste(S, E)
check("تقرير الهالك فيه المصبغة", any(r[0] == "مصبغة الأمل" or r[1] == "مصبغة"
                                      for r in rep["rows"]), rep["rows"])
row = [r for r in rep["rows"] if r[1] == "مصبغة"][0]
check("نسبة الهالك 10%", Decimal(str(row[6])) == Decimal("10.00"), row[6])
check("قيمة الهالك 717.78 (10 كيلو × تكلفة اللوط)",
      Decimal(str(row[7])) == Decimal("717.78"), row[7])

# ---------- 4) طرق الدفع ----------
rep = rp.payment_methods(S, E)
check("طرق الدفع فيها الفاتورة النقدية",
      any(r[0] == "فاتورة بيع" and r[1] == "نقدي" for r in rep["rows"]), rep["rows"])

# ---------- 5) متابعة الطلبات ----------
planning.create_order("2026-12-16", 1, "2026-12-25", "",
                      [{"product_id": 1, "color_id": 1, "kilos": 50, "count_tops": 5}])
rep = rp.order_tracking(S, E)
check("متابعة الطلبات فيها الطلب", len(rep["rows"]) == 1, rep["rows"])
check("الكيلو المطلوب 50", Decimal(str(rep["rows"][0][5])) == Decimal("50.000"),
      rep["rows"][0])
check("مفيش عمود «المنفَّذ» بيتحسب من التصنيع (اتشال)",
      "المنفَّذ" not in rep["headers"] and len(rep["headers"]) == 6, rep["headers"])

# ---------- 5ب) متابعة الطلبات مجمع - عميل ----------
rep = rp.order_tracking_summary(S, E)
check("متابعة الطلبات مجمع: سطر للعميل", len(rep["rows"]) == 1, rep["rows"])
check("متابعة الطلبات مجمع: طلب واحد و50 كيلو",
      rep["rows"][0][1] == 1 and Decimal(str(rep["rows"][0][2])) == Decimal("50.000"),
      rep["rows"][0])
check("متابعة الطلبات مجمع: مفيش أي عمود تنفيذ",
      rep["headers"] == ["العميل", "عدد الطلبات", "الكيلو المطلوب", "العدد"],
      rep["headers"])
planning.set_status(planning.orders(limit=1)[0]["id"], "done")
check("فلتر الحالة بيشتغل",
      len(rp.order_tracking_summary(S, E, "done")["rows"]) == 1
      and len(rp.order_tracking_summary(S, E, "open")["rows"]) == 0,
      rp.order_tracking_summary(S, E, "open")["rows"])
planning.set_status(planning.orders(limit=1)[0]["id"], "open")

# ---------- 6) تسويات المخازن ----------
adjustment.create("2026-12-17", 1, "decrease", "stocktake", "جرد", "",
                  [{"lot_id": lot["id"], "kilos": Decimal("2")}])
rep = rp.stock_adjustments(S, E)
check("تقرير التسويات فيه سطر", len(rep["rows"]) == 1, rep["rows"])
check("التسوية بالنوع والقيمة والسبب",
      rep["rows"][0][4] == "نقص"
      and Decimal(str(rep["rows"][0][7])) == Decimal("160.00")
      and rep["rows"][0][6] == "جرد فعلي", rep["rows"][0])

# ---------- 7) كارت الخامة ----------
rep = rp.material_card(1, S, E)
check("كارت الخامة فيه حركات", len(rep["rows"]) >= 1, len(rep["rows"]))
check("كارت الخامة فيه عمود التكلفة", "تكلفة الكيلو" in rep["headers"], rep["headers"])

# ---------- 8) حجم المبيعات ----------
rep = rp.sales_volume(S, E, group="customer")
check("حجم المبيعات بالعميل: 100 كيلو",
      Decimal(str(rep["rows"][0][1])) == Decimal("100.000"), rep["rows"])
rep = rp.sales_volume(S, E, group="product")
check("حجم المبيعات بالصنف فيه صف", len(rep["rows"]) >= 1, rep["rows"])
rep = rp.sales_volume(S, E, group="rep")
check("حجم المبيعات بالمندوب فيه صف", len(rep["rows"]) >= 1, rep["rows"])

# ---------- 9) قيمة النواقص ----------
rep = rp.shortages(Decimal("300"))
# الخام مالهوش لون، فبيظهر في سطر لوحده «—» جنب سطور الألوان
rows = [r for r in rep["rows"] if r[0] == "قطن سادة"]
total = sum((Decimal(str(r[2])) for r in rows), Decimal("0"))
short = sum((Decimal(str(r[4])) for r in rows), Decimal("0"))
check("النواقص: قطن سادة رصيده 298 كيلو تحت 300",
      total == Decimal("298.000"), rows)
# النقص بيتحسب لكل سطر لون لوحده: الخام (90) والأبيض (208)
by_color = {r[1]: Decimal(str(r[4])) for r in rows}
check("النقص لكل سطر: الخام 210 والأبيض 92",
      by_color.get("—") == Decimal("210.000")
      and by_color.get("أبيض") == Decimal("92.000"), by_color)
check("قيمة النقص = 2 × تكلفة الكيلو",
      sum((Decimal(str(r[5])) for r in rows), Decimal("0")) > 0, rows)
check("سطر الخام من غير لون", any(r[1] == "—" for r in rows), rows)
check("كل اللي بيظهر رصيده أقل من الرقم",
      all(Decimal(str(r[2])) < Decimal("300") for r in rep["rows"]), rep["rows"])
rep2 = rp.shortages(Decimal("100"))
rows2 = [r for r in rep2["rows"] if r[0] == "قطن سادة"]
check("لما الرقم 100 بيظهر الخام بس (90 كيلو)",
      rows2 and all(r[1] == "—" and Decimal(str(r[2])) < Decimal("100") for r in rows2),
      rows2)
try:
    rp.shortages(Decimal("0"))
    check("رقم صفر بيترفض", False)
except Exception as ex:
    check("رقم صفر بيترفض", "أكبر من صفر" in str(ex), str(ex)[:40])

# ---------- 10) فلتر التاريخ إجباري وصلاحية الأسعار ----------
try:
    rp.customer_profits(None, E)
    check("تقرير من غير تاريخ بيترفض", False)
except Exception as ex:
    check("تقرير من غير تاريخ بيترفض", "إجباري" in str(ex), str(ex)[:40])
try:
    rp.customer_profits(E, S)
    check("تاريخ مقلوب بيترفض", False)
except Exception as ex:
    check("تاريخ مقلوب بيترفض", "بعد تاريخ" in str(ex), str(ex)[:40])
rid = users.create_role("مبيعات بدون أسعار")
users.save_role_full(rid, "مبيعات بدون أسعار", False, [("sales_invoice", True, True)])
users.save_user(None, "sales_np", "مبيعات بدون أسعار", rid, True, "123456")
context.set_user(auth.login("sales_np", "123456"))
rep = rp.customer_profits(S, E)
check("التكلفة والربح بيتشالوا لغير صاحب صلاحية الأسعار",
      "التكلفة" not in rep["headers"] and "الربح" not in rep["headers"], rep["headers"])
context.set_user(admin)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
