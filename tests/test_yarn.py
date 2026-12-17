"""اختبار مخزن الخيوط (المرحلة 1 من المواصفات الناقصة)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import accounting, codes, context, yarn

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def bal(code):
    return Decimal(str(accounting.account_balance(code)))


def kilos(yarn_id, place_type, place_id):
    rows = db.query("SELECT kilos, cones FROM yarn_balances WHERE yarn_id = %s "
                    "AND place_type = %s AND place_id = %s",
                    (yarn_id, place_type, place_id))
    return (Decimal(str(rows[0]["kilos"])), int(rows[0]["cones"])) if rows \
        else (Decimal("0"), 0)


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
admin = auth.login("admin", "admin")
context.set_user(admin)

# ---------- 1) التكويد ----------
y1 = codes.save("yarns", None, {"name": "نمرة 30", "kind": "قطن", "unit": "كيلو"})
y2 = codes.save("yarns", None, {"name": "نمرة 40", "kind": "بوليستر", "unit": "كيلو"})
check("الخيط اتضاف", y1 is not None and y2 is not None)
try:
    codes.save("yarns", None, {"name": "نمرة 30", "kind": "قطن"})
    check("النمرة المكررة بتترفض", False)
except Exception as ex:
    check("النمرة المكررة بتترفض", "موجود" in str(ex), str(ex)[:40])
f1 = codes.save("factories", None, {"name": "مصنع النور للنسيج", "kind": "weaving",
                                    "address": "المحلة"})
check("جهة التصنيع اتضافت", f1 is not None)
check("جهات التصنيع بالنوع", len(yarn.factories(kind="weaving")) >= 1)

# ---------- 2) شراء بدون سعر: مايدخلش المخزن ولا يعمل قيد ----------
p1 = yarn.create_purchase("2026-12-17", 1, 1, "Y-1", "", [
    {"yarn_id": y1, "kilos": Decimal("500"), "cones": 100}])
check("وارد الخيوط اتحفظ", p1["doc_id"] is not None and p1["priced"] is False)
check("الخيط غير المسعّر مش في المخزن", kilos(y1, "warehouse", 1) == (Decimal("0"), 0),
      kilos(y1, "warehouse", 1))
check("مفيش قيد قبل التسعير", bal("1320") == Decimal("0.00"), bal("1320"))
check("المستند ظاهر في قايمة التسعير",
      any(r["id"] == p1["doc_id"] for r in yarn.unpriced_docs()),
      [r["id"] for r in yarn.unpriced_docs()])

# ---------- 3) التسعير: دخول المخزن + قيد 1320/2100 ----------
lines = yarn.purchase_lines(p1["doc_id"])
res = yarn.set_prices(p1["doc_id"], {lines[0]["id"]: "95"})
check("بعد التسعير مفيش سطور فاضلة", res["unpriced"] == 0, res["unpriced"])
check("الخيط دخل المخزن 500 كيلو / 100 كونة",
      kilos(y1, "warehouse", 1) == (Decimal("500.000"), 100), kilos(y1, "warehouse", 1))
check("قيد الشراء 47,500 على مخزون الخيوط",
      bal("1320") == Decimal("47500.00"), bal("1320"))
check("المورد بقى دائن 47,500", bal("2100-1") == Decimal("-47500.00"), bal("2100-1"))

# ---------- 4) صرف للتصنيع: بدون قيد ----------
before_1320 = bal("1320")
yarn.create_move("issue", "2026-12-17", f1, 1, "Y-2", "",
                 [{"yarn_id": y1, "kilos": Decimal("300"), "cones": 60}])
check("المخزن نزل لـ 200", kilos(y1, "warehouse", 1)[0] == Decimal("200.000"),
      kilos(y1, "warehouse", 1))
check("العهدة عند المصنع 300", kilos(y1, "factory", f1)[0] == Decimal("300.000"),
      kilos(y1, "factory", f1))
check("الصرف ما عملش قيد", bal("1320") == before_1320, (before_1320, bal("1320")))

# ---------- 5) صرف أكتر من المتاح بيترفض ----------
try:
    yarn.create_move("issue", "2026-12-17", f1, 1, "Y-3", "",
                     [{"yarn_id": y1, "kilos": Decimal("600")}])
    check("صرف أكتر من المتاح بيترفض", False)
except Exception as ex:
    check("صرف أكتر من المتاح بيترفض", "أكبر من المتاح" in str(ex), str(ex)[:60])
check("الرفض ما غيّرش الرصيد", kilos(y1, "warehouse", 1)[0] == Decimal("200.000"),
      kilos(y1, "warehouse", 1))

# ---------- 6) مرتجع من التصنيع ----------
yarn.create_move("return", "2026-12-17", f1, 1, "Y-4", "",
                 [{"yarn_id": y1, "kilos": Decimal("100"), "cones": 20}])
check("المرتجع رجّع 100 للمخزن", kilos(y1, "warehouse", 1)[0] == Decimal("300.000"),
      kilos(y1, "warehouse", 1))
check("العهدة بقت 200", kilos(y1, "factory", f1)[0] == Decimal("200.000"),
      kilos(y1, "factory", f1))
try:
    yarn.create_move("return", "2026-12-17", f1, 1, "Y-5", "",
                     [{"yarn_id": y1, "kilos": Decimal("900")}])
    check("مرتجع أكتر من العهدة بيترفض", False)
except Exception as ex:
    check("مرتجع أكتر من العهدة بيترفض", "أكبر من المتاح" in str(ex), str(ex)[:50])

# ---------- 7) الخيط الموقوف ----------
codes.toggle("yarns", y2)
try:
    yarn.create_move("issue", "2026-12-17", f1, 1, "Y-6", "",
                     [{"yarn_id": y2, "kilos": Decimal("10")}])
    check("الخيط الموقوف بيترفض", False)
except Exception as ex:
    check("الخيط الموقوف بيترفض", "موقوف" in str(ex), str(ex)[:50])
try:
    yarn.create_purchase("2026-12-17", 1, 1, "Y-7", "",
                         [{"yarn_id": y2, "kilos": Decimal("10")}])
    check("شراء خيط موقوف بيترفض", False)
except Exception as ex:
    check("شراء خيط موقوف بيترفض", "موقوف" in str(ex), str(ex)[:50])

# ---------- 8) الرصيد ----------
rows = {r["name"]: r for r in yarn.balances()}
check("رصيد الخيط: 300 في المخزن و200 عهدة",
      rows["نمرة 30"]["warehouse_kilos"] == Decimal("300.000")
      and rows["نمرة 30"]["factory_kilos"] == Decimal("200.000"), rows["نمرة 30"])
check("إجمالي 500 كيلو", rows["نمرة 30"]["total_kilos"] == Decimal("500.000"),
      rows["نمرة 30"]["total_kilos"])
check("متوسط التكلفة 95", Decimal(str(rows["نمرة 30"]["avg_cost"])) == Decimal("95"),
      rows["نمرة 30"]["avg_cost"])
check("قيمة الرصيد 47,500",
      Decimal(str(rows["نمرة 30"]["value"])) == Decimal("47500.00"),
      rows["نمرة 30"]["value"])
places = yarn.balances_by_place()
check("تفصيل الأماكن فيه المخزن والعهدة", len(places) == 2, len(places))

# ---------- 9) الصلاحيات: أمين المخزن مايشوفش القيمة ----------
from app.services import users as users_svc
rid = db.query("SELECT id FROM roles WHERE name = 'أمين مخزن'")[0]["id"]
if not db.query("SELECT 1 FROM users WHERE username = 'keeper_yarn'"):
    users_svc.save_user(None, "keeper_yarn", "أمين خيوط", rid, True, "123456")
context.set_user(auth.login("keeper_yarn", "123456"))
keeper_rows = yarn.balances()
check("أمين المخزن بيشوف الكيلو", keeper_rows[0]["warehouse_kilos"] is not None)
check("أمين المخزن مايشوفش القيمة",
      "value" not in keeper_rows[0] or keeper_rows[0].get("value") in (None, ""),
      keeper_rows[0].get("value"))
context.set_user(admin)

# ---------- 10) توازن القيود ----------
unbalanced = db.query(
    "SELECT e.id FROM journal_entries e JOIN journal_lines l ON l.entry_id = e.id "
    "GROUP BY e.id HAVING sum(l.debit) <> sum(l.credit)")
check("كل القيود متوازنة", not unbalanced, len(unbalanced))

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
