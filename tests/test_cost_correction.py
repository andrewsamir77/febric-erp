"""مستند تصحيح تكلفة: بيوزّع فرق التكلفة بين المخزون وتكلفة المبيعات."""
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.errors import BusinessError
from app.services import (accounting, context, cost_correction, documents, pricing,
                          purchases, sales)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def bal(code):
    return Decimal(str(accounting.account_balance(code)))


def refused(fn):
    try:
        fn()
    except BusinessError as ex:
        return str(ex)
    return None


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
context.set_user(auth.login("admin", "admin"))

p = purchases.create_purchase("ready", "2026-12-01", 1, 1, "CC-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10}])
purchases.set_prices(p["doc_id"],
                     {r["id"]: "50" for r in purchases.lines_with_ids(p["doc_id"])})
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
               (p["doc_id"],))[0]["lot_id"]
pricing.set_lot_sale_price(lot, "100")
sales.create_sale("2026-12-02", 1, None, "cash", "CC-S1", "", [
    {"lot_id": lot, "kilos": 40, "count_tops": 4}], warehouse_id=1)

inv0, cogs0, rev0 = bal("1300"), bal("5100"), bal("5160")

# ---------- تصحيح بالزيادة: 50 → 60 ----------
res = cost_correction.create("2026-12-03", "غلطة في سعر الشراء",
                             [{"lot_id": lot, "new_cost": "60"}])
check("التصحيح اتسجل", res["lines"] == 1, res)
check("التكلفة الجديدة اتكتبت على اللوط",
      Decimal(str(db.query("SELECT cost_per_kg FROM lots WHERE id = %s",
                           (lot,))[0]["cost_per_kg"])) == 60)
check("فرق المخزون = 60 كيلو × 10", res["inventory"] == Decimal("600"), res)
check("فرق المبيعات = 40 كيلو × 10", res["cogs"] == Decimal("400"), res)
check("1300 زاد 600", bal("1300") - inv0 == Decimal("600"), bal("1300") - inv0)
check("5100 زاد 400", bal("5100") - cogs0 == Decimal("400"), bal("5100") - cogs0)
check("5160 اتحرك بـ1,000 (الفرق كله)", abs(bal("5160") - rev0) == Decimal("1000"),
      bal("5160") - rev0)
aud = db.query("SELECT count(*) AS n FROM audit_log WHERE entity = 'cost_corrections' "
               "AND action = 'create'")[0]["n"]
check("اتسجل في التدقيق بالسبب", aud == 1, aud)
row = db.query("SELECT reason FROM cost_corrections ORDER BY id DESC LIMIT 1")[0]
check("السبب محفوظ", "سعر الشراء" in row["reason"], row["reason"])
check("الفاتورة ما اتلمستش",
      db.query("SELECT count(*) AS n FROM journal_entries WHERE source_type = "
               "'sales_invoices' AND reverses_id IS NOT NULL")[0]["n"] == 0)

# ---------- رفض ----------
msg = refused(lambda: cost_correction.create("2026-12-04", "",
                                             [{"lot_id": lot, "new_cost": "70"}]))
check("بدون سبب بيترفض", msg is not None, msg)
msg = refused(lambda: cost_correction.create("2026-12-04", "سالب",
                                             [{"lot_id": lot, "new_cost": "-5"}]))
check("تكلفة سالبة بترفض", msg is not None, msg)
msg = refused(lambda: cost_correction.create("2026-12-04", "زيها",
                                             [{"lot_id": lot, "new_cost": "60"}]))
check("الرسالة بتقول مفيش حاجة تتصحح",
      msg is not None and "زي ما هي" in msg, msg)
check("نفس التكلفة بترفض", msg is not None, msg)

# ---------- تصحيح بالنقص ----------
inv1, cogs1 = bal("1300"), bal("5100")
res2 = cost_correction.create("2026-12-05", "تصحيح لتحت",
                              [{"lot_id": lot, "new_cost": "55"}])
check("التصحيح بالنقص: 1300 نقص 300", bal("1300") - inv1 == Decimal("-300"),
      bal("1300") - inv1)
check("التصحيح بالنقص: 5100 نقص 200", bal("5100") - cogs1 == Decimal("-200"),
      bal("5100") - cogs1)

# ---------- الإلغاء بيرجّع التكلفة ----------
doc2 = res2["doc_id"]
documents.cancel_document("cost_corrections", doc2, "التصحيح غلط")
check("الإلغاء رجّع التكلفة 60",
      Decimal(str(db.query("SELECT cost_per_kg FROM lots WHERE id = %s",
                           (lot,))[0]["cost_per_kg"])) == 60)
check("الإلغاء رجّع 1300", bal("1300") == inv1, bal("1300") - inv1)
check("الإلغاء رجّع 5100", bal("5100") == cogs1, bal("5100") - cogs1)
check("المستند حالته ملغي",
      db.query("SELECT status FROM cost_corrections WHERE id = %s",
               (doc2,))[0]["status"] == "cancelled")

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
