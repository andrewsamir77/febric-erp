"""اختبار استلام المصبغة الجزئي: الباقي بيفضل عند المصبغة كلوط فرعي.

السيناريو اللي العميل جرّبه: 500 كيلو راحوا المصبغة، واستلم 250 — لازم الـ250
الباقيين يفضلوا ظاهرين عند المصبغة، والـ250 المستلمين بس هما اللي يتقيّدوا.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import context, dye, purchases

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def wh(lot_id, wh_id=1):
    rows = db.query("SELECT kilos FROM stock_balances WHERE lot_id = %s AND "
                    "warehouse_id = %s", (lot_id, wh_id))
    return Decimal(str(rows[0]["kilos"])) if rows else Decimal("0")


def lot_row(lot_id):
    return db.query("SELECT * FROM lots WHERE id = %s", (lot_id,))[0]


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
admin = auth.login("admin", "admin")
context.set_user(admin)

# خام 500 كيلو × 60 جنيه، رايح المصبغة رقم 1
raw = purchases.create_purchase("raw", "2026-12-10", 1, 1, "R-500", "", [
    {"product_id": 1, "color_id": 1, "kilos": 500, "count_tops": 50}])
purchases.set_prices(raw["doc_id"],
                     {r["id"]: "60" for r in purchases.lines_with_ids(raw["doc_id"])})
lot = db.query("SELECT * FROM lots WHERE lot_no = %s",
               ("R%04d/1" % raw["sys_no"],))[0]
lot_id = lot["id"]
check("اللوط الأصلي 500 كيلو عند المصبغة", Decimal(str(lot["kilos"])) == Decimal("500"))

# ---------- 1) استلام 250 من 500 ----------
rec = dye.create_dye_receipt("2026-12-12", 1, 1, "N-1", "", [
    {"lot_id": lot_id, "raw_kilos": 250, "finished_kilos": 200, "count_tops": 25,
     "dye_price": "5", "pack_price": "1"}])
line = dye.lines_with_ids(rec["doc_id"])[0]

check("الاستلام الجزئي اتحفظ", rec["doc_id"] is not None)
check("الرسالة بتقول فيه باقي عند المصبغة", len(rec.get("remainders") or []) == 1,
      rec.get("remainders"))

# اللوط المستلم: 250 كيلو، مصبوغ، في المخزن
kept = lot_row(lot_id)
check("اللوط المستلم بقى مصبوغ", kept["stage"] == "dyed", kept["stage"])
check("اللوط المستلم كميته 250 (مش 500)", Decimal(str(kept["kilos"])) == Decimal("250"),
      kept["kilos"])
check("دخل المخزن 200 كيلو (النهائي بعد الهدر)", wh(lot_id) == Decimal("200"),
      wh(lot_id))

# اللوط الفرعي: 250 كيلو لسه خام عند المصبغة
rem = db.query("SELECT * FROM lots WHERE parent_lot_id = %s", (lot_id,))
check("اتعمل لوط فرعي للباقي", len(rem) == 1, len(rem))
if rem:
    r = rem[0]
    check("الباقي 250 كيلو", Decimal(str(r["kilos"])) == Decimal("250"), r["kilos"])
    check("الباقي 25 توب", int(r["count_tops"]) == 25, r["count_tops"])
    check("الباقي لسه خام", r["stage"] == "raw", r["stage"])
    check("الباقي لسه مش مستلم", r["received"] is False, r["received"])
    check("الباقي عند نفس المصبغة", r["dyehouse_id"] == 1, r["dyehouse_id"])
    check("رقم اللوط الفرعي فيه #", "#" in r["lot_no"], r["lot_no"])
    check("الباقي مش في المخزن", wh(r["id"]) == Decimal("0"), wh(r["id"]))
    rem_id = r["id"]

# الباقي بيظهر في قايمة الخام عند المصبغة
open_raw = [x["id"] for x in dye.raw_lots_for_dyehouse(1)]
check("الباقي ظاهر في «الخام عند المصابغ»", rem_id in open_raw, open_raw)
check("اللوط المستلم مش ظاهر في الخام", lot_id not in open_raw, open_raw)

# القيد: 250 خام بس (60×250) + أجرة على الجاهز (200×5) + 25×1 = 15000+1000+25 = 16025
check("إجمالي تكلفة الاستلام على الجزء المستلم بس",
      Decimal(str(line["total_cost"])) == Decimal("16025.00"), line["total_cost"])
check("تكلفة الكيلو = 16025 / 200", Decimal(str(line["cost_per_kg"])) == Decimal("80.1250"),
      line["cost_per_kg"])
check("سطر الاستلام بيسجل اللي كان عند المصبغة",
      Decimal(str(line["sent_kilos"])) == Decimal("500"), line["sent_kilos"])
check("سطر الاستلام بيربط اللوط الفرعي", line["remainder_lot_id"] == rem_id,
      line["remainder_lot_id"])

# ---------- 2) استلام الباقي 250 ----------
rec2 = dye.create_dye_receipt("2026-12-20", 1, 1, "N-2", "", [
    {"lot_id": rem_id, "raw_kilos": 250, "finished_kilos": 220, "count_tops": 25,
     "dye_price": "5", "pack_price": "1"}])
line2 = dye.lines_with_ids(rec2["doc_id"])[0]
check("استلام الباقي اتحفظ", rec2["doc_id"] is not None)
check("مفيش باقي جديد بعد استلام الكل", (rec2.get("remainders") or []) == [],
      rec2.get("remainders"))
rem_after = lot_row(rem_id)
check("اللوط الفرعي بقى مصبوغ", rem_after["stage"] == "dyed", rem_after["stage"])
check("دخل المخزن 220 كيلو للوط الفرعي", wh(rem_id) == Decimal("220"), wh(rem_id))
check("قايمة الخام عند المصبغة بقت فاضية",
      dye.raw_lots_for_dyehouse(1) == [], dye.raw_lots_for_dyehouse(1))
check("تكلفة الاستلام التاني = 250×60 + 220×5 + 25",
      Decimal(str(line2["total_cost"])) == Decimal("16125.00"), line2["total_cost"])

# ---------- 3) استلام جزئي بالعدد كمان ----------
raw3 = purchases.create_purchase("raw", "2026-12-21", 1, 1, "R-300", "", [
    {"product_id": 1, "color_id": 1, "kilos": 300, "count_tops": 30}])
purchases.set_prices(raw3["doc_id"],
                     {r["id"]: "50" for r in purchases.lines_with_ids(raw3["doc_id"])})
lot3 = db.query("SELECT id FROM lots WHERE lot_no = %s",
                ("R%04d/1" % raw3["sys_no"],))[0]["id"]
rec3 = dye.create_dye_receipt("2026-12-22", 1, 1, "N-3", "", [
    {"lot_id": lot3, "raw_kilos": 100, "finished_kilos": 90, "count_tops": 10,
     "dye_price": "4", "pack_price": "2"}])
rem3 = db.query("SELECT * FROM lots WHERE parent_lot_id = %s", (lot3,))[0]
check("الباقي 200 كيلو", Decimal(str(rem3["kilos"])) == Decimal("200"), rem3["kilos"])
check("الباقي 20 توب", int(rem3["count_tops"]) == 20, rem3["count_tops"])

# ---------- 4) استلام أكبر من المتبقي بيترفض ----------
try:
    dye.create_dye_receipt("2026-12-23", 1, 1, "N-4", "", [
        {"lot_id": rem3["id"], "raw_kilos": 250, "finished_kilos": 200,
         "count_tops": 10, "dye_price": "4", "pack_price": "2"}])
    check("استلام أكبر من المتبقي بيترفض", False)
except Exception as ex:
    check("استلام أكبر من المتبقي بيترفض", "أكبر" in str(ex), str(ex)[:60])

# ---------- 5) رصيد المصبغة = مجموع الباقي ----------
left_rows = dye.raw_lots_for_dyehouse(1)
left_total = sum((Decimal(str(r["kilos"])) for r in left_rows), Decimal("0"))
check("رصيد المصبغة بعد كل ده = 200 كيلو", left_total == Decimal("200"), left_total)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
