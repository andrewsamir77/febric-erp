"""قاعدة الترتيب (مراجعة 26 ديسمبر): مينفعش تلغي مستند ووراه مستند ساري على نفس اللوط.

الرسالة لازم تقول نوع المستند اللي مانع ورقمه وتاريخه، وإنه لازم يتلغي الأول.
"""
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.errors import BusinessError
from app.services import (adjustment, context, documents, dye, opening, pricing,
                          purchases, returns, revaluation, sales, samples,
                          small_ops, transfers)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def refused(fn):
    try:
        fn()
    except BusinessError as ex:
        return str(ex)
    return None


def ready_lot(date="2026-12-01", kilos=100, cost="50"):
    p = purchases.create_purchase("ready", date, 1, 1, "CO-%s" % date, "", [
        {"product_id": 1, "color_id": 1, "kilos": kilos, "count_tops": 10}])
    purchases.set_prices(p["doc_id"],
                         {r["id"]: cost for r in purchases.lines_with_ids(p["doc_id"])})
    lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                   (p["doc_id"],))[0]["lot_id"]
    pricing.set_lot_sale_price(lot, "90")
    return p, lot


def raw_lot(date="2026-12-02", kilos=60, cost="40"):
    p = purchases.create_purchase("raw", date, 1, 1, "CR-%s" % date, "", [
        {"product_id": 1, "color_id": 1, "kilos": kilos, "count_tops": 6}])
    purchases.set_prices(p["doc_id"],
                         {r["id"]: cost for r in purchases.lines_with_ids(p["doc_id"])})
    lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                   (p["doc_id"],))[0]["lot_id"]
    return p, lot


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
context.set_user(auth.login("admin", "admin"))

# ============ 1) إعادة تقييم مرتين وإلغاء الأولى ============
_, lot = ready_lot("2026-12-01")
r1 = revaluation.create("2026-12-10", 1, "أول تقييم", [{"lot_id": lot, "new_cost": "60"}])
r2 = revaluation.create("2026-12-11", 1, "تاني تقييم", [{"lot_id": lot, "new_cost": "70"}])
msg = refused(lambda: documents.cancel_document("revaluations", r1["doc_id"], "غلط"))
check("تقييمين: إلغاء الأول بيترفض", msg is not None, msg)
check("تقييمين: الرسالة بتقول إعادة تقييم ورقم المستند المانع",
      msg is not None and "إعادة تقييم" in msg and str(r2["sys_no"]) in msg, msg)
check("تقييمين: الرسالة بتقول الغيه الأول",
      msg is not None and "الغيه الأول" in msg, msg)
check("تقييمين: الأول لسه مرحّل",
      db.query("SELECT status FROM revaluations WHERE id = %s",
               (r1["doc_id"],))[0]["status"] == "posted")
documents.cancel_document("revaluations", r2["doc_id"], "التاني غلط")
check("تقييمين: إلغاء التاني اتنفّذ",
      db.query("SELECT status FROM revaluations WHERE id = %s",
               (r2["doc_id"],))[0]["status"] == "cancelled")
documents.cancel_document("revaluations", r1["doc_id"], "وبعدين الأول")
check("تقييمين: الأول اتلغى بعد التاني",
      db.query("SELECT status FROM revaluations WHERE id = %s",
               (r1["doc_id"],))[0]["status"] == "cancelled")

# ============ 2) تحويل ثم إعادة تقييم جزء ثم إلغاء التحويل ============
_, lot2 = ready_lot("2026-12-02")
t1 = transfers.create_warehouse_transfer("2026-12-12", 1, 2, "CT-1", "", [
    {"lot_id": lot2, "kilos": 30, "count_tops": 3}])
sub = db.query("SELECT new_lot_id FROM transfer_lines WHERE doc_id = %s",
               (t1["doc_id"],))[0]["new_lot_id"]
r3 = revaluation.create("2026-12-13", 2, "تقييم الجزء", [{"lot_id": sub, "new_cost": "65"}])
msg = refused(lambda: documents.cancel_document("transfers", t1["doc_id"], "تحويل غلط"))
check("تحويل+تقييم: إلغاء التحويل بيترفض", msg is not None, msg)
check("تحويل+تقييم: الرسالة بتقول إعادة تقييم",
      msg is not None and "إعادة تقييم" in msg, msg)

