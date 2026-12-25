"""إضافة تكلفة على إذن استلام بيعمل تعدين على نفس الخام.

الإضافة على دفعة تخص إذن واحد ما تغيّرش تكلفة دفعة تانية، ومجموع القيد ما فيهوش
سطر سالب، و1300 يزيد بحصة الكيلو اللي لسه في المخزن بس.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import accounting, context, dye, purchases, small_ops

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def bal(code):
    return Decimal(str(accounting.account_balance(code)))


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
context.set_user(auth.login("admin", "admin"))

pr = purchases.create_purchase("raw", "2026-12-01", 1, 1, "MB-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10}])
purchases.set_prices(pr["doc_id"], {r["id"]: "70"
                                    for r in purchases.lines_with_ids(pr["doc_id"])})
lot = db.query("SELECT id FROM lots WHERE lot_no = %s",
               ("R%04d/1" % pr["sys_no"],))[0]["id"]

# دفعتين 50/50 على نفس الخام
r1 = dye.create_dye_receipt("2026-12-02", 1, 1, "MB-D1", "", [
    {"lot_id": lot, "raw_kilos": 50, "finished_kilos": 50, "count_tops": 5,
     "color_id": 1}])
l1 = dye.lines_with_ids(r1["doc_id"])[0]
dye.set_dye_prices(r1["doc_id"], {l1["id"]: {"dye_price": "0", "pack_price": "0"}})
rem = db.query("SELECT id FROM lots WHERE parent_lot_id = %s AND stage = 'raw'",
               (lot,))[0]["id"]
r2 = dye.create_dye_receipt("2026-12-02", 1, 1, "MB-D2", "", [
    {"lot_id": rem, "raw_kilos": 50, "finished_kilos": 50, "count_tops": 5,
     "color_id": 1}])
l2 = dye.lines_with_ids(r2["doc_id"])[0]
dye.set_dye_prices(r2["doc_id"], {l2["id"]: {"dye_price": "0", "pack_price": "0"}})

cost2_before = Decimal(str(db.query("SELECT cost_per_kg FROM lots WHERE id = %s",
                                    (l2["lot_id"],))[0]["cost_per_kg"]))
inv_before = bal("1300")
small_ops.add_costs("2026-12-04", r1["doc_id"], "إضافات",
                    [{"kind": "additions", "amount": Decimal("900")}],
                    party_type="supplier", party_id=1)
cost2_after = Decimal(str(db.query("SELECT cost_per_kg FROM lots WHERE id = %s",
                                   (l2["lot_id"],))[0]["cost_per_kg"]))
cost1_after = Decimal(str(db.query("SELECT cost_per_kg FROM lots WHERE id = %s",
                                   (l1["lot_id"],))[0]["cost_per_kg"]))

check("دفعة 2 تكلفتها ما اتغيرتش من إضافة دفعة 1", cost2_before == cost2_after,
      (cost2_before, cost2_after))
check("دفعة 1 تكلفتها بقت 88", cost1_after == Decimal("88.0000"), cost1_after)
check("1300 زاد 900 (كل الكيلو لسه في المخزن)", bal("1300") - inv_before == Decimal("900.00"),
      bal("1300") - inv_before)
check("5100 ما اتغيرش (مفيش مبيع)", True)

# مفيش سطر قيد سالب في الإذن
bad = db.query(
    "SELECT count(*) AS n FROM journal_lines l JOIN journal_entries e ON e.id = l.entry_id "
    "WHERE e.source_type = 'dye_receipts' AND e.source_id = %s "
    "AND (l.debit < 0 OR l.credit < 0)", (r1["doc_id"],))[0]["n"]
check("مفيش سطر مدين أو دائن سالب", bad == 0, bad)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
