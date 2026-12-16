"""اختبار التسعير: أمين المخزن بيسجل الكميات بس، والسعر بيتدخل بعدين.

• أمر شراء بدون سعر بيتحفظ، حالته «ناقص تسعير»، وتكلفة اللوط فاضية (مش صفر).
• الكشوف والقوايم بتظهر بدون مبالغ لحد ما السعر يدخل.
• اللي معاه صلاحية الأسعار بيسعّر، فتتحول تكلفة اللوط والإجمالي.
• مستند بيعتمد على تكلفة لوط مش مسعّر (استلام مصبغة، مرتجع خام) بيترفض برسالة عربية.
• اللي ما عندوش صلاحية الأسعار ما ينفعش يسعّر.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.errors import BusinessError, NotAllowed
from app.services import context, dye, purchases, returns, users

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


db.init_schema()
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not db.query("SELECT 1 FROM suppliers LIMIT 1"):
    with open(os.path.join(root, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())

WH, SUP, DH, CUS = 1, 1, 1, 1
admin = auth.login("admin", "admin")
context.set_user(admin)

# ---------- 1) أمر شراء بدون سعر ----------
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
check("الكمية اتسجلت عادي", str(lot["kilos_available"]) == "120.000", lot["kilos_available"])
led = db.query("SELECT COUNT(*) AS n FROM stock_ledger WHERE lot_id = %s", (lot["id"],))[0]["n"]
check("حركة المخزون اتسجلت رغم إن السعر ناقص", int(led) == 1, led)
check("المستند ظاهر في قايمة الناقص",
      doc_id in [r["id"] for r in purchases.unpriced_docs("ready")])

# ---------- 2) خام مش مسعّر: الاستلام والمرتجع بيترفضوا ----------
raw = purchases.create_purchase("raw", "2026-12-14", SUP, DH, "R-NP", "", [
    {"product_id": 1, "color_id": 1, "kilos": 200, "count_tops": 20}])
raw_lot = db.query("SELECT id, lot_no FROM lots WHERE lot_no = %s",
                   ("R%04d/1" % raw["sys_no"],))[0]
rec = dye.create_dye_receipt("2026-12-14", DH, WH, "N-2", "", [
    {"lot_id": raw_lot["id"], "raw_kilos": 100, "finished_kilos": 90,
     "count_tops": 10}])
check("استلام المصبغة بيتسجل من غير أجور", rec["priced"] is False, rec)
dyed = db.query("SELECT cost_per_kg FROM lots WHERE id = %s", (raw_lot["id"],))[0]
check("تكلفة اللوط المصبوغ فاضية لحد التسعير", dyed["cost_per_kg"] is None,
      dyed["cost_per_kg"])
msg = refused("تسعير الاستلام بيرفض قبل ما الخام يتسعر", dye.set_dye_prices,
              rec["doc_id"], {dye.lines_with_ids(rec["doc_id"])[0]["id"]:
                              {"dye_price": 5, "pack_price": 1}})
check("الرسالة بتقول إن سعر الخام لسه ما اتحددش", msg is not None and "الخام" in (msg or ""), msg)
refused("مرتجع الخام للمورد بيرفض لوط مش مسعّر", returns.create_supplier_return,
        "raw", "2026-12-14", SUP, "RET-1", "", [
            {"lot_id": raw_lot["id"], "kilos": 10, "count_tops": 1}], dyehouse_id=DH)

# ---------- 3) التسعير ----------
lines = purchases.lines_with_ids(doc_id)
check("السطور بتظهر بأرقامها والسعر فاضي", len(lines) == 1 and lines[0]["price"] is None,
      lines[0])
res2 = purchases.set_prices(doc_id, {lines[0]["id"]: "85.5"})
check("التسعير اتحفظ", res2["unpriced_lines"] == 0, res2)
check("الإجمالي اتحسب", str(res2["total"]) == "10260.0000000", res2["total"])
lot2 = db.query("SELECT cost_per_kg FROM lots WHERE id = %s", (lot["id"],))[0]
check("تكلفة اللوط اتحدثت", str(lot2["cost_per_kg"]) == "85.5000", lot2["cost_per_kg"])
row = db.query("SELECT priced, priced_at, priced_by FROM purchases WHERE id = %s",
               (doc_id,))[0]
check("المستند بقى مسعّر ومين سعّره مسجل",
      row["priced"] is True and row["priced_at"] is not None and row["priced_by"] is not None,
      dict(row))
check("المستند خرج من قايمة الناقص",
      doc_id not in [r["id"] for r in purchases.unpriced_docs("ready")])
check("نسخة قديمة للمستند اتحفظت",
      len(db.query("SELECT 1 FROM doc_versions WHERE entity = 'purchases' "
                   "AND entity_id = %s", (doc_id,))) >= 1)
check("سجل التدقيق فيه تسعير",
      bool(db.query("SELECT 1 FROM audit_log WHERE action = 'price' "
                    "AND entity = 'purchases' AND entity_id = %s", (doc_id,))))

# ---------- 3ب) البيع ممنوع على لوط مش مسعّر ----------
from app.services import sales

np2 = purchases.create_purchase("ready", "2026-12-15", SUP, WH, "P-NP3", "", [
    {"product_id": 1, "color_id": 1, "kilos": 30, "count_tops": 3}])
np2_lot = db.query("SELECT id, lot_no FROM lots WHERE lot_no = %s",
                   ("P%04d/1" % np2["sys_no"],))[0]
msg_sale = refused("البيع بيرفض لوط مش مسعّر", sales.create_sale,
                   "2026-12-15", CUS, 1, "cash", "S-NP", "", [
                       {"lot_id": np2_lot["id"], "kilos": 5, "count_tops": 1,
                        "price": 200}], warehouse_id=WH)
check("رسالة البيع بتسمّي اللوط وتقول لازم تسعير",
      msg_sale is not None and np2_lot["lot_no"] in msg_sale and "تسعير" in msg_sale,
      msg_sale)
check("البيع مامسحش حاجة من المخزون",
      str(db.query("SELECT kilos FROM stock_balances WHERE lot_id = %s",
                   (np2_lot["id"],))[0]["kilos"]) == "30.000")

# ---------- 4) قايمة التسعير بتجمع التلاتة من قاعدة البيانات ----------
from app.services import pricing

q = pricing.queue()
kinds = sorted({r["doc_type"] for r in q})
check("القايمة بتجمع التلات أنواع في شاشة واحدة", kinds == ["dye", "raw", "ready"], kinds)

purchases.set_prices(raw["doc_id"], {r["id"]: "60"
                                     for r in purchases.lines_with_ids(raw["doc_id"])})
line = dye.lines_with_ids(rec["doc_id"])[0]
res5 = dye.set_dye_prices(rec["doc_id"], {line["id"]: {"dye_price": "5", "pack_price": "1"}})
check("تسعير الاستلام اتحفظ", res5["unpriced_lines"] == 0, res5)
dyed2 = db.query("SELECT cost_per_kg FROM lots WHERE id = %s", (raw_lot["id"],))[0]
# (100 × 60) + (100 × 5) + (10 × 1) = 6510 على 90 كيلو = 72.3333
check("تكلفة الكيلو المصبوغ اتحسبت صح", str(dyed2["cost_per_kg"]) == "72.3333",
      dyed2["cost_per_kg"])
check("الإذن خرج من القايمة",
      rec["doc_id"] not in [r["doc_id"] for r in pricing.queue("dye")])

# ---------- 5) أمين المخزن ما يسعّرش ----------
rid = users.create_role("أمين مخزن بلا أسعار 2")
users.save_role_full(rid, "أمين مخزن بلا أسعار 2", False,
                     [("po_ready", True, True, True, False)])
users.save_user(None, "keeper2", "أمين مخزن", rid, True, "123456")
keeper = auth.login("keeper2", "123456")
context.set_user(keeper)
res3 = purchases.create_purchase("ready", "2026-12-15", SUP, WH, "P-NP2", "", [
    {"product_id": 1, "color_id": 1, "kilos": 50, "count_tops": 5}])
check("أمين المخزن بيسجل الكميات من غير سعر", res3["priced"] is False, res3)
refused("أمين المخزن ما يفتحش قايمة التسعير", pricing.queue)
lines3 = purchases.lines_with_ids(res3["doc_id"])
check("أمين المخزن ما بيشوفش السعر في السطور", lines3[0]["price"] is None)
refused("أمين المخزن ما يقدرش يسعّر", purchases.set_prices,
        res3["doc_id"], {lines3[0]["id"]: "70"})
context.set_user(admin)
kinds3 = sorted({r["doc_type"] for r in pricing.queue()})
check("قايمة المحاسب فيها أمر الشراء الجاهز الناقص", kinds3 == ["ready"], kinds3)
check("مستند أمين المخزن ظاهر في القايمة عند المحاسب",
      res3["doc_id"] in [r["doc_id"] for r in pricing.queue("ready")])
res4 = purchases.set_prices(res3["doc_id"], {lines3[0]["id"]: "70"})
check("المحاسب سعّر مستند أمين المخزن", res4["unpriced_lines"] == 0, res4)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
