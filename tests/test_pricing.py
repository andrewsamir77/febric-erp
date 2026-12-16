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

WH, SUP, DH = 1, 1, 1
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
msg = refused("استلام المصبغة بيرفض لوط خام سعره فاضي", dye.create_dye_receipt,
              "2026-12-14", DH, WH, "N-2", "", [
                  {"lot_id": raw_lot["id"], "raw_kilos": 100, "finished_kilos": 90,
                   "count_tops": 10, "dye_price": 5, "pack_price": 1}])
check("الرسالة بتقول إن السعر لسه ما اتحددش", msg is not None and "سعر" in (msg or ""), msg)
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

# ---------- 4) بعد التسعير الاستلام بيشتغل ----------
purchases.set_prices(raw["doc_id"], {r["id"]: "60" for r in purchases.lines_with_ids(raw["doc_id"])})
ok = True
try:
    dye.create_dye_receipt("2026-12-15", DH, WH, "N-3", "", [
        {"lot_id": raw_lot["id"], "raw_kilos": 100, "finished_kilos": 90,
         "count_tops": 10, "dye_price": 5, "pack_price": 1}])
except BusinessError as ex:
    ok = False
    print("   ", ex)
check("بعد ما يتسعر الخام الاستلام يشتغل", ok)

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
lines3 = purchases.lines_with_ids(res3["doc_id"])
check("أمين المخزن ما بيشوفش السعر في السطور", lines3[0]["price"] is None)
refused("أمين المخزن ما يقدرش يسعّر", purchases.set_prices,
        res3["doc_id"], {lines3[0]["id"]: "70"})
context.set_user(admin)
res4 = purchases.set_prices(res3["doc_id"], {lines3[0]["id"]: "70"})
check("المحاسب سعّر مستند أمين المخزن", res4["unpriced_lines"] == 0, res4)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
