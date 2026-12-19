"""اختبار إعادة تقييم المخزون (شاشة 31)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import (accounting, audit, context, purchases, revaluation,
                          selfcheck, transfers, users)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def bal(code):
    return Decimal(str(accounting.account_balance(code)))


def wh(lot_id, wh_id=1):
    rows = db.query("SELECT kilos FROM stock_balances WHERE lot_id = %s AND "
                    "warehouse_id = %s", (lot_id, wh_id))
    return Decimal(str(rows[0]["kilos"])) if rows else Decimal("0")


def cost(lot_id):
    return Decimal(str(db.query("SELECT cost_per_kg FROM lots WHERE id = %s",
                                (lot_id,))[0]["cost_per_kg"]))


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
admin = auth.login("admin", "admin")
context.set_user(admin)

purchases.create_purchase("ready", "2026-12-14", 1, 1, "P-1", "",
                          [{"product_id": 1, "color_id": 1, "kilos": 300,
                            "count_tops": 30, "price": "80"}])
lot = db.query("SELECT id FROM lots WHERE lot_no = 'P0001/1'")[0]
base_1300 = bal("1300")
base_5160 = bal("5160")
check("اللوط 300 كيلو بتكلفة 80", cost(lot["id"]) == Decimal("80.0000"), cost(lot["id"]))

res = revaluation.create("2026-12-15", 1, "تقييم ديسمبر",
                         [{"lot_id": lot["id"], "new_cost": Decimal("85")}])
check("إعادة التقييم اتحفظت", res["doc_id"] is not None)
check("الفرق 1,500", Decimal(str(res["value"])) == Decimal("1500.00"), res["value"])
check("تكلفة اللوط بقت 85", cost(lot["id"]) == Decimal("85.0000"), cost(lot["id"]))
check("الكميات ما اتغيرتش", wh(lot["id"]) == Decimal("300.000"), wh(lot["id"]))
check("1300 زاد 1,500", bal("1300") == base_1300 + Decimal("1500.00"), bal("1300"))
check("5160 دائن 1,500", bal("5160") == base_5160 - Decimal("1500.00"), bal("5160"))
line = revaluation.lines(res["doc_id"])[0]
check("السطر: قديمة 80 وجديدة 85",
      Decimal(str(line["old_cost"])) == Decimal("80.0000")
      and Decimal(str(line["new_cost"])) == Decimal("85.0000"), dict(line))
check("السطر: الفرق 1,500", Decimal(str(line["diff_value"])) == Decimal("1500.00"))

res2 = revaluation.create("2026-12-16", 1, "تخفيض التقييم",
                          [{"lot_id": lot["id"], "new_cost": Decimal("82")}])
check("فرق التخفيض -900", Decimal(str(res2["value"])) == Decimal("-900.00"),
      res2["value"])
check("1300 نقص 900", bal("1300") == base_1300 + Decimal("1500.00")
      - Decimal("900.00"), bal("1300"))
check("5160 صافي دائن 600", bal("5160") == base_5160 - Decimal("600.00"), bal("5160"))

try:
    revaluation.create("2026-12-16", 1, "",
                       [{"lot_id": lot["id"], "new_cost": Decimal("0")}])
    check("تكلفة صفر بتترفض", False)
except Exception as ex:
    check("تكلفة صفر بتترفض", "أكبر من صفر" in str(ex), str(ex)[:60])
try:
    revaluation.create("2026-12-16", 1, "", [])
    check("تقييم بدون سطور بيترفض", False)
except Exception as ex:
    check("تقييم بدون سطور بيترفض", "مفيش سطور" in str(ex), str(ex)[:60])
try:
    revaluation.create("2026-12-16", 1, "",
                       [{"lot_id": lot["id"], "new_cost": Decimal("82")}])
    check("تقييم بنفس التكلفة بيترفض", False)
except Exception as ex:
    check("تقييم بنفس التكلفة بيترفض", "زي ما هي" in str(ex), str(ex)[:60])

transfers.create_warehouse_transfer("2026-12-16", 1, 2, "T-1", "",
                                    [{"lot_id": lot["id"], "kilos": Decimal("100"),
                                      "count_tops": 10}])
sub = db.query("SELECT id FROM lots WHERE lot_no = 'P0001/1#1'")[0]
check("التحويل الجزئي عمل لوط فرعي 100 كيلو في المخزن التاني",
      wh(sub["id"], 2) == Decimal("100.000"), wh(sub["id"], 2))
check("اللوط الأصلي بقى 200 كيلو", wh(lot["id"]) == Decimal("200.000"),
      wh(lot["id"]))
res3 = revaluation.create("2026-12-16", 1, "تقييم بعد التحويل",
                          [{"lot_id": lot["id"], "new_cost": Decimal("90")},
                           {"lot_id": sub["id"], "new_cost": Decimal("90")}])
check("الفرق 2,400 على اللوطين (200 + 100 كيلو)",
      Decimal(str(res3["value"])) == Decimal("2400.00"), res3["value"])
check("عدد سطور المستند 2", res3["lines"] == 2, res3["lines"])
check("تكلفة اللوطين بقت 90",
      cost(lot["id"]) == Decimal("90.0000") and cost(sub["id"]) == Decimal("90.0000"),
      (cost(lot["id"]), cost(sub["id"])))
check("الكميات زي ما هي في المخزنين",
      wh(lot["id"]) == Decimal("200.000") and wh(sub["id"], 2) == Decimal("100.000"),
      (wh(lot["id"]), wh(sub["id"], 2)))

rid = users.create_role("مخزن بدون تقييم")
users.save_role_full(rid, "مخزن بدون تقييم", True, [("po_ready", True, True)])
users.save_user(None, "keeper_rev", "مخزن بدون تقييم", rid, True, "123456")
context.set_user(auth.login("keeper_rev", "123456"))
try:
    revaluation.create("2026-12-16", 1, "",
                       [{"lot_id": lot["id"], "new_cost": Decimal("95")}])
    check("مستخدم من غير صلاحية التقييم بيترفض", False)
except Exception as ex:
    check("مستخدم من غير صلاحية التقييم بيترفض", "مش مسموح" in str(ex), str(ex)[:60])
context.set_user(admin)

docs = revaluation.documents()
check("التقييمات المحفوظة 3", len(docs) == 3, len(docs))
check("قيمة المستند الأخير 2,400", Decimal(str(docs[0]["total_value"]))
      == Decimal("2400.00"), docs[0]["total_value"])
audit_rows = [r for r in audit.recent(200) if r["entity"] == "revaluations"]
check("التقييم مسجل في سجل التدقيق", len(audit_rows) >= 3, len(audit_rows))
unbalanced = db.query(
    "SELECT e.id FROM journal_entries e JOIN journal_lines l ON l.entry_id = e.id "
    "GROUP BY e.id HAVING sum(l.debit) <> sum(l.credit)")
check("كل القيود متوازنة", not unbalanced, len(unbalanced))
ok, problems = selfcheck.run()
check("الفحص الذاتي سليم بعد التقييم", ok, problems[:3])

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
