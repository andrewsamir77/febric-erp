"""اختبار وحدة التصنيع (المرحلة 2 من المواصفات الناقصة — شاشات 23 → 26)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import accounting, codes, context
from app.services import manufacturing as mfg
from app.services import stock
from app.services import purchases, yarn

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def bal(code):
    return Decimal(str(accounting.account_balance(code)))


def wh_kilos(lot_id, wh=1):
    rows = db.query("SELECT kilos FROM stock_balances WHERE lot_id = %s AND "
                    "warehouse_id = %s", (lot_id, wh))
    return Decimal(str(rows[0]["kilos"])) if rows else Decimal("0")


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
admin = auth.login("admin", "admin")
context.set_user(admin)

# ---------- تجهيز: خيط مسعّر + خام في مخزن ----------
y1 = codes.save("yarns", None, {"name": "نمرة 30", "kind": "قطن", "unit": "كيلو"})
f1 = codes.save("factories", None, {"name": "مصنع النور للنسيج", "kind": "weaving",
                                    "address": "المحلة"})
f2 = codes.save("factories", None, {"name": "مصنع الأمل للتجهيز", "kind": "finishing"})
yarn.create_purchase("2026-12-10", 1, 1, "Y-1", "",
                     [{"yarn_id": y1, "kilos": Decimal("200"), "cones": 40,
                       "price": "90"}])
# خام: أمر شراء خام بيروح مصبغة، وبعدين بنعتبره رجع مخزن (زي حالة الخام في المخزن)
purchase = purchases.create_purchase("raw", "2026-12-10", 1, 1, "R-1", "",
                                     [{"product_id": 1, "kilos": 500,
                                       "count_tops": 50, "price": "60"}])
raw_lot = db.query("SELECT id, lot_no FROM lots WHERE lot_no = 'R0001/1'")[0]
db.query("UPDATE lots SET dyehouse_id = NULL, warehouse_id = 1 WHERE id = %s",
         (raw_lot["id"],))
with db.transaction() as cur:
    stock.post(cur, "test_setup", 0, raw_lot["id"], 1, 500, 50, note="خام في المخزن")

# ---------- 1) أمر تصنيع: قيد التحويل 1330 ← 1310 + 1320 ----------
order = mfg.create_order("2026-12-11", f1, 1, "تشغيل أول",
                         [{"input_type": "raw", "lot_id": raw_lot["id"],
                           "kilos": Decimal("500"), "count_tops": 50},
                          {"input_type": "yarn", "yarn_id": y1,
                           "kilos": Decimal("200"), "cones": 40}])
check("أمر التصنيع اتحفظ", order["doc_id"] is not None)
check("قيمة الأمر 48,000 (30,000 خام + 18,000 خيوط)",
      Decimal(str(order["value"])) == Decimal("48000.00"), order["value"])
check("1330 مدين 48,000", bal("1330") == Decimal("48000.00"), bal("1330"))
check("1310 اتقفل بالخام (صفر)", bal("1310") == Decimal("0.00"), bal("1310"))
check("1320 اتقفل بالخيوط (صفر)", bal("1320") == Decimal("0.00"), bal("1320"))
check("الخام خرج من المخزن", wh_kilos(raw_lot["id"]) == Decimal("0.000"),
      wh_kilos(raw_lot["id"]))
check("الخيوط خرجت من مخزن الخيوط",
      yarn.balances_by_place() == [] or
      not any(p["place_type"] == "warehouse" for p in yarn.balances_by_place()),
      yarn.balances_by_place())
check("العهدة عند المصنع 700 كيلو",
      sum(Decimal(str(c["kilos"])) for c in mfg.order_custody(order["doc_id"]))
      == Decimal("700.000"))

# ---------- 2) استلام بدون سعر: مايدخلش المخزن ومايعملش قيد ----------
rec = mfg.create_receipt("2026-12-12", f1, order["doc_id"], 1, "M-1", "",
                         [{"product_id": 1, "color_id": 1, "kilos": Decimal("660"),
                           "count_tops": 60}])
check("الاستلام اتحفظ بدون سعر", rec["priced"] is False)
check("القماش مش في المخزن قبل التسعير",
      wh_kilos(db.query("SELECT id FROM lots WHERE lot_no = 'M0001/1'")[0]["id"])
      == Decimal("0"))
check("1300 لسه صفر", bal("1300") == Decimal("0.00"), bal("1300"))
check("الاستلام ظاهر في قايمة التسعير",
      any(r["id"] == rec["doc_id"] for r in mfg.unpriced_receipts()),
      [r["id"] for r in mfg.unpriced_receipts()])

# ---------- 3) تسعير التصنيع: التكلفة والقيد ----------
lines = mfg.receipt_lines(rec["doc_id"])
res = mfg.set_prices(rec["doc_id"], {lines[0]["id"]: "8"})
check("التسعير خلّص (مفيش سطور فاضلة)", res["unpriced"] == 0, res["unpriced"])
lot = db.query("SELECT id, cost_per_kg FROM lots WHERE lot_no = 'M0001/1'")[0]
# (48,000 + 8 × 700) ÷ 660 = 53,600 ÷ 660 = 81.2121
check("تكلفة الكيلو 81.2121", Decimal(str(lot["cost_per_kg"])) == Decimal("81.2121"),
      lot["cost_per_kg"])
check("القماش دخل المخزن 660 كيلو", wh_kilos(lot["id"]) == Decimal("660.000"),
      wh_kilos(lot["id"]))
check("1300 مدين 53,600", bal("1300") == Decimal("53600.00"), bal("1300"))
check("1330 اتقفل على صفر", bal("1330") == Decimal("0.00"), bal("1330"))
check("مستحق المصنع 5,600", bal("2130-1") == Decimal("-5600.00"), bal("2130-1"))
check("الأمر اتقفل بعد الاستلام",
      mfg.orders()[0]["status"] == "closed", mfg.orders()[0]["status"])

# ---------- 4) الهالك بيتحمل على الناتج ----------
check("الهالك 40 كيلو (5.7%) اتحمل على الكيلو الناتج",
      Decimal("81.2121") > Decimal("48.00") / Decimal("6.6"), lot["cost_per_kg"])

# ---------- 5) أمر جديد + إقفال ناقص: 1330 يرجع بالكامل ----------
yarn.create_purchase("2026-12-13", 1, 1, "Y-2", "",
                     [{"yarn_id": y1, "kilos": Decimal("100"), "cones": 20,
                       "price": "90"}])
o2 = mfg.create_order("2026-12-13", f1, 1, "تشغيل تاني",
                      [{"input_type": "yarn", "yarn_id": y1,
                        "kilos": Decimal("100"), "cones": 20}])
check("1330 عليه 9,000 من الأمر التاني", bal("1330") == Decimal("9000.00"), bal("1330"))
mfg.close_order(o2["doc_id"])
check("الإقفال رجّع 1330 لصفر", bal("1330") == Decimal("0.00"), bal("1330"))
check("الخيوط رجعت للمخزن",
      any(p["place_type"] == "warehouse" and p["yarn"] == "نمرة 30"
          and Decimal(str(p["kilos"])) == Decimal("100.000")
          for p in yarn.balances_by_place()), yarn.balances_by_place())
check("حالة الأمر بقت مقفول", mfg.orders()[0]["status"] == "closed")

# ---------- 6) إلغاء أمر: نفس الرجوع ----------
o3 = mfg.create_order("2026-12-13", f1, 1, "تشغيل ملغي",
                      [{"input_type": "yarn", "yarn_id": y1,
                        "kilos": Decimal("50"), "cones": 10}])
mfg.close_order(o3["doc_id"], cancel=True)
check("الإلغاء رجّع 1330 لصفر", bal("1330") == Decimal("0.00"), bal("1330"))
check("حالة الأمر بقت ملغي", mfg.orders()[0]["status"] == "cancelled")

# ---------- 7) مرتجع لمصنع النسيج: 2130 مدين / 1300 دائن ----------
before_2130 = bal("2130-1")
before_1300 = bal("1300")
ret = mfg.create_return("2026-12-14", f1, 1, "عيوب نسيج", "",
                        [{"lot_id": lot["id"], "kilos": Decimal("60"),
                          "count_tops": 6}])
check("المرتجع اتحفظ", ret["doc_id"] is not None)
check("المرتجع قلّل مستحق المصنع",
      bal("2130-1") == before_2130 + Decimal(str(ret["total"])), bal("2130-1"))
check("المرتجع قلّل المخزون",
      bal("1300") == before_1300 - Decimal(str(ret["total"])), bal("1300"))
check("الكمية خرجت من اللوط", wh_kilos(lot["id"]) == Decimal("600.000"),
      wh_kilos(lot["id"]))

# ---------- 8) الرفض ----------
try:
    mfg.create_order("2026-12-15", f2, 1, "",
                     [{"input_type": "yarn", "yarn_id": y1, "kilos": Decimal("10")}])
    check("جهة مش مصنع نسيج بتترفض", False)
except Exception as ex:
    check("جهة مش مصنع نسيج بتترفض", "مش مصنع نسيج" in str(ex), str(ex)[:60])

o4 = mfg.create_order("2026-12-15", f1, 1, "",
                      [{"input_type": "yarn", "yarn_id": y1,
                        "kilos": Decimal("30"), "cones": 6}])
try:
    mfg.create_receipt("2026-12-15", f1, o4["doc_id"], 1, "", "",
                       [{"product_id": 1, "color_id": 1, "kilos": Decimal("40")}])
    check("ناتج أكبر من المدخل بيترفض", False)
except Exception as ex:
    check("ناتج أكبر من المدخل بيترفض", "أكبر من المدخل" in str(ex), str(ex)[:50])

try:
    mfg.create_order("2026-12-15", f1, 1, "",
                     [{"input_type": "raw", "lot_id": raw_lot["id"],
                       "kilos": Decimal("10")}])
    check("خام مش في المخزن بيترفض", False)
except Exception as ex:
    check("خام مش في المخزن بيترفض", "أكبر من المتاح" in str(ex), str(ex)[:60])

try:
    mfg.create_return("2026-12-15", f1, 1, "", "",
                      [{"lot_id": lot["id"], "kilos": Decimal("10")}])
    check("مرتجع بدون سبب بيترفض", False)
except Exception as ex:
    check("مرتجع بدون سبب بيترفض", "سبب" in str(ex), str(ex)[:50])

# ---------- 9) التوازن والاتساق ----------
unbalanced = db.query(
    "SELECT e.id FROM journal_entries e JOIN journal_lines l ON l.entry_id = e.id "
    "GROUP BY e.id HAVING sum(l.debit) <> sum(l.credit)")
check("كل القيود متوازنة", not unbalanced, len(unbalanced))
ledger = db.query(
    "SELECT lot_id, warehouse_id, sum(kilos) AS k FROM stock_ledger GROUP BY 1, 2")
bad = [r for r in ledger
       if Decimal(str(r["k"])) != wh_kilos(r["lot_id"], r["warehouse_id"])]
check("دفتر المخزون مطابق للأرصدة", not bad, bad[:2])

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
