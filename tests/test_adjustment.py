"""اختبار تسوية المخزون (شاشة 30)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import accounting, adjustment, context, purchases, selfcheck, users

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


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
admin = auth.login("admin", "admin")
context.set_user(admin)

# قماش جاهز: 300 كيلو × 100 = 30,000
purchases.create_purchase("ready", "2026-12-14", 1, 1, "P-1", "",
                          [{"product_id": 1, "color_id": 1, "kilos": 300,
                            "count_tops": 30, "price": "100"}])
lot = db.query("SELECT id, cost_per_kg FROM lots WHERE lot_no = 'P0001/1'")[0]
base_1300 = bal("1300")
base_5150 = bal("5150")
check("اللوط الجاهز 300 كيلو × 100", wh(lot["id"]) == Decimal("300.000"), wh(lot["id"]))

# ---------- 1) السبب إجباري ----------
try:
    adjustment.create("2026-12-15", 1, "decrease", "", "", "",
                      [{"lot_id": lot["id"], "kilos": Decimal("1")}])
    check("تسوية بدون سبب بتترفض", False)
except Exception as ex:
    check("تسوية بدون سبب بتترفض", "إجباري" in str(ex), str(ex)[:60])
try:
    adjustment.create("2026-12-15", 1, "decrease", "other", "  ", "",
                      [{"lot_id": lot["id"], "kilos": Decimal("1")}])
    check("سبب «أخرى» بدون نص بيترفض", False)
except Exception as ex:
    check("سبب «أخرى» بدون نص بيترفض", "اكتب سبب" in str(ex), str(ex)[:60])

# ---------- 2) نقص 1.5 كيلو ----------
dec = adjustment.create("2026-12-15", 1, "decrease", "stocktake", "جرد 15/12", "",
                        [{"lot_id": lot["id"], "kilos": Decimal("1.5"),
                          "count_tops": 0}])
check("تسوية النقص اتحفظت", dec["doc_id"] is not None)
check("الرصيد بقى 298.5", wh(lot["id"]) == Decimal("298.500"), wh(lot["id"]))
check("قيمة النقص 150", Decimal(str(dec["value"])) == Decimal("150.00"), dec["value"])
check("القيد: 5150 مدين 150", bal("5150") == base_5150 + Decimal("150.00"),
      bal("5150"))
check("القيد: 1300 نقص 150", bal("1300") == base_1300 - Decimal("150.00"), bal("1300"))
move = db.query("SELECT kilos, doc_type FROM stock_ledger WHERE doc_type = 'adjustment' "
                "ORDER BY id DESC LIMIT 1")[0]
check("حركة المخزون من نوع adjustment بالسالب",
      move["doc_type"] == "adjustment" and Decimal(str(move["kilos"])) == Decimal("-1.500"),
      move)
check("النقص مابيغيّرش تكلفة اللوط",
      Decimal(str(db.query("SELECT cost_per_kg FROM lots WHERE id = %s",
                           (lot["id"],))[0]["cost_per_kg"])) == Decimal("100.0000"))
line = adjustment.lines(dec["doc_id"])[0]
check("سطر النقص: كيلو وقيمة", Decimal(str(line["kilos"])) == Decimal("1.500")
      and Decimal(str(line["value"])) == Decimal("150.00"), dict(line))

# ---------- 3) الرفض: نقص أكبر من المتاح (لغير الأدمن) ----------
rid_k = users.create_role("أمين تسوية")
users.save_role_full(rid_k, "أمين تسوية", True, [("stock_adjustment", True, True)])
users.save_user(None, "keeper_adj_ok", "أمين تسوية", rid_k, True, "123456")
context.set_user(auth.login("keeper_adj_ok", "123456"))
try:
    adjustment.create("2026-12-15", 1, "decrease", "stocktake", "", "",
                      [{"lot_id": lot["id"], "kilos": Decimal("5000")}])
    check("نقص أكبر من المتاح بيترفض", False)
except Exception as ex:
    check("نقص أكبر من المتاح بيترفض", "أكبر من المتاح" in str(ex), str(ex)[:60])
try:
    adjustment.create("2026-12-15", 2, "decrease", "stocktake", "", "",
                      [{"lot_id": lot["id"], "kilos": Decimal("1")}])
    check("تسوية لوط مش في المخزن بترفض", False)
except Exception as ex:
    check("تسوية لوط مش في المخزن بترفض", "أكبر من المتاح" in str(ex), str(ex)[:60])
context.set_user(admin)

# ---------- 4) زيادة 10 كيلو بتكلفة اللوط ----------
inc = adjustment.create("2026-12-16", 1, "increase", "stocktake", "جرد لقى زيادة", "",
                        [{"lot_id": lot["id"], "kilos": Decimal("10"),
                          "count_tops": 1}])
check("الرصيد بقى 308.5", wh(lot["id"]) == Decimal("308.500"), wh(lot["id"]))
check("قيمة الزيادة 1,000", Decimal(str(inc["value"])) == Decimal("1000.00"), inc["value"])
check("القيد: 1300 رجع 1,000", bal("1300") == base_1300 - Decimal("150.00")
      + Decimal("1000.00"), bal("1300"))
check("القيد: 5150 رصيدها 150 مدين − 1,000 دائن",
      bal("5150") == base_5150 - Decimal("850.00"), bal("5150"))
check("الزيادة مابيغيّرش تكلفة اللوط",
      Decimal(str(db.query("SELECT cost_per_kg FROM lots WHERE id = %s",
                           (lot["id"],))[0]["cost_per_kg"])) == Decimal("100.0000"))

# ---------- 5) الرفض: زيادة بتكلفة مختلفة ----------
try:
    adjustment.create("2026-12-16", 1, "increase", "stocktake", "", "",
                      [{"lot_id": lot["id"], "kilos": Decimal("5"),
                        "cost_per_kg": Decimal("120")}])
    check("زيادة بتكلفة مختلفة بترفض", False)
except Exception as ex:
    check("زيادة بتكلفة مختلفة بترفض", "إعادة تقييم" in str(ex), str(ex)[:80])

# ---------- 6) القايمة والسطور ----------
docs = adjustment.documents()
check("التسويات المحفوظة اتنين", len(docs) == 2, len(docs))
check("النوع والسبب محفوظين", docs[1]["kind"] == "decrease"
      and docs[1]["reason_code"] == "stocktake", dict(docs[1]))
check("الأرقام الآلية بتزيد بالترتيب", docs[0]["sys_no"] > docs[1]["sys_no"],
      (docs[1]["sys_no"], docs[0]["sys_no"]))
check("السبب بالعربي", adjustment.reason_label("damage") == "تلف")
check("قايمة الأسباب فيها ستة", len(adjustment.reasons()) == 6)

# ---------- 7) الصلاحيات ----------
rid = users.create_role("مخزن بدون تسوية")
users.save_role_full(rid, "مخزن بدون تسوية", False, [("po_ready", True, True)])
users.save_user(None, "keeper_adj", "مخزن بدون تسوية", rid, True, "123456")
context.set_user(auth.login("keeper_adj", "123456"))
try:
    adjustment.create("2026-12-16", 1, "decrease", "stocktake", "", "",
                      [{"lot_id": lot["id"], "kilos": Decimal("1")}])
    check("مستخدم من غير صلاحية التسوية بيترفض", False)
except Exception as ex:
    check("مستخدم من غير صلاحية التسوية بيترفض", "مش مسموح" in str(ex), str(ex)[:60])
context.set_user(admin)

# ---------- 8) التوازن والفحص الذاتي ----------
unbalanced = db.query(
    "SELECT e.id FROM journal_entries e JOIN journal_lines l ON l.entry_id = e.id "
    "GROUP BY e.id HAVING sum(l.debit) <> sum(l.credit)")
check("كل القيود متوازنة", not unbalanced, len(unbalanced))
ledger = db.query("SELECT lot_id, warehouse_id, sum(kilos) AS k FROM stock_ledger "
                  "GROUP BY 1, 2")
bad = [r for r in ledger if Decimal(str(r["k"])) != wh(r["lot_id"], r["warehouse_id"])]
check("دفتر المخزون مطابق للأرصدة", not bad, bad[:2])
ok, problems = selfcheck.run()
check("الفحص الذاتي سليم بعد التسويات", ok, problems[:3])

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
