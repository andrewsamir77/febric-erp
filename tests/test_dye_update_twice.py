"""تحديث الإضافات مرتين بنفس البنود: تكلفة واحدة بس."""
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.errors import BusinessError
from app.services import context, dye, pricing, purchases, small_ops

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

p = purchases.create_purchase("raw", "2026-12-01", 1, 1, "DU-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 120, "count_tops": 12}])
purchases.set_prices(p["doc_id"], {r["id"]: "45" for r in purchases.lines_with_ids(p["doc_id"])})
raw = db.query("SELECT id FROM lots WHERE lot_no = %s", ("R%04d/1" % p["sys_no"],))[0]["id"]
rec = dye.create_dye_receipt("2026-12-02", 1, 1, "DU-2", "", [
    {"lot_id": raw, "raw_kilos": 100, "finished_kilos": 90, "count_tops": 9, "color_id": 1}])
dl = dye.lines_with_ids(rec["doc_id"])[0]
dye.set_dye_prices(rec["doc_id"], {dl["id"]: {"dye_price": "12", "pack_price": "2"}})
pricing.set_lot_sale_price(raw, "100")

items = [{"kind": "additions", "amount": Decimal("900")}]
small_ops.add_costs("2026-12-04", rec["doc_id"], "إضافات", items,
                    party_type="supplier", party_id=1)
n1 = db.query("SELECT count(*) AS n FROM dye_updates")[0]["n"]
try:
    small_ops.add_costs("2026-12-04", rec["doc_id"], "إضافات", items,
                        party_type="supplier", party_id=1)
    check("نفس التحديث مرتين بيترفض", False, "اتقبل")
except BusinessError as ex:
    check("نفس التحديث مرتين بيترفض", True, str(ex)[:70])
    check("الرسالة بتقول اتسجل قبل كده", "اتسجل قبل كده" in str(ex), str(ex)[:70])
n2 = db.query("SELECT count(*) AS n FROM dye_updates")[0]["n"]
check("عدد التحديثات المسجلة 1", n1 == 1 and n2 == 1, (n1, n2))

items2 = [{"kind": "additions", "amount": Decimal("100")}]
small_ops.add_costs("2026-12-04", rec["doc_id"], "إضافات", items2,
                    party_type="supplier", party_id=1)
n3 = db.query("SELECT count(*) AS n FROM dye_updates")[0]["n"]
check("تحديث بمبلغ مختلف بيتقبل", n3 == 2, n3)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
