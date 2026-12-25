"""اللوط اللي اتحرك بعد الشراء: تكلفته ما تتغيرش وأمر الشراء ما يتلغيش.

مراجعة 25 ديسمبر، بند 12: تغيير سعر خام مصبوغ من 50 لـ51 خلّى تكلفة اللوط
51 بدل 57.78، وإلغاء شراء لوط اتصبغ اتقبل.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db, demo_seed
from app.errors import BusinessError
from app.services import codes, context, documents, dye, purchases, sales

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def refused(fn, *a, **k):
    try:
        fn(*a, **k)
        return None
    except BusinessError as ex:
        return ex


db.init_schema()
demo_seed.seed()
context.set_user(auth.login("admin", "admin"))
WH = db.query("SELECT id FROM warehouses ORDER BY id LIMIT 1")[0]["id"]
CUS = db.query("SELECT id FROM customers ORDER BY id LIMIT 1")[0]["id"]
DH = codes.save("dyehouses", None, {"name": "مصبغة قفل التكلفة"})

p1 = purchases.create_purchase("ready", "2026-12-20", 1, WH, "MV-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10,
     "price": 80, "sale_price": 150}])
ln1 = purchases.lines_with_ids(p1["doc_id"])[0]
sales.create_sale("2026-12-21", CUS, None, "cash", "MV-S1", "", [
    {"lot_id": ln1["lot_id"], "kilos": 10, "count_tops": 1}], warehouse_id=WH)
err = refused(purchases.set_prices, p1["doc_id"], {ln1["id"]: "90"})
check("إعادة تسعير لوط اتباع مرفوضة", err is not None, err)
cost = db.query("SELECT cost_per_kg FROM lots WHERE id = %s", (ln1["lot_id"],))[0]
check("والتكلفة ما اتغيرتش",
      Decimal(str(cost["cost_per_kg"])) == Decimal("80.0000"), cost["cost_per_kg"])

err = refused(documents.cancel_document, "purchases", p1["doc_id"], "اختبار")
check("إلغاء أمر شراء اتباع منه مرفوض", err is not None, err)

p2 = purchases.create_purchase("raw", "2026-12-20", 1, DH, "MV-2", "", [
    {"product_id": 1, "kilos": 100, "count_tops": 10}])
ln2 = purchases.lines_with_ids(p2["doc_id"])[0]
purchases.set_prices(p2["doc_id"], {ln2["id"]: "50"})
rec = dye.create_dye_receipt("2026-12-21", DH, WH, "MV-N1", "", [
    {"lot_id": ln2["lot_id"], "raw_kilos": 100, "finished_kilos": 90,
     "count_tops": 9, "dye_price": "10", "pack_price": "0"}])
dye.set_dye_prices(rec["doc_id"], {dye.lines_with_ids(rec["doc_id"])[0]["id"]:
                                   {"dye_price": "10", "pack_price": "0"}})
err = refused(purchases.set_prices, p2["doc_id"], {ln2["id"]: "51"})
check("إعادة تسعير خام اتصبغ مرفوضة", err is not None, err)
cost2 = db.query("SELECT cost_per_kg FROM lots WHERE id = %s", (ln2["lot_id"],))[0]
check("وتكلفة اللوط المصبوغ ما اتغيرتش",
      Decimal(str(cost2["cost_per_kg"])) != Decimal("51.0000"), cost2["cost_per_kg"])
err = refused(documents.cancel_document, "purchases", p2["doc_id"], "اختبار")
check("إلغاء أمر شراء اتصبغ مرفوض", err is not None, err)

p3 = purchases.create_purchase("ready", "2026-12-20", 1, WH, "MV-3", "", [
    {"product_id": 1, "color_id": 1, "kilos": 50, "count_tops": 5}])
ln3 = purchases.lines_with_ids(p3["doc_id"])[0]
purchases.set_prices(p3["doc_id"], {ln3["id"]: "70"})
purchases.set_prices(p3["doc_id"], {ln3["id"]: "75"})
cost3 = db.query("SELECT cost_per_kg FROM lots WHERE id = %s", (ln3["lot_id"],))[0]
check("وإعادة التسعير شغالة قبل أي حركة",
      Decimal(str(cost3["cost_per_kg"])) == Decimal("75.0000"), cost3["cost_per_kg"])
documents.cancel_document("purchases", p3["doc_id"], "اختبار الإلغاء")
check("والإلغاء شغال قبل أي حركة",
      db.query("SELECT status FROM purchases WHERE id = %s",
               (p3["doc_id"],))[0]["status"] == "cancelled")

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات قفل التكلفة بعد الحركة نجحت.")
