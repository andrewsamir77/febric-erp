"""اختبار التسعير: المستند غير المسعّر ما بيدخلش الدفاتر.

القاعدة اللي قررها العميل:
• الموظف بيسجل الحقائق بس (الصنف، الكمية، رقم الإذن، المورد، المصبغة).
• المحاسبة بتسعّر من شاشة مستقلة لكل نوع (خام / جاهز / مصابغ) من أي جهاز.
• لحد التسعير: مفيش حركة مخزون، واللوط مش في المخزن ولا في قايمة البيع،
  والمستند مش في كشف المورد.
• التسعير بيرحّل الحركة المخزنية ويحدد تكلفة اللوط ويعلّم المستند مسعّر.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.errors import BusinessError, NotAllowed
from app.services import (context, dye, pricing, purchases, reports, sales,
                          users)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def refused(name, fn, *a, **k):
    try:
        fn(*a, **k)
    except (BusinessError, NotAllowed) as ex:
        check(name, True, str(ex)[:80])
        return str(ex)
    except Exception as ex:
        check(name, False, f"خطأ تاني: {ex}")
        return None
    check(name, False, "اتنفذت وهي المفروض تترفض")
    return None


def stock_rows(lot_id):
    return db.query("SELECT warehouse_id, kilos FROM stock_balances WHERE lot_id = %s",
                    (lot_id,))


def ledger_count(lot_id):
    return int(db.query("SELECT COUNT(*) AS n FROM stock_ledger WHERE lot_id = %s",
                        (lot_id,))[0]["n"])


db.init_schema()
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not db.query("SELECT 1 FROM suppliers LIMIT 1"):
    with open(os.path.join(root, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())

WH, SUP, DH, CUS = 1, 1, 1, 1
admin = auth.login("admin", "admin")
context.set_user(admin)

# ---------- 1) أمر شراء جاهز بدون سعر: مش في المخزن ومش في الكشف ----------
res = purchases.create_purchase("ready", "2026-12-14", SUP, WH, "P-NP", "", [
    {"product_id": 1, "color_id": 1, "kilos": 120, "count_tops": 12}])
doc_id = res["doc_id"]
check("المستند اتحفظ من غير سعر", res["priced"] is False, res)
row = db.query("SELECT priced, status FROM purchases WHERE id = %s", (doc_id,))[0]
check("المستند معلّم ناقص تسعير", row["priced"] is False and row["status"] == "posted",
      dict(row))
lot = db.query("SELECT id, lot_no, cost_per_kg, kilos_available FROM lots "
               "WHERE lot_no = %s", ("P%04d/1" % res["sys_no"],))[0]
check("تكلفة اللوط فاضية مش صفر", lot["cost_per_kg"] is None, lot["cost_per_kg"])
check("مفيش حركة مخزون للوط", ledger_count(lot["id"]) == 0, ledger_count(lot["id"]))
check("مفيش رصيد للوط في أي مخزن", stock_rows(lot["id"]) == [], stock_rows(lot["id"]))
check("اللوط مش في قايمة البيع",
      lot["id"] not in [r["id"] for r in sales.lots_for_sale(WH)])
st = reports.supplier_statement(SUP)
check("المستند مش في كشف المورد",
      res["sys_no"] not in [r["sys_no"] for r in st], [r["sys_no"] for r in st])
check("المستند ظاهر في شاشة تسعير الجاهز",
      doc_id in [r["doc_id"] for r in pricing.queue("ready")])
check("مش ظاهر في شاشة تسعير الخام",
      doc_id not in [r["doc_id"] for r in pricing.queue("raw")])

# ---------- 2) البيع ممنوع على لوط مش مسعّر ----------
msg_sale = refused("البيع بيرفض لوط مش مسعّر", sales.create_sale,
                   "2026-12-15", CUS, 1, "cash", "S-NP", "", [
                       {"lot_id": lot["id"], "kilos": 5, "count_tops": 1,
                        "price": 200}], warehouse_id=WH)
check("رسالة البيع بتسمّي اللوط", msg_sale is not None and lot["lot_no"] in msg_sale,
      msg_sale)

# ---------- 3) التسعير بيرحّل الحركة ----------
lines = purchases.lines_with_ids(doc_id)
res2 = purchases.set_prices(doc_id, {lines[0]["id"]: "85.5"})
check("التسعير اتحفظ", res2["unpriced_lines"] == 0, res2)
check("الإجمالي اتحسب", str(res2["total"]) == "10260.0000000", res2["total"])
lot2 = db.query("SELECT cost_per_kg, kilos_available FROM lots WHERE id = %s",
                (lot["id"],))[0]
check("تكلفة اللوط اتحدثت", str(lot2["cost_per_kg"]) == "85.5000", lot2["cost_per_kg"])
check("الحركة المخزنية اتسجلت بعد التسعير", ledger_count(lot["id"]) == 1,
      ledger_count(lot["id"]))
check("الرصيد بقى 120 كيلو في المخزن",
      str(stock_rows(lot["id"])[0]["kilos"]) == "120.000", stock_rows(lot["id"]))
check("اللوط بقى في قايمة البيع",
      lot["id"] in [r["id"] for r in sales.lots_for_sale(WH)])
st2 = reports.supplier_statement(SUP)
check("المستند بقى في كشف المورد", res["sys_no"] in [r["sys_no"] for r in st2])
# الجاهز بيفضل في القايمة لحد ما سعر البيع يتحدد (تعديل 21)
check("المستند لسه في شاشة تسعير الجاهز (سعر البيع لسه ما اتحددش)",
      doc_id in [r["doc_id"] for r in pricing.queue("ready")])
pricing.set_prices("ready", doc_id, {lines[0]["id"]: "85.5"},
                   sale_prices={lines[0]["id"]: "120"})
check("بعد تحديد سعر البيع المستند خرج من الشاشة",
      doc_id not in [r["doc_id"] for r in pricing.queue("ready")])
check("نسخة قديمة للمستند اتحفظت",
      len(db.query("SELECT 1 FROM doc_versions WHERE entity = 'purchases' "
                   "AND entity_id = %s", (doc_id,))) >= 1)
check("سجل التدقيق فيه تسعير",
      bool(db.query("SELECT 1 FROM audit_log WHERE action = 'price' "
                    "AND entity = 'purchases' AND entity_id = %s", (doc_id,))))

# ---------- 4) خام + استلام مصبغة بدون أجور ----------
raw = purchases.create_purchase("raw", "2026-12-14", SUP, DH, "R-NP", "", [
    {"product_id": 1, "color_id": 1, "kilos": 200, "count_tops": 20}])
raw_lot = db.query("SELECT id, lot_no FROM lots WHERE lot_no = %s",
                   ("R%04d/1" % raw["sys_no"],))[0]
rec = dye.create_dye_receipt("2026-12-14", DH, WH, "N-2", "", [
    {"lot_id": raw_lot["id"], "raw_kilos": 100, "finished_kilos": 90,
     "count_tops": 10}])
check("استلام المصبغة بيتسجل من غير أجور", rec["priced"] is False, rec)
lot_raw = db.query("SELECT stage, received, cost_per_kg FROM lots WHERE id = %s",
                   (raw_lot["id"],))[0]
check("اللوط لسه خام في الدفاتر ومستلمش",
      lot_raw["stage"] == "raw" and lot_raw["received"] is False, dict(lot_raw))
check("مفيش حركة مخزون من الاستلام غير المسعّر", ledger_count(raw_lot["id"]) == 0)
check("الإذن ظاهر في شاشة تسعير المصابغ",
      rec["doc_id"] in [r["doc_id"] for r in pricing.queue("dye")])
msg = refused("تسعير الاستلام بيرفض قبل سعر الخام", dye.set_dye_prices,
              rec["doc_id"], {dye.lines_with_ids(rec["doc_id"])[0]["id"]:
                              {"dye_price": 5, "pack_price": 1}})
check("الرسالة بتقول سعر الخام لسه ما اتحددش",
      msg is not None and "الخام" in (msg or ""), msg)
refused("مرتجع الخام للمورد بيرفض لوط مش مسعّر", __import__(
    "app.services.returns", fromlist=["x"]).create_supplier_return,
        "raw", "2026-12-14", SUP, "RET-1", "", [
            {"lot_id": raw_lot["id"], "kilos": 10, "count_tops": 1}], dyehouse_id=DH)

# ---------- 5) بعد تسعير الخام: تسعير الاستلام بيدخله المخزن ----------
purchases.set_prices(raw["doc_id"], {r["id"]: "60"
                                     for r in purchases.lines_with_ids(raw["doc_id"])})
line = dye.lines_with_ids(rec["doc_id"])[0]
res5 = dye.set_dye_prices(rec["doc_id"], {line["id"]: {"dye_price": "5", "pack_price": "1"}})
check("تسعير الاستلام اتحفظ", res5["unpriced_lines"] == 0, res5)
dyed = db.query("SELECT stage, received, cost_per_kg FROM lots WHERE id = %s",
                (raw_lot["id"],))[0]
check("اللوط بقى مصبوغ ومستلم",
      dyed["stage"] == "dyed" and dyed["received"] is True, dict(dyed))
# (100 × 60) + (90 × 5) + (10 × 1) = 6460 على 90 كيلو = 71.7778
# (الأجرة على الجاهز بعد الهالك — أساس المصبغة، قرار العميل ٢٥ ديسمبر)
check("تكلفة الكيلو المصبوغ اتحسبت صح", str(dyed["cost_per_kg"]) == "71.7778",
      dyed["cost_per_kg"])
check("الشغل المصبوغ دخل المخزن",
      str(stock_rows(raw_lot["id"])[0]["kilos"]) == "90.000", stock_rows(raw_lot["id"]))
check("الإذن خرج من شاشة تسعير المصابغ",
      rec["doc_id"] not in [r["doc_id"] for r in pricing.queue("dye")])

# ---------- 6) الصلاحيات: المحاسبة بس اللي بتسعّر ----------
rid = users.create_role("أمين مخزن بلا تسعير")
users.save_role_full(rid, "أمين مخزن بلا تسعير", False,
                     [("po_ready", True, True, True, False),
                      ("po_raw", True, True, True, False),
                      ("dye_receipt", True, True, True, False)])
users.save_user(None, "keeper2", "أمين مخزن", rid, True, "123456")
keeper = auth.login("keeper2", "123456")
context.set_user(keeper)
res3 = purchases.create_purchase("ready", "2026-12-15", SUP, WH, "P-NP2", "", [
    {"product_id": 1, "color_id": 1, "kilos": 50, "count_tops": 5}])
check("أمين المخزن بيسجل الكميات من غير سعر", res3["priced"] is False, res3)
refused("أمين المخزن ما يفتحش شاشة تسعير الجاهز", pricing.queue, "ready")
refused("أمين المخزن ما يفتحش شاشة تسعير المصابغ", pricing.queue, "dye")
refused("أمين المخزن ما يقدرش يسعّر", purchases.set_prices,
        res3["doc_id"], {purchases.lines_with_ids(res3["doc_id"])[0]["id"]: "70"})

context.set_user(admin)
check("المحاسب شايف مستند أمين المخزن في شاشة تسعير الجاهز",
      res3["doc_id"] in [r["doc_id"] for r in pricing.queue("ready")])
res4 = purchases.set_prices(res3["doc_id"],
                            {purchases.lines_with_ids(res3["doc_id"])[0]["id"]: "70"})
check("المحاسب سعّر مستند أمين المخزن", res4["unpriced_lines"] == 0, res4)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
