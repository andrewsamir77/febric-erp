"""بند 25: الخام ما يدخلش مخزن، والصفوف القديمة ليها طريق للمصبغة."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db
from app.services import context, opening

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
admin = auth.login("admin", "admin")
context.set_user(admin)
SUP, DH, WH = 1, 1, 1

# ---------- بند 25 ----------
check("شاشة الافتتاحي ما فيهاش «خام في المخازن»",
      "raw_stock" not in opening.STOCK_KINDS, opening.STOCK_KINDS)
try:
    opening.save_opening("raw_stock", "2026-12-10", [
        {"lot_no": "OP-RAW-1", "product_id": 1, "warehouse_id": WH, "kilos": "50",
         "count_tops": "5", "cost_per_kg": "40"}])
    check("تسجيل خام في مخزن بيترفض", False)
except Exception as ex:
    check("تسجيل خام في مخزن بيترفض", "ما ينفعش" in str(ex), str(ex)[:60])

# صف قديم متسجل بالطريقة القديمة: لازم يبقى له طريق للمصبغة
db.query(
    "INSERT INTO lots(lot_no, product_id, stage, warehouse_id, kilos, count_tops, "
    "kilos_available, count_available, cost_per_kg, received) "
    "VALUES ('OP-OLD-RAW', 1, 'raw', %s, 40, 4, 40, 4, 40, TRUE)", (WH,))
old_id = db.query("SELECT id FROM lots WHERE lot_no = 'OP-OLD-RAW'")[0]["id"]
db.query("INSERT INTO stock_balances(lot_id, warehouse_id, kilos, count_tops) "
         "VALUES (%s, %s, 40, 4)", (old_id, WH))
rows = opening.raw_in_warehouses()
check("الصف القديم ظاهر في قايمة التحويل",
      any(r["id"] == old_id for r in rows), [r["lot_no"] for r in rows])
res = opening.move_raw_to_dyehouse(DH)
check("التحويل اتنفذ", res["moved"] >= 1, res)
moved = db.query("SELECT stage, dyehouse_id, received, warehouse_id FROM lots "
                 "WHERE id = %s", (old_id,))[0]
check("اللوط بقى خام عند المصبغة", moved["dyehouse_id"] == DH, dict(moved))
check("ومستني استلام (received = FALSE)", moved["received"] is False, dict(moved))
left = db.query("SELECT COALESCE(sum(kilos), 0) AS k FROM stock_balances WHERE lot_id = %s",
                (old_id,))[0]["k"]
check("الكمية خرجت من المخزن", Decimal(str(left)) == Decimal("0"), left)

print('')
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات الخام نجحت.")
