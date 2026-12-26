"""تحويل المصابغ الجزئي ما ينقّصش رصيد المخزن (كان بينزل تحت الصفر)."""
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.errors import BusinessError
from app.services import context, purchases, transfers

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

p = purchases.create_purchase("raw", "2026-12-01", 1, 1, "DT-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10}])
purchases.set_prices(p["doc_id"], {r["id"]: "45" for r in purchases.lines_with_ids(p["doc_id"])})
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s", (p["doc_id"],))[0]["lot_id"]


def row():
    return db.query("SELECT kilos, kilos_available, count_tops, count_available "
                    "FROM lots WHERE id = %s", (lot,))[0]


before = row()
transfers.create_dye_transfer("2026-12-02", 1, 2, "DT-A", "", [
    {"lot_id": lot, "kilos": 5, "count_tops": 1}])
after = row()
check("الكيلو نزل 5", Decimal(str(after["kilos"])) == Decimal(str(before["kilos"])) - 5, after)
check("رصيد الكيلو مش سالب بعد تحويل جزئي",
      Decimal(str(after["kilos_available"])) >= 0, after)
check("رصيد الأتواب مش سالب بعد تحويل جزئي", int(after["count_available"]) >= 0, after)
check("رصيد المخزن ما اتغيّرش بالتحويل الجزئي",
      Decimal(str(after["kilos_available"])) == Decimal(str(before["kilos_available"])), after)

transfers.create_dye_transfer("2026-12-02", 1, 2, "DT-B", "", [
    {"lot_id": lot, "kilos": 5, "count_tops": 1}])
after2 = row()
check("بعد تحويلين: مفيش رصيد سالب",
      Decimal(str(after2["kilos_available"])) >= 0 and int(after2["count_available"]) >= 0,
      after2)

try:
    transfers.create_dye_transfer("2026-12-02", 1, 2, "DT-C", "", [
        {"lot_id": lot, "kilos": 1000, "count_tops": 1}])
    check("تحويل أكبر من المتاح بيترفض", False, "اتقبل")
except BusinessError as ex:
    check("تحويل أكبر من المتاح بيترفض", True, str(ex)[:60])

try:
    transfers.create_dye_transfer("2026-12-02", 1, 2, "DT-D", "", [
        {"lot_id": lot, "kilos": 5, "count_tops": 99}])
    check("تحويل بأتواب أكبر من المتاح بيترفض", False, "اتقبل")
except BusinessError as ex:
    check("تحويل بأتواب أكبر من المتاح بيترفض", True, str(ex)[:60])

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
