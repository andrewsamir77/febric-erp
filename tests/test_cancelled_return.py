"""مرتجع المورد الملغي ما بيتحسبش ضمن المرتجع.

مراجعة 25 ديسمبر، بند 17: returned_kilos كانت بتجمع كل سطور المرتجع حتى الملغي،
فالباقي عند المصبغة كان يطلع أقل من الحقيقة.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db, demo_seed
from app.services import context, documents, dye, purchases, returns

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
demo_seed.seed()
context.set_user(auth.login("admin", "admin"))
WH = db.query("SELECT id FROM warehouses ORDER BY id LIMIT 1")[0]["id"]
DH = db.query("SELECT id FROM dyehouses ORDER BY id LIMIT 1")[0]["id"]

p = purchases.create_purchase("raw", "2026-12-20", 1, DH, "CR-1", "", [
    {"product_id": 1, "kilos": 100, "count_tops": 10}])
ln = purchases.lines_with_ids(p["doc_id"])[0]
purchases.set_prices(p["doc_id"], {ln["id"]: "50"})
lot = ln["lot_id"]

r = returns.create_supplier_return("raw", "2026-12-21", 1, "CR-R1", "", [
    {"lot_id": lot, "kilos": 10, "count_tops": 1}], dyehouse_id=DH)
check("المرتجع اتعمل", r["doc_id"] is not None)


def receipt_ok(kilos, serial):
    """هل البرنامج بيقبل استلام الكمية دي من المصبغة؟"""
    from app.errors import BusinessError
    try:
        dye.create_dye_receipt("2026-12-22", DH, WH, serial, "", [
            {"lot_id": lot, "raw_kilos": kilos, "finished_kilos": kilos,
             "count_tops": int(kilos) // 10, "dye_price": "5", "pack_price": "0"}])
        return True
    except BusinessError:
        return False


check("بعد المرتجع الباقي عند المصبغة 90 كيلو بس",
      not receipt_ok(100, "CR-N100"))

documents.cancel_document("returns_supplier", r["doc_id"], "اختبار الإلغاء")
check("بعد إلغاء المرتجع الباقي رجع 100 كيلو", receipt_ok(100, "CR-N100B"))


print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات المرتجع الملغي نجحت.")
