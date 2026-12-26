"""إلغاء المستندات التسعة بعكس: قيد عكسي + المستند يفضل ملغي + تدقيق + حركة مخزون.

المستندات: مصروف، سحب شريك، تسوية مخزون، إعادة تقييم، عينة، رصيد افتتاحي،
تحويل مخازن، تحويل مصابغ، تحديث إضافات.
"""
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.errors import BusinessError
from app.services import (accounting, adjustment, context, documents, dye, opening,
                          pricing, purchases, revaluation, samples, small_ops,
                          transfers)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def bal(code):
    return Decimal(str(accounting.account_balance(code)))


def live_entries(table, doc_id):
    return db.query(
        "SELECT count(*) AS n FROM journal_entries e WHERE e.source_type = %s "
        "AND e.source_id = %s AND e.reverses_id IS NULL AND NOT EXISTS "
        "(SELECT 1 FROM journal_entries r WHERE r.reverses_id = e.id)",
        (table, doc_id))[0]["n"]


def status_of(table, doc_id):
    return db.query("SELECT status, cancel_reason FROM %s WHERE id = %%s" % table,
                    (doc_id,))[0]


def audit_count(table, doc_id):
    return db.query("SELECT count(*) AS n FROM audit_log WHERE entity = %s "
                    "AND entity_id = %s AND action = 'cancel'", (table, doc_id))[0]["n"]


def stock_in(lot_id, warehouse_id):
    return db.query("SELECT COALESCE(kilos, 0) AS k FROM stock_balances "
                    "WHERE lot_id = %s AND warehouse_id = %s",
                    (lot_id, warehouse_id))[0]["k"] if db.query(
        "SELECT 1 FROM stock_balances WHERE lot_id = %s AND warehouse_id = %s",
        (lot_id, warehouse_id)) else Decimal("0")


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
context.set_user(auth.login("admin", "admin"))

