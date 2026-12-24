"""اختبار تقارير المطابقة التالتة: الوارد مفصل بالمورد/المخزن، المرتجع مجمع،
البيع مفصل - طرق دفع، التسوية مجمع - مخزن، التصنيع والتجهيز مفصل - مصبغة،
والرصيد الافتتاحي مفصل/مجمع - مخزن."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import (adjustment, context, dye, extra_reports3 as r3,
                          opening, purchases, returns, sales, transfers)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def num(v):
    return Decimal(str(v).replace(",", ""))


db.init_schema()
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(root, "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
admin = auth.login("admin", "admin")
context.set_user(admin)

S, E = "2026-12-01", "2026-12-31"
SUP, CUS, REP, DH, WH = 1, 1, 1, 1, 1

# ---------- بيانات: وارد جاهز + وارد خام + بيع + مرتجع + تحويل ----------
p1 = purchases.create_purchase("ready", "2026-12-05", SUP, WH, "A-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 200, "count_tops": 20}])
_p1l = purchases.lines_with_ids(p1["doc_id"])
purchases.set_prices(p1["doc_id"], {r["id"]: "85" for r in _p1l},
                     sale_prices={r["id"]: "120" for r in _p1l})
p2 = purchases.create_purchase("raw", "2026-12-06", SUP, DH, "R-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10}])
purchases.set_prices(p2["doc_id"],
                     {r["id"]: "60" for r in purchases.lines_with_ids(p2["doc_id"])})
lot = db.query("SELECT * FROM lots WHERE lot_no = %s",
               ("P%04d/1" % p1["sys_no"],))[0]

sales.create_sale("2026-12-10", CUS, REP, "credit", "S-1", "", [
    {"lot_id": lot["id"], "kilos": 40, "count_tops": 4, "price": 130}],
    warehouse_id=WH)
returns.create_customer_return("2026-12-12", CUS, REP, "SR-1", "", [
    {"lot_id": lot["id"], "kilos": 5, "count_tops": 1, "price": 130}],
    warehouse_id=WH)

# ---------- 1) الوارد مفصل - مورد ----------
rep = r3.incoming_detail_grouped(S, E, "supplier")
check("الوارد مفصل - مورد: سطرين وارد + مجموع فرعي", len(rep["rows"]) == 3,
      len(rep["rows"]))
check("الوارد مفصل - مورد: المجموع الفرعي مكتوب باسم المورد",
      str(rep["rows"][-1][0]).startswith("إجمالي:"), rep["rows"][-1][0])
check("الوارد مفصل - مورد: إجمالي الكيلو 300",
      num(rep["totals"][7]) == Decimal("300.00"), rep["totals"][7])

# ---------- 2) الوارد مفصل - مخزن ----------
rep = r3.incoming_detail_grouped(S, E, "warehouse")
check("الوارد مفصل - مخزن: مجموعين فرعيين للمخزن والمصبغة",
      sum(1 for r in rep["rows"] if str(r[0]).startswith("إجمالي:")) == 2,
      [r[0] for r in rep["rows"]])
check("الوارد مفصل - مخزن: نفس إجمالي الكيلو",
      num(rep["totals"][7]) == Decimal("300.00"), rep["totals"][7])

# ---------- 3) المرتجع مجمع - عميل ----------
rep = r3.customer_returns_summary(S, E)
check("المرتجع مجمع - عميل: سطر واحد", len(rep["rows"]) == 1, rep["rows"])
check("المرتجع مجمع: 5 كيلو", num(rep["rows"][0][2]) == Decimal("5.00"),
      rep["rows"][0][2])
check("المرتجع مجمع: مستند واحد", rep["rows"][0][1] == 1, rep["rows"][0][1])

# ---------- 4) البيع مفصل - طرق دفع ----------
rep = r3.sales_detail_payment(S, E)
check("البيع مفصل - طرق دفع: فاتورة + مجموع الآجل", len(rep["rows"]) == 2,
      len(rep["rows"]))
check("البيع مفصل - طرق دفع: المجموع الفرعي باسم الطريقة",
      str(rep["rows"][-1][0]).startswith("إجمالي:"), rep["rows"][-1][0])
check("البيع مفصل - طرق دفع: 40 × 130 = 5200",
      num(rep["rows"][0][4]) == Decimal("5200.00"), rep["rows"][0][4])

# ---------- 5) التسوية مجمع - مخزن ----------
adjustment.create("2026-12-15", WH, "increase", "stocktake", "جرد", "", [
    {"lot_id": lot["id"], "kilos": 3}])
rep = r3.adjustments_summary(S, E)
check("التسوية مجمع - مخزن: سطر واحد", len(rep["rows"]) == 1, rep["rows"])
check("التسوية مجمع: 3 كيلو زيادة", num(rep["rows"][0][2]) == Decimal("3.00"),
      rep["rows"][0][2])
check("التسوية مجمع: صافي الكيلو 3", num(rep["rows"][0][4]) == Decimal("3.00"),
      rep["rows"][0][4])

# ---------- 6) التصنيع والتجهيز مفصل - مصبغة ----------
raw_lot = db.query("SELECT * FROM lots WHERE stage = 'raw' ORDER BY id LIMIT 1")[0]
dye.create_dye_receipt("2026-12-08", DH, DH, "D-1", "", [
    {"lot_id": raw_lot["id"], "raw_kilos": 100, "finished_kilos": 92,
     "count_tops": 10}])
d = dye.dye_docs(limit=1)[0]
dye.set_dye_prices(d["id"], {ln["id"]: {"dye_price": "15", "pack_price": "2"}
                             for ln in dye.lines_with_ids(d["id"])})
rep = r3.dye_detail(S, E)
check("التصنيع والتجهيز مفصل - مصبغة: سطر واحد", len(rep["rows"]) == 1, rep["rows"])
check("مفصل المصبغة: داخل 100 وناتج 92",
      num(rep["rows"][0][6]) == Decimal("100.00")
      and num(rep["rows"][0][7]) == Decimal("92.00"), rep["rows"][0][6:8])
check("مفصل المصبغة: الهالك 8 كيلو", num(rep["rows"][0][8]) == Decimal("8.00"),
      rep["rows"][0][8])

# ---------- 7) الرصيد الافتتاحي مفصل/مجمع - مخزن ----------
opening.save_opening("ready_stock", "2026-01-01", [
    {"lot_no": "OP-001", "product_id": 1, "color_id": 1, "kilos": 500,
     "count_tops": 50, "cost_per_kg": "70", "warehouse_id": WH}])
rep = r3.opening_detail("2026-01-01", "2026-01-31")
check("الافتتاحي مفصل: سطر واحد", len(rep["rows"]) == 1, rep["rows"])
check("الافتتاحي مفصل: 500 كيلو", num(rep["rows"][0][6]) == Decimal("500.00"),
      rep["rows"][0][6])
check("الافتتاحي مفصل: القيمة 35,000",
      num(rep["rows"][0][-1]) == Decimal("35000.00"), rep["rows"][0][-1])
rep = r3.opening_summary("2026-01-01", "2026-01-31")
check("الافتتاحي مجمع: سطر واحد", len(rep["rows"]) == 1, rep["rows"])
check("الافتتاحي مجمع: 500 كيلو", num(rep["rows"][0][3]) == Decimal("500.00"),
      rep["rows"][0][3])
rep = r3.opening_detail("2026-01-01", "2026-01-31", "ready")
check("الافتتاحي للجاهز مفصل: بيعرض الجاهز", len(rep["rows"]) == 1, rep["rows"])
rep = r3.opening_detail("2026-01-01", "2026-01-31", "raw")
check("الافتتاحي للخام: مفيش سطور", len(rep["rows"]) == 0, rep["rows"])

# ---------- 8) تسجيل التقارير في القايمة ----------
keys = [k for k, _t, _f in r3.REPORTS3]
check("تسعة تقارير مسجلة", len(r3.REPORTS3) == 9, len(r3.REPORTS3))
check("كل تقرير ليه مفتاح وعنوان ودالة",
      all(k and t and callable(f) for k, t, f in r3.REPORTS3))
check("المفاتيح مكررة؟", len(set(keys)) == len(keys), keys)
check("مفيش تقرير تصنيع مصنع (الوحدة اتشالت)",
      not any("mfg" in k for k in keys), keys)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("تقارير المطابقة التالتة شغالة.")
