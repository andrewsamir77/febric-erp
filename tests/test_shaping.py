"""اختبار التشكيل (شاشات 28-29)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import accounting, codes, context, purchases, shaping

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

# قماش جاهز في المخزن: 300 كيلو × 100 = 30,000
purchases.create_purchase("ready", "2026-12-14", 1, 1, "P-1", "",
                          [{"product_id": 1, "color_id": 1, "kilos": 300,
                            "count_tops": 30, "price": "100"}])
lot = db.query("SELECT id, cost_per_kg FROM lots WHERE lot_no = 'P0001/1'")[0]
check("اللوط الجاهز في المخزن 300 كيلو", wh(lot["id"]) == Decimal("300.000"),
      wh(lot["id"]))
f1 = codes.save("factories", None, {"name": "مصنع الأمل للتجهيز", "kind": "shaping"})

# ---------- 1) إرسال للتشكيل: بدون قيد ----------
before_1300 = bal("1300")
before_entries = db.query("SELECT count(*) AS n FROM journal_entries")[0]["n"]
send = shaping.create_send("2026-12-15", f1, 1, "تشكيل دفعة أولى",
                           [{"lot_id": lot["id"], "kilos": Decimal("200"),
                             "count_tops": 20}])
check("إذن الإرسال اتحفظ", send["doc_id"] is not None)
check("القماش خرج من المخزن", wh(lot["id"]) == Decimal("100.000"), wh(lot["id"]))
check("العهدة عند المشكّل 200 كيلو",
      Decimal(str(shaping.send_custody(send["doc_id"])[0]["kilos"])) == Decimal("200.000"))
check("الإرسال ما كتبش قيد",
      db.query("SELECT count(*) AS n FROM journal_entries")[0]["n"] == before_entries)
check("رصيد 1300 زي ما هو", bal("1300") == before_1300, (before_1300, bal("1300")))

# ---------- 2) استلام بدون سعر ----------
rec = shaping.create_receipt("2026-12-16", f1, send["doc_id"], 1, "S-1", "",
                             [{"lot_id": lot["id"], "kilos": Decimal("190"),
                               "count_tops": 19}])
check("الاستلام بدون سعر اتحفظ", rec["priced"] is False)
check("الراجع مش في المخزن قبل التسعير", wh(lot["id"]) == Decimal("100.000"),
      wh(lot["id"]))
check("الاستلام في قايمة التسعير",
      any(r["id"] == rec["doc_id"] for r in shaping.unpriced_receipts()))

# ---------- 3) تسعير التشكيل ----------
lines = shaping.receipt_lines(rec["doc_id"])
res = shaping.set_prices(rec["doc_id"], {lines[0]["id"]: "5"})
check("التسعير خلّص", res["unpriced"] == 0, res["unpriced"])
# قيمة المرسل 200 × 100 = 20,000 + أجرة 200 × 5 = 1,000 → 21,000 ÷ 190 = 110.5263
cost = Decimal(str(db.query("SELECT cost_per_kg FROM lots WHERE id = %s",
                            (lot["id"],))[0]["cost_per_kg"]))
check("تكلفة الكيلو 110.5263", cost == Decimal("110.5263"), cost)
check("الراجع دخل المخزن 290 كيلو", wh(lot["id"]) == Decimal("290.000"), wh(lot["id"]))
# 100 كيلو من نفس اللوط فضلت في المخزن، وتكلفة اللوط بقت 110.5263 بعد التشكيل،
# فقيمتها زادت 100 × 10.5263 = 1,052.63 واتقيدت كفرق تقييم علشان الدفاتر تفضل مطابقة
check("القيد: 1300 زاد بأجرة التشكيل + فرق تقييم الباقي",
      bal("1300") == before_1300 + Decimal("1000.00") + Decimal("1052.63"),
      (before_1300, bal("1300")))
check("مستحق المشكّل 1,000", bal(f"2130-{f1}") == Decimal("-1000.00"), bal(f"2130-{f1}"))
check("إذن الإرسال اتقفل", shaping.sends()[0]["status"] == "closed",
      shaping.sends()[0]["status"])

# ---------- 4) إقفال ناقص يرجّع العهدة ----------
send2 = shaping.create_send("2026-12-16", f1, 1, "دفعة تانية",
                            [{"lot_id": lot["id"], "kilos": Decimal("50")}])
check("الخروج التاني تمام", wh(lot["id"]) == Decimal("240.000"), wh(lot["id"]))
shaping.close_send(send2["doc_id"])
check("الإقفال رجّع الـ50", wh(lot["id"]) == Decimal("290.000"), wh(lot["id"]))

# ---------- 5) الرفض ----------
send3 = shaping.create_send("2026-12-16", f1, 1, "",
                            [{"lot_id": lot["id"], "kilos": Decimal("100")}])
try:
    shaping.create_receipt("2026-12-16", f1, send3["doc_id"], 1, "", "",
                           [{"lot_id": lot["id"], "kilos": Decimal("150")}])
    check("راجع أكبر من المرسل بيترفض", False)
except Exception as ex:
    check("راجع أكبر من المرسل بيترفض", "أكبر من المرسل" in str(ex), str(ex)[:50])
try:
    shaping.create_send("2026-12-16", f1, 1, "",
                        [{"lot_id": lot["id"], "kilos": Decimal("5000")}])
    check("إرسال أكتر من المتاح بيترفض", False)
except Exception as ex:
    check("إرسال أكتر من المتاح بيترفض", "أكبر من المتاح" in str(ex), str(ex)[:50])

# ---------- 6) التوازن ----------
unbalanced = db.query(
    "SELECT e.id FROM journal_entries e JOIN journal_lines l ON l.entry_id = e.id "
    "GROUP BY e.id HAVING sum(l.debit) <> sum(l.credit)")
check("كل القيود متوازنة", not unbalanced, len(unbalanced))
ledger = db.query("SELECT lot_id, warehouse_id, sum(kilos) AS k FROM stock_ledger "
                  "GROUP BY 1, 2")
bad = [r for r in ledger if Decimal(str(r["k"])) != wh(r["lot_id"], r["warehouse_id"])]
check("دفتر المخزون مطابق للأرصدة", not bad, bad[:2])

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