# لوط جاهز مسعّر في مخزن 1
p = purchases.create_purchase("ready", "2026-12-01", 1, 1, "CE-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10}])
purchases.set_prices(p["doc_id"],
                     {r["id"]: "50" for r in purchases.lines_with_ids(p["doc_id"])})
LOT = db.query("SELECT id FROM lots WHERE lot_no = %s", ("P%04d/1" % p["sys_no"],))[0]["id"]
pricing.set_lot_sale_price(LOT, "80")

# ================= 1) مصروف =================
exp = db.query("SELECT e.* FROM expenses e LIMIT 1")
from app.services import cash, codes
T = codes.save("treasuries", None, {"name": "خزينة إلغاء", "kind": "cash"})
ET = codes.save("expense_types", None, {"name": "كهربا إلغاء"})
PAR = codes.save("partners", None, {"name": "شريك إلغاء"})
before = bal("5100")
e1 = cash.create_expense("2026-12-15", ET, T, Decimal("300"), "كهربا")
documents.cancel_document("expenses", e1["doc_id"], "اتسجل بالغلط")
check("مصروف: القيد اتعكس", live_entries("expenses", e1["doc_id"]) == 0)
check("مصروف: الرصيد رجع", bal("5100") == before, bal("5100") - before)
check("مصروف: حالته ملغي", status_of("expenses", e1["doc_id"])["status"] == "cancelled")
check("مصروف: في التدقيق", audit_count("expenses", e1["doc_id"]) == 1)

# ================= 2) سحب شريك =================
w1 = cash.create_partner_withdrawal("2026-12-14", PAR, T, Decimal("100"), "سحب")
documents.cancel_document("partner_withdrawals", w1["doc_id"], "سحب مكرر")
check("سحب شريك: القيد اتعكس", live_entries("partner_withdrawals", w1["doc_id"]) == 0)
check("سحب شريك: حالته ملغي",
      status_of("partner_withdrawals", w1["doc_id"])["status"] == "cancelled")

# ================= 3) تسوية مخزون =================
k0 = stock_in(LOT, 1)
a1 = adjustment.create("2026-12-16", 1, "increase", "stocktake", "", "", [
    {"lot_id": LOT, "kilos": 10, "count_tops": 1}])
check("تسوية: الرصيد زاد", stock_in(LOT, 1) == k0 + 10, stock_in(LOT, 1))
documents.cancel_document("adjustments", a1["doc_id"], "جرد غلط")
check("تسوية: الرصيد رجع", stock_in(LOT, 1) == k0, stock_in(LOT, 1))
check("تسوية: القيد اتعكس", live_entries("adjustments", a1["doc_id"]) == 0)
check("تسوية: حالته ملغي",
      status_of("adjustments", a1["doc_id"])["status"] == "cancelled")

# ================= 4) إعادة تقييم =================
cost0 = db.query("SELECT cost_per_kg FROM lots WHERE id = %s", (LOT,))[0]["cost_per_kg"]
r1 = revaluation.create("2026-12-17", 1, "غلاوة", [{"lot_id": LOT, "new_cost": "60"}])
check("تقييم: التكلفة اتغيرت",
      db.query("SELECT cost_per_kg FROM lots WHERE id = %s", (LOT,))[0]["cost_per_kg"]
      != cost0)
documents.cancel_document("revaluations", r1["doc_id"], "سعر غلط")
check("تقييم: التكلفة رجعت",
      db.query("SELECT cost_per_kg FROM lots WHERE id = %s", (LOT,))[0]["cost_per_kg"]
      == cost0)
check("تقييم: القيد اتعكس", live_entries("revaluations", r1["doc_id"]) == 0)

# ================= 5) عينة =================
k0 = stock_in(LOT, 1)
s1 = samples.create_sample("2026-12-18", 1, 1, "SA-1", "", [
    {"lot_id": LOT, "kilos": 2, "count_tops": 0}])
check("عينة: الرصيد نقص", stock_in(LOT, 1) == k0 - 2, stock_in(LOT, 1))
documents.cancel_document("samples", s1["doc_id"], "عينة اترجعت")
check("عينة: الرصيد رجع", stock_in(LOT, 1) == k0, stock_in(LOT, 1))
check("عينة: القيد اتعكس", live_entries("samples", s1["doc_id"]) == 0)

# ================= 6) رصيد افتتاحي =================
o1 = opening.save_opening("ready_stock", "2026-12-19", [
    {"lot_no": "OP-1", "product_id": 1, "color_id": 1, "kilos": 40,
     "count_tops": 4, "cost_per_kg": "30", "warehouse_id": 1}], "افتتاحي")
op_lot = db.query("SELECT id, status FROM lots WHERE lot_no = 'OP-1'")[0]
check("افتتاحي: اللوط اتعمل ورصيده 40", stock_in(op_lot["id"], 1) == 40,
      stock_in(op_lot["id"], 1))
documents.cancel_document("opening", o1["doc_id"], "رصيد مكرر")
check("افتتاحي: الرصيد بقى صفر", stock_in(op_lot["id"], 1) == 0, stock_in(op_lot["id"], 1))
check("افتتاحي: اللوط اتلغي",
      db.query("SELECT status FROM lots WHERE id = %s", (op_lot["id"],))[0]["status"]
      == "void")
check("افتتاحي: القيد اتعكس", live_entries("opening", o1["doc_id"]) == 0)

# ================= 7) تحويل مخازن =================
# تحويل كامل للوط من مخزن 1 لمخزن 2
t1 = transfers.create_warehouse_transfer("2026-12-20", 1, 2, "TR-1", "", [
    {"lot_id": LOT, "kilos": stock_in(LOT, 1), "count_tops": 10}])
check("تحويل: اللوط بقى في مخزن 2", stock_in(LOT, 2) > 0, stock_in(LOT, 2))
documents.cancel_document("transfers", t1["doc_id"], "تحويل بالغلط")
check("تحويل: الرصيد رجع لمخزن 1", stock_in(LOT, 1) == k0, stock_in(LOT, 1))
check("تحويل: الرصيد صفر في مخزن 2", stock_in(LOT, 2) == 0, stock_in(LOT, 2))
check("تحويل: مخزن اللوط رجع",
      db.query("SELECT warehouse_id FROM lots WHERE id = %s", (LOT,))[0]["warehouse_id"] == 1)
check("تحويل: حالته ملغي",
      status_of("transfers", t1["doc_id"])["status"] == "cancelled")

# ================= 8) تحويل مصابغ =================
pr = purchases.create_purchase("raw", "2026-12-02", 1, 1, "CR-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 60, "count_tops": 6}])
purchases.set_prices(pr["doc_id"],
                     {r["id"]: "40" for r in purchases.lines_with_ids(pr["doc_id"])})
RAW = db.query("SELECT id FROM lots WHERE lot_no = %s", ("R%04d/1" % pr["sys_no"],))[0]["id"]
dt = transfers.create_dye_transfer("2026-12-21", 1, 2, "DT-1", "", [{"lot_id": RAW}])
check("تحويل مصابغ: اللوط بقى عند مصبغة 2",
      db.query("SELECT dyehouse_id FROM lots WHERE id = %s", (RAW,))[0]["dyehouse_id"] == 2)
documents.cancel_document("dye_transfers", dt["doc_id"], "مصبغة غلط")
check("تحويل مصابغ: رجع لمصبغة 1",
      db.query("SELECT dyehouse_id FROM lots WHERE id = %s", (RAW,))[0]["dyehouse_id"] == 1)
check("تحويل مصابغ: حالته ملغي",
      status_of("dye_transfers", dt["doc_id"])["status"] == "cancelled")

# ================= 9) تحديث إضافات =================
rec = dye.create_dye_receipt("2026-12-03", 1, 1, "DR-1", "", [
    {"lot_id": RAW, "raw_kilos": 60, "finished_kilos": 54, "count_tops": 5, "color_id": 1}])
dl = dye.lines_with_ids(rec["doc_id"])[0]
dye.set_dye_prices(rec["doc_id"], {dl["id"]: {"dye_price": "12", "pack_price": "2"}})
pricing.set_lot_sale_price(RAW, "120")
u1 = small_ops.add_costs("2026-12-04", rec["doc_id"], "إضافات أولى",
                         [{"kind": "additions", "amount": Decimal("500")}],
                         party_type="supplier", party_id=1)
inv_after_first = bal("1300")
cost_after_first = db.query("SELECT cost_per_kg FROM dye_receipt_lines WHERE doc_id = %s",
                            (rec["doc_id"],))[0]["cost_per_kg"]
u2 = small_ops.add_costs("2026-12-05", rec["doc_id"], "إضافات تانية",
                         [{"kind": "packing", "amount": Decimal("300")}],
                         party_type="supplier", party_id=1)
check("تحديث: التكلفة زادت بعد التاني",
      db.query("SELECT cost_per_kg FROM dye_receipt_lines WHERE doc_id = %s",
               (rec["doc_id"],))[0]["cost_per_kg"] > cost_after_first)
documents.cancel_document("dye_updates", u2["doc_id"], "بند غلط")
check("تحديث: 1300 رجع زي بعد الأول", bal("1300") == inv_after_first,
      (bal("1300"), inv_after_first))
check("تحديث: تكلفة الكيلو رجعت زي بعد الأول",
      db.query("SELECT cost_per_kg FROM dye_receipt_lines WHERE doc_id = %s",
               (rec["doc_id"],))[0]["cost_per_kg"] == cost_after_first)
check("تحديث: قيد الإذن قيد واحد ساري", live_entries("dye_receipts", rec["doc_id"]) == 1)
check("تحديث: حالته ملغي",
      status_of("dye_updates", u2["doc_id"])["status"] == "cancelled")
check("تحديث: الأول لسه ساري",
      status_of("dye_updates", u1["doc_id"])["status"] == "posted")

# إلغاء مستند ملغي تاني بيترفض
try:
    documents.cancel_document("adjustments", a1["doc_id"], "تاني")
    check("إلغاء مستند ملغي بيترفض", False, "اتقبل")
except BusinessError:
    check("إلغاء مستند ملغي بيترفض", True)

# المستندات لسه في السجل
n = db.query("SELECT count(*) AS n FROM adjustments WHERE id = %s", (a1["doc_id"],))[0]["n"]
check("المستند لسه في السجل (مفيش حذف)", n == 1, n)

# ================= تحويل: الوجهة مش كافية =================
t2 = transfers.create_warehouse_transfer("2026-12-22", 1, 2, "TR-2", "", [
    {"lot_id": LOT, "kilos": 20, "count_tops": 2}])
sub = db.query("SELECT new_lot_id FROM transfer_lines WHERE doc_id = %s",
               (t2["doc_id"],))[0]["new_lot_id"]
adjustment.create("2026-12-23", 2, "decrease", "damage", "", "",
                  [{"lot_id": sub, "kilos": 5, "count_tops": 0}])
err = None
try:
    documents.cancel_document("transfers", t2["doc_id"], "تحويل غلط")
except BusinessError as ex:
    err = ex
check("تحويل: بيترفض لو البضاعة اتحركت من الوجهة", err is not None, err)
check("تحويل: الرسالة بتقول المستند الساري اللي بعده",
      err is not None and ("مستند ساري" in str(err) or "سالب" in str(err)),
      str(err)[:60])
check("تحويل: المستند فضل مرحّل بعد الرفض",
      status_of("transfers", t2["doc_id"])["status"] == "posted")

# ================= تحويل مصابغ جزئي =================
pr2 = purchases.create_purchase("raw", "2026-12-06", 1, 1, "CR-2", "", [
    {"product_id": 1, "color_id": 1, "kilos": 60, "count_tops": 6}])
purchases.set_prices(pr2["doc_id"],
                     {r["id"]: "40" for r in purchases.lines_with_ids(pr2["doc_id"])})
RAW2 = db.query("SELECT id FROM lots WHERE lot_no = %s",
                ("R%04d/1" % pr2["sys_no"],))[0]["id"]
kilos_before = db.query("SELECT kilos FROM lots WHERE id = %s", (RAW2,))[0]["kilos"]
dt2 = transfers.create_dye_transfer("2026-12-24", 1, 2, "DT-2", "", [
    {"lot_id": RAW2, "kilos": 20, "count_tops": 2}])
sub2 = db.query("SELECT lot_id FROM dye_transfer_lines WHERE doc_id = %s",
                (dt2["doc_id"],))[0]["lot_id"]
check("تحويل مصابغ جزئي: اتعمل لوط فرعي", sub2 != RAW2, sub2)
documents.cancel_document("dye_transfers", dt2["doc_id"], "جزء بالغلط")
check("تحويل مصابغ جزئي: الكيلو رجع للأصل",
      db.query("SELECT kilos FROM lots WHERE id = %s", (RAW2,))[0]["kilos"] == kilos_before)
check("تحويل مصابغ جزئي: اللوط الفرعي اتلغي",
      db.query("SELECT status FROM lots WHERE id = %s", (sub2,))[0]["status"] == "void")

# ================= قفل الفترة =================
from app.services import lock
a3 = adjustment.create("2026-12-25", 1, "increase", "stocktake", "", "",
                       [{"lot_id": LOT, "kilos": 1, "count_tops": 0}])
lock.set_lock("2026-12-31")
err = None
try:
    documents.cancel_document("adjustments", a3["doc_id"], "بعد القفل")
except BusinessError as ex:
    err = ex
check("قفل: إلغاء جوه شهر مقفول مرفوض", err is not None, err)
documents.cancel_document("adjustments", a3["doc_id"], "إلغاء إداري", in_open_month=True)
rev = db.query("SELECT e.entry_date FROM journal_entries e WHERE e.source_type = "
               "'adjustments' AND e.source_id = %s AND e.reverses_id IS NOT NULL",
               (a3["doc_id"],))
check("قفل: الإلغاء الإداري عمل قيد عكسي", len(rev) == 1, len(rev))
check("قفل: القيد العكسي في الشهر المفتوح",
      str(rev[0]["entry_date"]) == "2027-01-01", rev[0]["entry_date"] if rev else None)
check("قفل: المستند اتلغي",
      status_of("adjustments", a3["doc_id"])["status"] == "cancelled")
lock.set_lock("")

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
