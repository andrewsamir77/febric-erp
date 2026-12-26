"""تعديل فاتورة عليها مرتجع: يترفض برسالة عربية، مش بخطأ قاعدة خام."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.errors import BusinessError
from app.services import context, documents, dye, pricing, purchases, returns, sales

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
context.set_user(auth.login("admin", "admin"))

p = purchases.create_purchase("raw", "2026-12-01", 1, 1, "ER-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 120, "count_tops": 12}])
purchases.set_prices(p["doc_id"], {r["id"]: "45" for r in purchases.lines_with_ids(p["doc_id"])})
raw = db.query("SELECT id FROM lots WHERE lot_no = %s", ("R%04d/1" % p["sys_no"],))[0]["id"]
rec = dye.create_dye_receipt("2026-12-02", 1, 1, "ER-2", "", [
    {"lot_id": raw, "raw_kilos": 100, "finished_kilos": 90, "count_tops": 9, "color_id": 1}])
dl = dye.lines_with_ids(rec["doc_id"])[0]
dye.set_dye_prices(rec["doc_id"], {dl["id"]: {"dye_price": "12", "pack_price": "2"}})
pricing.set_lot_sale_price(raw, "100")

inv = sales.create_sale("2026-12-03", 1, None, "credit", "ER-S", "", [
    {"lot_id": raw, "kilos": 20, "count_tops": 2, "price": 100}], warehouse_id=1)
returns.create_customer_return("2026-12-06", 1, None, "ER-R", "", [
    {"lot_id": raw, "kilos": 5, "count_tops": 1}], warehouse_id=1)

try:
    documents.edit_sales_invoice(inv["doc_id"], "2026-12-07", 1, None, "credit", "ER-S2", "", [
        {"lot_id": raw, "kilos": 10, "count_tops": 1, "price": 100}], warehouse_id=1)
    check("تعديل فاتورة عليها مرتجع بيترفض", False, "اتقبل")
except BusinessError as ex:
    msg = str(ex)
    check("تعديل فاتورة عليها مرتجع بيترفض", True, msg[:70])
    check("الرسالة عربية وفيها كلمة مرتجع", "مرتجع" in msg, msg[:70])
    check("مفيش خطأ قاعدة خام", "violates" not in msg and "ForeignKey" not in msg, msg[:70])
except Exception as ex:  # noqa: BLE001
    check("تعديل فاتورة عليها مرتجع بيترفض", False, "%s: %s" % (type(ex).__name__, ex))

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
