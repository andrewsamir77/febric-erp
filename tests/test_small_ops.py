"""اختبار العمليات الصغيرة: تحديث الإضافات والتجهيز (35) وتحديث بيانات لوط (36)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import (accounting, audit, context, dye, purchases, selfcheck,
                          small_ops)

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

SUP, DH, WH = 1, 1, 1

# خام 100 كيلو × 60 = 6,000 (اللوط كله بيدخل المصبغة)
raw = purchases.create_purchase("raw", "2026-12-10", SUP, DH, "R-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10}])
purchases.set_prices(raw["doc_id"],
                     {r["id"]: "60" for r in purchases.lines_with_ids(raw["doc_id"])})
raw_lot = db.query("SELECT id FROM lots WHERE lot_no = %s",
                   ("R%04d/1" % raw["sys_no"],))[0]

# استلام مصبغة: 100 خام → 90 جاهز، أجرة صباغة 5 وتعبئة 1
rec = dye.create_dye_receipt("2026-12-11", DH, WH, "N-1", "", [
    {"lot_id": raw_lot["id"], "raw_kilos": 100, "finished_kilos": 90,
     "count_tops": 10}])
line = dye.lines_with_ids(rec["doc_id"])[0]
dye.set_dye_prices(rec["doc_id"], {line["id"]: {"dye_price": "5", "pack_price": "1"}})
cost0 = Decimal(str(db.query("SELECT cost_per_kg FROM lots WHERE id = %s",
                             (raw_lot["id"],))[0]["cost_per_kg"]))
check("تكلفة اللوط بعد التسعير 71.7778", cost0 == Decimal("71.7778"), cost0)
base_1300 = bal("1300")
base_dyer = bal(f"2200-{DH}")
check("مستحق المصبغة 460", base_dyer == Decimal("-460.00"), base_dyer)

# ---------- 1) تحديث الإضافات: +500 ----------
res = small_ops.add_costs("2026-12-12", rec["doc_id"], "تجهيز إضافي",
                          [{"kind": "finishing", "amount": Decimal("500"),
                            "kilos": Decimal("0")}])
check("التحديث اتحفظ", res["doc_id"] is not None)
check("الإضافات 500", Decimal(str(res["added"])) == Decimal("500.00"), res["added"])
cost1 = Decimal(str(db.query("SELECT cost_per_kg FROM lots WHERE id = %s",
                             (raw_lot["id"],))[0]["cost_per_kg"]))
check("تكلفة الكيلو بقت 77.3333 (6,960 ÷ 90)", cost1 == Decimal("77.3333"), cost1)
total1 = Decimal(str(db.query("SELECT total_cost FROM dye_receipt_lines WHERE doc_id = %s",
                              (rec["doc_id"],))[0]["total_cost"]))
check("إجمالي الاستلام بقى 6,960", total1 == Decimal("6960.00"), total1)
check("1300 زاد 500", bal("1300") == base_1300 + Decimal("500.00"), bal("1300"))
check("مستحق المصبغة بقى 1,010",
      bal(f"2200-{DH}") == base_dyer - Decimal("500.00"), bal(f"2200-{DH}"))
reversals = db.query(
    "SELECT count(*) AS n FROM journal_entries WHERE source_type = 'dye_receipts' "
    "AND source_id = %s AND reverses_id IS NOT NULL", (rec["doc_id"],))
check("القيد القديم اتعكس", reversals[0]["n"] >= 1, reversals[0]["n"])

# ---------- 2) تحديث تاني: +200 ----------
res2 = small_ops.add_costs("2026-12-13", rec["doc_id"], "تعبئة زيادة",
                           [{"kind": "packing", "amount": Decimal("200")}])
cost2 = Decimal(str(db.query("SELECT cost_per_kg FROM lots WHERE id = %s",
                             (raw_lot["id"],))[0]["cost_per_kg"]))
check("التحديث التاني 200", Decimal(str(res2["added"])) == Decimal("200.00"))
check("تكلفة الكيلو بقت 79.5556 (7,160 ÷ 90)", cost2 == Decimal("79.5556"), cost2)
check("1300 زاد 200 كمان", bal("1300") == base_1300 + Decimal("700.00"), bal("1300"))

# ---------- 3) الرفض ----------
try:
    small_ops.add_costs("2026-12-13", rec["doc_id"], "", [])
    check("تحديث بدون بنود بيترفض", False)
except Exception as ex:
    check("تحديث بدون بنود بيترفض", "بند تكلفة" in str(ex), str(ex)[:50])
try:
    small_ops.add_costs("2026-12-13", rec["doc_id"], "",
                        [{"kind": "packing", "amount": Decimal("0")}])
    check("بند بمبلغ صفر بيترفض", False)
except Exception as ex:
    check("بند بمبلغ صفر بيترفض", "أكبر من صفر" in str(ex), str(ex)[:50])
raw2 = purchases.create_purchase("raw", "2026-12-12", SUP, DH, "R-2", "", [
    {"product_id": 1, "color_id": 2, "kilos": 50, "count_tops": 5}])
lot2 = db.query("SELECT id FROM lots WHERE lot_no = %s",
                ("R%04d/1" % raw2["sys_no"],))[0]
rec2 = dye.create_dye_receipt("2026-12-12", DH, WH, "N-2", "", [
    {"lot_id": lot2["id"], "raw_kilos": 20, "finished_kilos": 18, "count_tops": 2}])
try:
    small_ops.add_costs("2026-12-13", rec2["doc_id"], "",
                        [{"kind": "packing", "amount": Decimal("10")}])
    check("تحديث على إذن لسه ما اتسعّرش بيترفض", False)
except Exception as ex:
    check("تحديث على إذن لسه ما اتسعّرش بيترفض", "ما اتسعّرش" in str(ex), str(ex)[:60])

check("قايمة التحديثات فيها 2", len(small_ops.updates()) == 2,
      len(small_ops.updates()))
check("بنود التحديث الأول 1", len(small_ops.update_items(res["doc_id"])) == 1)

# ---------- 4) تحديث بيانات لوط ----------
before = db.query("SELECT kilos_available, count_available, cost_per_kg FROM lots "
                  "WHERE id = %s", (raw_lot["id"],))[0]
edit = small_ops.update_lot(raw_lot["id"], 2, "ملاحظة الجرد", "درجة أولى")
check("التعديل اتحفظ", edit["lot_no"] is not None)
after = db.query("SELECT color_id, notes, internal_desc, kilos_available, "
                 "count_available, cost_per_kg FROM lots WHERE id = %s",
                 (raw_lot["id"],))[0]
check("اللون والملاحظات والوصف اتغيروا",
      after["color_id"] == 2 and after["notes"] == "ملاحظة الجرد"
      and after["internal_desc"] == "درجة أولى", dict(after))
check("الكميات والتكلفة ما اتغيروش",
      after["kilos_available"] == before["kilos_available"]
      and after["count_available"] == before["count_available"]
      and after["cost_per_kg"] == before["cost_per_kg"],
      (before["cost_per_kg"], after["cost_per_kg"]))
rows = db.query("SELECT details FROM audit_log WHERE entity = 'lots' AND entity_id = %s "
                "ORDER BY id DESC LIMIT 1", (raw_lot["id"],))
check("سجل التدقيق فيه القديم والجديد",
      bool(rows) and "اللون" in rows[0]["details"] and "→" in rows[0]["details"],
      rows[0]["details"] if rows else None)
try:
    small_ops.update_lot(raw_lot["id"], 2, "ملاحظة الجرد", "درجة أولى")
    check("تعديل من غير تغيير بيترفض", False)
except Exception as ex:
    check("تعديل من غير تغيير بيترفض", "مفيش أي تغيير" in str(ex), str(ex)[:50])

# ---------- 5) التوازن ----------
unbalanced = db.query(
    "SELECT e.id FROM journal_entries e JOIN journal_lines l ON l.entry_id = e.id "
    "GROUP BY e.id HAVING sum(l.debit) <> sum(l.credit)")
check("كل القيود متوازنة", not unbalanced, len(unbalanced))
ok, problems = selfcheck.run()
check("الفحص الذاتي سليم بعد التحديثات", ok, problems[:3])

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
