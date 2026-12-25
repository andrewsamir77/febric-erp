"""قفل الفترة بيتفحص جوه القيد وحركة المخزن، مش في الشاشات بس.

مراجعة 25 ديسمبر، بند 9: مع قفل لحد 31 ديسمبر اتقبل إذن صباغة وتحويل مخازن
وإلغاء بتاريخ 20 ديسمبر، لأن الفحص كان في بعض الشاشات بس.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db, demo_seed
from app.errors import BusinessError
from app.services import (accounting, adjustment, context, documents, dye, lock,
                          purchases, sales, stock, transfers)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
demo_seed.seed()
context.set_user(auth.login("admin", "admin"))
WH = db.query("SELECT id FROM warehouses ORDER BY id LIMIT 1")[0]["id"]
WH2 = db.query("SELECT id FROM warehouses ORDER BY id DESC LIMIT 1")[0]["id"]
CUS = db.query("SELECT id FROM customers ORDER BY id LIMIT 1")[0]["id"]
DH = db.query("SELECT id FROM dyehouses ORDER BY id LIMIT 1")[0]["id"]

p_old = purchases.create_purchase("ready", "2026-12-10", 1, WH, "LOCK-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10,
     "price": 80, "sale_price": 150}])
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
               (p_old["doc_id"],))[0]["lot_id"]
inv = sales.create_sale("2026-12-12", CUS, None, "cash", "LOCK-S1", "", [
    {"lot_id": lot, "kilos": 10, "count_tops": 1}], warehouse_id=WH)

p_unpriced = purchases.create_purchase("raw", "2026-12-11", 1, DH, "LOCK-2", "", [
    {"product_id": 1, "kilos": 50, "count_tops": 5}])

lock.set_lock("2026-12-31")
check("القفل اتسجل", str(lock.lock_date()) == "2026-12-31", lock.lock_date())

raw = purchases.create_purchase("raw", "2027-01-02", 1, DH, "LOCK-3", "", [
    {"product_id": 1, "kilos": 40, "count_tops": 4}])
rlot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                (raw["doc_id"],))[0]["lot_id"]
err = None
try:
    dye.create_dye_receipt("2026-12-20", DH, WH, "LOCK-N1", "", [
        {"lot_id": rlot, "raw_kilos": 40, "finished_kilos": 36, "count_tops": 4}])
except BusinessError as ex:
    err = ex
check("إذن صباغة بتاريخ مقفول مرفوض", err is not None, err)

err = None
try:
    transfers.create_warehouse_transfer("2026-12-20", WH, WH2, "LOCK-T1", "", [
        {"lot_id": lot, "kilos": 5, "count_tops": 1}])
except BusinessError as ex:
    err = ex
check("تحويل مخازن بتاريخ مقفول مرفوض", err is not None, err)

err = None
try:
    documents.cancel_document("sales_invoices", inv["doc_id"], "اختبار القفل")
except BusinessError as ex:
    err = ex
check("إلغاء فاتورة جوه الفترة المقفولة مرفوض", err is not None, err)

err = None
try:
    adjustment.create("2026-12-20", WH, "decrease", "stocktake", "اختبار", "",
                      [{"lot_id": lot, "kilos": Decimal("1")}])
except BusinessError as ex:
    err = ex
check("تسوية مخزون بتاريخ مقفول مرفوضة", err is not None, err)

err = None
try:
    with db.transaction() as cur:
        accounting.post_entry(cur, "2026-12-20", "قيد اختبار", [
            (accounting.account(accounting.INVENTORY)["id"], 10, 0, ""),
            (accounting.account(accounting.CAPITAL)["id"], 0, 10, "")],
            source_type="test", source_id=0)
except BusinessError as ex:
    err = ex
check("post_entry بيرفض تاريخ مقفول", err is not None, err)

err = None
try:
    with db.transaction() as cur:
        stock.post(cur, "test", 0, lot, WH, 1, 1, doc_date="2026-12-20")
except BusinessError as ex:
    err = ex
check("stock.post بيرفض تاريخ مقفول", err is not None, err)

lns = purchases.lines_with_ids(p_unpriced["doc_id"])
purchases.set_prices(p_unpriced["doc_id"], {lns[0]["id"]: "60"})
ent = accounting.entries("purchases", p_unpriced["doc_id"])
check("تسعير مستند قديم مسموح", len(ent) == 1, len(ent))
check("والقيد بتاريخ أول يوم مفتوح",
      str(ent[0]["entry_date"]) == "2027-01-01", ent[0]["entry_date"])
check("وتاريخ المستند نفسه ما اتغيرش",
      str(db.query("SELECT doc_date FROM purchases WHERE id = %s",
                   (p_unpriced["doc_id"],))[0]["doc_date"]) == "2026-12-11")

# 9) إلغاء إداري بمخوّل: القيد العكسي بيتحط في الشهر المفتوح
documents.cancel_document("sales_invoices", inv["doc_id"], "إلغاء إداري", in_open_month=True)
rev = db.query(
    "SELECT e.entry_date FROM journal_entries e WHERE e.source_type = 'sales_invoices' "
    "AND e.source_id = %s AND e.reverses_id IS NOT NULL", (inv["doc_id"],))
check("الإلغاء الإداري عمل قيود عكسية", len(rev) == 2, len(rev))
check("والقيود العكسية في الشهر المفتوح (يناير)",
      all(str(r["entry_date"]) == "2027-01-01" for r in rev),
      [str(r["entry_date"]) for r in rev])
check("وحالة الفاتورة بقت ملغية",
      db.query("SELECT status FROM sales_invoices WHERE id = %s",
               (inv["doc_id"],))[0]["status"] == "cancelled")

ok = sales.create_sale("2027-01-05", CUS, None, "cash", "LOCK-S2", "", [
    {"lot_id": lot, "kilos": 5, "count_tops": 1}], warehouse_id=WH)
check("مستند بعد القفل شغال", ok["doc_id"] is not None)

lock.set_lock("")
print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات قفل الفترة نجحت.")
