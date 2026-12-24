"""اختبار الشغل الحقيقي بتاع العميل — الاتنين بس:

1) خام ← مصبغة ← جاهز: شراء خام، يروح المصبغة، استلام جزئي، الباقي يفضل عند
   المصبغة، التكلفة بتتحسب على المستلم بس، وبعدها بيع من المخزن.
2) شراء جاهز على طول: أمر شراء منتج جاهز بيدخل المخزن بسعر، وبعدها بيع.

الاختبار بيمشي على الخدمات الحقيقية وعلى PostgreSQL حقيقي، وبيتأكد إن الرصيد
والقيمة والفاتورة مضبوطين في الآخر — يعني المسارين شغالين من أوله لآخره.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import context, dye, purchases, sales, stock_inquiry, stock_value

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def wh_kilos(lot_id, wh_id=1):
    rows = db.query("SELECT kilos FROM stock_balances WHERE lot_id = %s AND "
                    "warehouse_id = %s", (lot_id, wh_id))
    return Decimal(str(rows[0]["kilos"])) if rows else Decimal("0")


db.init_schema()
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(root, "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
admin = auth.login("admin", "admin")
context.set_user(admin)

SUP, CUS, REP, DH, WH = 1, 1, 1, 1, 1

# ================= المسار الأول: خام ← مصبغة ← جاهز =================
raw = purchases.create_purchase("raw", "2026-12-10", SUP, DH, "R-500", "", [
    {"product_id": 1, "color_id": 1, "kilos": 500, "count_tops": 50}])
check("أمر شراء الخام اتحفظ", raw["doc_id"] is not None)
check("الخام بيدخل من غير سعر (شغل المحاسبة)", raw["priced"] is False, raw)

purchases.set_prices(raw["doc_id"],
                     {r["id"]: "60" for r in purchases.lines_with_ids(raw["doc_id"])})
lot = db.query("SELECT * FROM lots WHERE lot_no = %s",
               ("R%04d/1" % raw["sys_no"],))[0]
check("اللوط الخام اتعمل", lot["stage"] == "raw", lot["stage"])
check("اللوط رايح المصبغة", lot["dyehouse_id"] == DH, lot["dyehouse_id"])
check("تكلفة كيلو الخام 60", str(lot["cost_per_kg"]) == "60.0000", lot["cost_per_kg"])
check("الخام مش في المخزن لسه", wh_kilos(lot["id"]) == Decimal("0"))

# استلام 300 من 500: نهائي 270، عدد 30، صباغة 40، تعبئة 25
rec = dye.create_dye_receipt("2026-12-12", DH, WH, "N-1", "", [
    {"lot_id": lot["id"], "raw_kilos": 300, "finished_kilos": 270,
     "count_tops": 30, "dye_price": "40", "pack_price": "25"}])
check("إذن الاستلام اتحفظ", rec["doc_id"] is not None)
check("الباقي عند المصبغة اتسجل", len(rec.get("remainders") or []) == 1,
      rec.get("remainders"))

dyed = db.query("SELECT * FROM lots WHERE id = %s", (lot["id"],))[0]
check("اللوط المستلم بقى مصبوغ", dyed["stage"] == "dyed", dyed["stage"])
check("دخل المخزن 270 كيلو", wh_kilos(lot["id"]) == Decimal("270.000"),
      wh_kilos(lot["id"]))
check("عدد التوب 30", int(dyed["count_tops"]) == 30, dyed["count_tops"])
expect_cost = (Decimal("300") * Decimal("60") + Decimal("300") * Decimal("40")
               + Decimal("30") * Decimal("25")) / Decimal("270")
check("تكلفة الكيلو بعد الصباغة = (خام + صباغة + تعبئة) ÷ النهائي",
      abs(Decimal(str(dyed["cost_per_kg"])) - expect_cost) < Decimal("0.001"),
      f"{dyed['cost_per_kg']} مقابل {expect_cost}")
rem = db.query("SELECT * FROM lots WHERE parent_lot_id = %s", (lot["id"],))
check("الباقي 200 كيلو لسه خام عند المصبغة",
      len(rem) == 1 and Decimal(str(rem[0]["kilos"])) == Decimal("200"), rem)
from app.services import pricing
pricing.set_lot_sale_price(lot["id"], 150)

# البيع من المخزن
inv = sales.create_sale("2026-12-13", CUS, REP, "credit", "S-1", "", [
    {"lot_id": lot["id"], "kilos": 100, "count_tops": 10, "price": 150}],
    warehouse_id=WH)
check("فاتورة البيع اتحفظت", inv["doc_id"] is not None)
check("المخزن نزل لـ170 كيلو", wh_kilos(lot["id"]) == Decimal("170.000"),
      wh_kilos(lot["id"]))
check("الفاتورة بقت فلوس على العميل (بيع آجل)", db.query(
    "SELECT COALESCE(sum(l.debit - l.credit), 0) AS bal "
    "FROM journal_lines l JOIN accounts a ON a.id = l.account_id "
    "WHERE a.party_type = 'customer' AND a.party_id = %s", (CUS,))[0]["bal"] > 0)

# الشاشات بتوري المسار صح
ready_rows = stock_inquiry.rows_for("ready")
check("اللوط ظاهر في رصيد الجاهز",
      any(r["lot_no"] == dyed["lot_no"] for r in ready_rows))
raw_rows = stock_inquiry.rows_for("raw")
check("الباقي ظاهر في رصيد الخام (عند المصبغة)",
      any(str(r["lot_no"]).startswith(dyed["lot_no"] + "#") for r in raw_rows))
val = [r for r in stock_value.lots_with_cost(None, "ready")
       if r["lot_no"] == dyed["lot_no"]][0]
check("قيمة اللوط = 170 × تكلفة الكيلو",
      abs(Decimal(str(val["value"])) - Decimal("170") * expect_cost)
      < Decimal("0.01"), val["value"])
moves = stock_value.cost_movements(lot["id"])
check("حركة التكلفة فيها الشراء والصباغة",
      {"شراء", "استلام مصبغة"} <= {m["source"] for m in moves},
      [m["source"] for m in moves])

# ================= المسار التاني: شراء جاهز على طول =================
ready = purchases.create_purchase("ready", "2026-12-14", SUP, WH, "A-1", "", [
    {"product_id": 2, "color_id": 2, "kilos": 200, "count_tops": 20,
     "sale_price": 130}])
check("أمر شراء الجاهز اتحفظ", ready["doc_id"] is not None)
check("الجاهز بيدخل من غير سعر كمان", ready["priced"] is False)
purchases.set_prices(ready["doc_id"],
                     {r["id"]: "85" for r in purchases.lines_with_ids(ready["doc_id"])})
rlot = db.query("SELECT * FROM lots WHERE lot_no = %s",
                ("P%04d/1" % ready["sys_no"],))[0]
check("الجاهز دخل المخزن على طول", wh_kilos(rlot["id"]) == Decimal("200.000"),
      wh_kilos(rlot["id"]))
check("تكلفة الجاهز 85", str(rlot["cost_per_kg"]) == "85.0000", rlot["cost_per_kg"])

sales.create_sale("2026-12-15", CUS, REP, "cash", "S-2", "", [
    {"lot_id": rlot["id"], "kilos": 50, "count_tops": 5, "price": 130}],
    warehouse_id=WH)
check("بعد البيع فاضل 150 كيلو", wh_kilos(rlot["id"]) == Decimal("150.000"),
      wh_kilos(rlot["id"]))
check("الفاتورة التانية اتسجلت", db.query(
    "SELECT count(*) AS n FROM sales_invoices WHERE serial = 'S-2'")[0]["n"] == 1)
val2 = [r for r in stock_value.lots_with_cost(None, "ready")
        if r["lot_no"] == rlot["lot_no"]][0]
check("قيمة المتبقي = 150 × 85", Decimal(str(val2["value"])) == Decimal("12750.00"),
      val2["value"])

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("المسارين شغالين من أولهم لآخرهم.")