# ============ 3) تحويل مصبغة ثم مرتجع مورد ثم إلغاء التحويل ============
_, raw = raw_lot("2026-12-03")
dt = transfers.create_dye_transfer("2026-12-14", 1, 2, "CD-1", "", [{"lot_id": raw}])
rr = returns.create_supplier_return("raw", "2026-12-15", 1, "CRET-1", "", [
    {"lot_id": raw, "kilos": 5, "count_tops": 0}], dyehouse_id=2)
msg = refused(lambda: documents.cancel_document("dye_transfers", dt["doc_id"], "تحويل غلط"))
check("تحويل مصبغة+مرتجع: إلغاء التحويل بيترفض", msg is not None, msg)
check("تحويل مصبغة+مرتجع: الرسالة بتقول مرتجع المورد",
      msg is not None and "مرتجع" in msg, msg)

# ============ 4) رصيد افتتاحي ثم تحويل جزء ثم إلغاء الافتتاحي ============
o1 = opening.save_opening("ready_stock", "2026-12-16", [
    {"lot_no": "CO-OPEN", "product_id": 1, "color_id": 1, "kilos": 50,
     "count_tops": 5, "cost_per_kg": "30", "warehouse_id": 1}], "افتتاحي")
op_lot = db.query("SELECT id FROM lots WHERE lot_no = 'CO-OPEN'")[0]["id"]
t2 = transfers.create_warehouse_transfer("2026-12-17", 1, 2, "CT-2", "", [
    {"lot_id": op_lot, "kilos": 20, "count_tops": 2}])
msg = refused(lambda: documents.cancel_document("opening", o1["doc_id"], "افتتاحي غلط"))
check("افتتاحي+تحويل: إلغاء الافتتاحي بيترفض", msg is not None, msg)
check("افتتاحي+تحويل: الرسالة بتقول التحويل بين المخازن",
      msg is not None and "تحويل" in msg, msg)

# ============ 5) تحديث تكلفة بعد بيع ============
p3, lot3 = raw_lot("2026-12-04")
rec = dye.create_dye_receipt("2026-12-05", 1, 1, "CDR-1", "", [
    {"lot_id": lot3, "raw_kilos": 60, "finished_kilos": 54, "count_tops": 5,
     "color_id": 1}])
dl = dye.lines_with_ids(rec["doc_id"])[0]
dye.set_dye_prices(rec["doc_id"], {dl["id"]: {"dye_price": "12", "pack_price": "2"}})
pricing.set_lot_sale_price(lot3, "150")
u1 = small_ops.add_costs("2026-12-06", rec["doc_id"], "إضافات",
                         [{"kind": "additions", "amount": Decimal("400")}],
                         party_type="supplier", party_id=1)
sales.create_sale("2026-12-07", 1, None, "cash", "CS-1", "", [
    {"lot_id": lot3, "kilos": 10, "count_tops": 1}], warehouse_id=1)
msg = refused(lambda: documents.cancel_document("dye_updates", u1["doc_id"], "بند غلط"))
check("تحديث بعد بيع: الإلغاء بيترفض", msg is not None, msg)
check("تحديث بعد بيع: الرسالة عربية بتقول المستند المانع مش خطأ قيد",
      msg is not None and "مستند ساري" in msg and "سالب" not in msg, msg)
check("تحديث بعد بيع: الرسالة بتقول فاتورة البيع",
      msg is not None and "فاتورة" in msg, msg)

# ============ 6) فاتورة عليها مرتجع ============
p4, lot4 = ready_lot("2026-12-08")
inv = sales.create_sale("2026-12-09", 1, None, "cash", "CS-2", "", [
    {"lot_id": lot4, "kilos": 20, "count_tops": 2}], warehouse_id=1)
returns.create_customer_return("2026-12-10", 1, None, "CR-2", "", [
    {"lot_id": lot4, "kilos": 5, "count_tops": 0}], warehouse_id=1)
msg = refused(lambda: documents.cancel_document("sales_invoices", inv["doc_id"], "غلط"))
check("فاتورة+مرتجع: الإلغاء بيترفض", msg is not None, msg)
check("فاتورة+مرتجع: الرسالة بتقول مرتجع",
      msg is not None and "مرتجع" in msg, msg)

# ============ 7) مستند لاحق ملغي ما يمنعش ============
p5, lot5 = ready_lot("2026-12-18")
a1 = adjustment.create("2026-12-19", 1, "increase", "stocktake", "", "",
                       [{"lot_id": lot5, "kilos": 5, "count_tops": 0}])
a2 = adjustment.create("2026-12-20", 1, "increase", "stocktake", "", "",
                       [{"lot_id": lot5, "kilos": 3, "count_tops": 0}])
documents.cancel_document("adjustments", a2["doc_id"], "التاني غلط")
msg = refused(lambda: documents.cancel_document("adjustments", a1["doc_id"], "الأول كمان"))
check("مستند لاحق ملغي ما بيمنعش إلغاء اللي قبله", msg is None, msg)

# ============ 8) التضييق: البيع/المرتجع/العينة ما بيمنعوش ============
_, lot6 = ready_lot("2026-12-26", kilos=100)
adj = adjustment.create("2026-12-27", 1, "increase", "stocktake", "", "",
                        [{"lot_id": lot6, "kilos": 30, "count_tops": 0}])
sales.create_sale("2026-12-28", 1, None, "cash", "CS-8", "", [
    {"lot_id": lot6, "kilos": 10, "count_tops": 1}], warehouse_id=1)
msg = refused(lambda: documents.cancel_document("adjustments", adj["doc_id"], "زيادة غلط"))
check("بيع بعد التسوية ما بيمنعش إلغاء التسوية", msg is None, msg)
check("التسوية اتلغت فعلًا",
      db.query("SELECT status FROM adjustments WHERE id = %s",
               (adj["doc_id"],))[0]["status"] == "cancelled")

_, lot7 = ready_lot("2026-12-26", kilos=100)
tr = transfers.create_warehouse_transfer("2026-12-27", 1, 2, "CO-T3", "", [
    {"lot_id": lot7, "kilos": 10, "count_tops": 1}])
sales.create_sale("2026-12-28", 1, None, "cash", "CS-9", "", [
    {"lot_id": lot7, "kilos": 5, "count_tops": 1}], warehouse_id=1)
msg = refused(lambda: documents.cancel_document("transfers", tr["doc_id"], "تحويل غلط"))
check("بيع بعد التحويل ما بيمنعش إلغاء التحويل", msg is None, msg)

_, lot8 = ready_lot("2026-12-26", kilos=20)
tr2 = transfers.create_warehouse_transfer("2026-12-27", 1, 2, "CO-T4", "", [
    {"lot_id": lot8, "kilos": 10, "count_tops": 0}])
sub8 = db.query("SELECT new_lot_id FROM transfer_lines WHERE doc_id = %s",
                (tr2["doc_id"],))[0]["new_lot_id"]
adjustment.create("2026-12-28", 2, "decrease", "damage", "", "",
                  [{"lot_id": sub8, "kilos": 4, "count_tops": 0}])
msg = refused(lambda: documents.cancel_document("transfers", tr2["doc_id"], "تحويل غلط"))
check("التحويل بيترفض لما الرصيد في الوجهة مش كافي", msg is not None, msg)

_, lot9 = ready_lot("2026-12-26", kilos=50)
rv9 = revaluation.create("2026-12-27", 1, "", [{"lot_id": lot9, "new_cost": "70"}])
sales.create_sale("2026-12-28", 1, None, "cash", "CS-10", "", [
    {"lot_id": lot9, "kilos": 5, "count_tops": 1}], warehouse_id=1)
msg = refused(lambda: documents.cancel_document("revaluations", rv9["doc_id"], "تقييم غلط"))
check("إعادة تقييم بعدها بيع لسه بتترفض", msg is not None, msg)
check("الرسالة بتسمي فاتورة البيع",
      msg is not None and "فاتورة" in msg, msg)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
