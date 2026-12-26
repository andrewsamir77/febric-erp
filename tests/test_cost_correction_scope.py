"""تصحيح التكلفة: المباع الفعلي، الطرف المقابل، الأجزاء المحوّلة، وقاعدة الترتيب."""
import os
import sys
from decimal import Decimal as D

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.errors import BusinessError
from app.services import accounting, codes, context, documents, dye, purchases, returns, sales, samples, small_ops, transfers
from app.services import cost_correction as cc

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


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
context.set_user(auth.login("admin", "admin"))


def bal(code):
    return accounting.account_balance(code)


def gap():
    value = db.query("SELECT COALESCE(SUM(ROUND(b.kilos*l.cost_per_kg,2)),0) v "
                     "FROM stock_balances b JOIN lots l ON l.id=b.lot_id")[0]["v"]
    return abs(bal("1300") - D(value))


def lot_of(doc_id):
    return db.query("SELECT lot_id FROM purchase_lines WHERE doc_id=%s", (doc_id,))[0]["lot_id"]


def ready(tag):
    p = purchases.create_purchase("ready", "2026-12-10", 1, 1, tag, "", [
        {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10,
         "price": 60, "sale_price": 100}])
    return lot_of(p["doc_id"])


def sell(c, lot, kilos):
    return sales.create_sale("2026-12-11", c, None, "credit", "S", "",
                             [{"lot_id": lot, "kilos": kilos, "count_tops": 1}], warehouse_id=1)


def fix(lot, new, **kw):
    return cc.create("2026-12-14", "تكلفة غلط", [{"lot_id": lot, "new_cost": D(new)}], **kw)


cust = codes.save("customers", None, {"name": "cc"})

for sold, tag in ((70, "a"), (100, "b")):
    lot = ready(tag)
    sell(cust, lot, sold)
    r = fix(lot, "70")
    check(f"باع {sold}: فرق المبيعات", r["cogs"] == D(sold * 10), r)
    check(f"باع {sold}: فرق المخزون", r["inventory"] == D((100 - sold) * 10), r)
    check(f"باع {sold}: 1300 مطابق", gap() < D("0.1"), gap())

lot = ready("c")
sell(cust, lot, 40)
rt = returns.create_customer_return("2026-12-12", cust, None, "R", "",
                                    [{"lot_id": lot, "kilos": 20, "count_tops": 1}], warehouse_id=1)
documents.cancel_document("returns_customer", rt["doc_id"], "x")
r = fix(lot, "70")
check("المرتجع الملغي محسوب في المباع", r["cogs"] == D("400"), r)

lot = ready("d")
w2 = codes.save("warehouses", None, {"name": "cc2"})
transfers.create_warehouse_transfer("2026-12-12", 1, w2, "", "",
                                    [{"lot_id": lot, "kilos": 40, "count_tops": 4}])
r = fix(lot, "70")
costs = {D(x["cost_per_kg"]) for x in db.query(
    "SELECT cost_per_kg FROM lots WHERE id=%s OR parent_lot_id=%s", (lot, lot))}
check("التكلفة وصلت للجزء المحوّل", costs == {D("70")} and r["inventory"] == D("1000"), (costs, r))
documents.cancel_document("cost_corrections", r["doc_id"], "x")
check("إلغاء التصحيح رجّع الاتنين", gap() < D("0.1"), gap())

p = purchases.create_purchase("raw", "2026-12-10", 1, 1, "e", "", [
    {"product_id": 1, "kilos": 100, "count_tops": 10, "price": 50}])
rc = dye.create_dye_receipt("2026-12-11", 1, 1, "d", "", [
    {"lot_id": lot_of(p["doc_id"]), "raw_kilos": 100, "finished_kilos": 90, "count_tops": 9,
     "color_id": 1, "dye_price": 20, "pack_price": 0}])
fl = db.query("SELECT lot_id, cost_per_kg FROM dye_receipt_lines WHERE doc_id=%s", (rc["doc_id"],))[0]
owed = bal("2200-1")
small_ops.add_costs("2026-12-12", rc["doc_id"], "غلط", [{"kind": "finishing", "amount": 900}])
db.query("UPDATE lots SET sale_price=200 WHERE id=%s", (fl["lot_id"],))
sell(cust, fl["lot_id"], 30)
r = fix(fl["lot_id"], str(fl["cost_per_kg"]), party_type="dyehouse", party_id=1)
check("حساب المصبغة رجع", abs(bal("2200-1") - owed) < D("0.1"), (owed, bal("2200-1")))
msg = refused(lambda: small_ops.add_costs("2026-12-15", rc["doc_id"], "",
                                          [{"kind": "finishing", "amount": 90}]))
check("تحديث تكلفة بعد تصحيح بيترفض", msg and "تصحيح تكلفة" in msg, msg)
check("1300 مطابق بعد المصبغة", gap() < D("0.1"), gap())

dh2 = codes.save("dyehouses", None, {"name": "cc-dh"})
p = purchases.create_purchase("raw", "2026-12-10", 1, 1, "f", "", [
    {"product_id": 1, "kilos": 100, "count_tops": 10, "price": 50}])
lot = lot_of(p["doc_id"])
t = transfers.create_dye_transfer("2026-12-11", 1, dh2, "", "",
                                  [{"lot_id": lot, "kilos": 40, "count_tops": 4}])
sub = db.query("SELECT lot_id FROM dye_transfer_lines WHERE doc_id=%s", (t["doc_id"],))[0]["lot_id"]
returns.create_supplier_return("raw", "2026-12-12", 1, "1", "",
                               [{"lot_id": sub, "kilos": 30, "count_tops": 3}], dyehouse_id=dh2)
msg = refused(lambda: documents.cancel_document("dye_transfers", t["doc_id"], "x"))
check("مرتجع الخام بيمنع إلغاء التحويل", msg is not None, msg)

# ===== إضافة مننا فوق patch المراجع =====

# 1) طرف الخزينة: الفرق لازم يروح حساب الخزينة الصح (بنك 1110 مش نقدية 1100)
bank = codes.save("treasuries", None, {"name": "cc-bank", "kind": "bank"})
lot = ready("g")
fix(lot, "70", party_type="treasury", party_id=bank)
check("طرف خزينة بنك اتقيّد على 1110", bal(f"1110-{bank}") == D("-1000"), bal(f"1110-{bank}"))
check("مفيش حساب نقدية اتعمل بالغلط",
      not db.query("SELECT 1 FROM accounts WHERE code=%s", (f"1100-{bank}",)))
cash = codes.save("treasuries", None, {"name": "cc-cash", "kind": "cash"})
lot = ready("g2")
fix(lot, "70", party_type="treasury", party_id=cash)
check("طرف خزينة نقدية على 1100", bal(f"1100-{cash}") == D("-1000"), bal(f"1100-{cash}"))

# 2) تسعير أمر الشراء بعد تصحيح التكلفة بيترفض
p = purchases.create_purchase("ready", "2026-12-10", 1, 1, "h", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10,
     "price": 60, "sale_price": 100}])
line = db.query("SELECT id, lot_id FROM purchase_lines WHERE doc_id=%s", (p["doc_id"],))[0]
fix(line["lot_id"], "70")
msg = refused(lambda: purchases.set_prices(p["doc_id"], {line["id"]: "75"}))
check("تسعير أمر شراء بعد تصحيح بيترفض", msg and "تصحيح تكلفة" in msg, msg)
check("سعر السطر ما اتغيرش",
      D(db.query("SELECT price FROM purchase_lines WHERE id=%s", (line["id"],))[0]["price"]) == D("60"))

# 3) تسعير استلام مصبغة بعد تصحيح التكلفة بيترفض
p = purchases.create_purchase("raw", "2026-12-10", 1, 1, "i", "", [
    {"product_id": 1, "kilos": 100, "count_tops": 10, "price": 50}])
rc = dye.create_dye_receipt("2026-12-11", 1, 1, "i", "", [
    {"lot_id": lot_of(p["doc_id"]), "raw_kilos": 100, "finished_kilos": 90,
     "count_tops": 9, "color_id": 1, "dye_price": 20, "pack_price": 0}])
dl = db.query("SELECT id, lot_id FROM dye_receipt_lines WHERE doc_id=%s", (rc["doc_id"],))[0]
fix(dl["lot_id"], str(D("70")))
msg = refused(lambda: dye.set_dye_prices(rc["doc_id"],
                                         {dl["id"]: {"dye_price": "25", "pack_price": "0"}}))
check("تسعير استلام مصبغة بعد تصحيح بيترفض", msg and "تصحيح تكلفة" in msg, msg)

# 4) إلغاء تصحيح بعد بيع كامل: COGS يرجع صفر و1300 مطابق وتكلفة اللوط ترجع
lot = ready("j")
sell(cust, lot, 100)
cogs0 = bal("5100")
r = fix(lot, "70")
check("بيع كامل: COGS فرق كامل", r["cogs"] == D("1000") and r["inventory"] == 0, r)
documents.cancel_document("cost_corrections", r["doc_id"], "x")
cost_back = D(db.query("SELECT cost_per_kg FROM lots WHERE id=%s", (lot,))[0]["cost_per_kg"])
check("إلغاء تصحيح بعد بيع: COGS رجع", bal("5100") == cogs0, (cogs0, bal("5100")))
check("إلغاء تصحيح بعد بيع: التكلفة رجعت", cost_back == D("60"), cost_back)
check("إلغاء تصحيح بعد بيع: 1300 مطابق", gap() < D("0.1"), gap())

# 5) لوط مخزونه صفر ومبيعاته صفر: التصحيح بيترفض
lot = ready("k")
samples.create_sample("2026-12-12", cust, 1, "1", "",
                      [{"lot_id": lot, "kilos": 100, "count_tops": 10}])
msg = refused(lambda: fix(lot, "70"))
check("لوط من غير رصيد ولا مبيعات بيترفض", msg and "مفيش رصيد ولا مبيعات" in msg, msg)

# 6) التكلفة الجديدة صفر أو سالبة مرفوضة
lot = ready("m")
for bad in ("0", "-5"):
    msg = refused(lambda bad=bad: fix(lot, bad))
    check(f"تكلفة جديدة {bad} مرفوضة", msg and "أكبر من صفر" in msg, msg)
check("التكلفة ما اتغيرتش بعد الرفض",
      D(db.query("SELECT cost_per_kg FROM lots WHERE id=%s", (lot,))[0]["cost_per_kg"]) == D("60"))

# الجزء المحوّل لمخزن تاني جزء من نفس الإذن: تصحيحه أو تقييمه يمنع تحديث التكلفة
from app.services import revaluation
for n, kind in enumerate(("correction", "revaluation")):
    p = purchases.create_purchase("raw", "2026-12-10", 1, 1, f"sub{n}", "", [
        {"product_id": 1, "kilos": 100, "count_tops": 10, "price": 50}])
    rc = dye.create_dye_receipt("2026-12-11", 1, 1, "d", "", [
        {"lot_id": lot_of(p["doc_id"]), "raw_kilos": 100, "finished_kilos": 90,
         "count_tops": 9, "color_id": 1, "dye_price": 20, "pack_price": 0}])
    fl = db.query("SELECT lot_id FROM dye_receipt_lines WHERE doc_id=%s",
                  (rc["doc_id"],))[0]["lot_id"]
    wh = codes.save("warehouses", None, {"name": f"sub-wh{n}"})
    t = transfers.create_warehouse_transfer("2026-12-12", 1, wh, "", "",
                                            [{"lot_id": fl, "kilos": 40, "count_tops": 4}])
    part = db.query("SELECT new_lot_id n FROM transfer_lines WHERE doc_id=%s",
                    (t["doc_id"],))[0]["n"]
    if kind == "correction":
        fix(part, "100")
    else:
        revaluation.create("2026-12-13", wh, "", [{"lot_id": part, "new_cost": D("100")}])
    msg = refused(lambda: small_ops.add_costs("2026-12-15", rc["doc_id"], "",
                                              [{"kind": "finishing", "amount": 90}]))
    check(f"تحديث تكلفة بعد {kind} على الجزء المحوّل بيترفض", msg is not None, msg)

# إلغاء التحويل بعد مستند ساري على الجزء المحوّل بيترفض
from app.services import adjustment
lot = ready("adj")
wh = codes.save("warehouses", None, {"name": "adj-wh"})
t = transfers.create_warehouse_transfer("2026-12-12", 1, wh, "", "",
                                        [{"lot_id": lot, "kilos": 40, "count_tops": 4}])
part = db.query("SELECT new_lot_id n FROM transfer_lines WHERE doc_id=%s",
                (t["doc_id"],))[0]["n"]
ad = adjustment.create("2026-12-13", wh, "increase", "stocktake", "", "",
                       [{"lot_id": part, "kilos": D("1"), "count_tops": 0}])
msg = refused(lambda: documents.cancel_document("transfers", t["doc_id"], "x"))
check("إلغاء تحويل وعلى الجزء المحوّل تسوية بيترفض", msg is not None, msg)
documents.cancel_document("adjustments", ad["doc_id"], "x")
documents.cancel_document("transfers", t["doc_id"], "x")
check("بعد إلغاء التسوية التحويل بيتلغي و1300 مطابق", gap() < D("0.1"), gap())

# تعديل فاتورة كان عليها مرتجع ملغي ما بيقعش
lot = ready("edit")
inv = sell(cust, lot, 10)
rt = returns.create_customer_return("2026-12-12", cust, None, "R", "",
                                    [{"lot_id": lot, "kilos": 5, "count_tops": 0}], warehouse_id=1)
documents.cancel_document("returns_customer", rt["doc_id"], "x")
documents.edit_sales_invoice(inv["doc_id"], "2026-12-11", cust, None, "credit", "S", "",
                             [{"lot_id": lot, "kilos": 8, "count_tops": 1}], warehouse_id=1)
check("تعديل فاتورة بعد مرتجع ملغي", gap() < D("0.1"), gap())

# ===== إضافة مننا فوق patch المراجع (الجولة التانية) =====

# 7) بيع على الجزء المحوّل بيمنع إلغاء التحويل
lot = ready("sp")
wh = codes.save("warehouses", None, {"name": "sp-wh"})
t = transfers.create_warehouse_transfer("2026-12-12", 1, wh, "", "",
                                        [{"lot_id": lot, "kilos": 40, "count_tops": 4}])
part = db.query("SELECT new_lot_id n FROM transfer_lines WHERE doc_id=%s", (t["doc_id"],))[0]["n"]
sales.create_sale("2026-12-13", cust, None, "credit", "S", "",
                  [{"lot_id": part, "kilos": 5, "count_tops": 1}], warehouse_id=wh)
msg = refused(lambda: documents.cancel_document("transfers", t["doc_id"], "x"))
check("بيع على الجزء المحوّل بيمنع إلغاء التحويل", msg is not None, msg)

# 8) عينة على الجزء المحوّل بتمنع إلغاء التحويل
lot = ready("smp")
wh = codes.save("warehouses", None, {"name": "smp-wh"})
t = transfers.create_warehouse_transfer("2026-12-12", 1, wh, "", "",
                                        [{"lot_id": lot, "kilos": 40, "count_tops": 4}])
part = db.query("SELECT new_lot_id n FROM transfer_lines WHERE doc_id=%s", (t["doc_id"],))[0]["n"]
samples.create_sample("2026-12-13", cust, wh, "2", "",
                      [{"lot_id": part, "kilos": 2, "count_tops": 0}])
msg = refused(lambda: documents.cancel_document("transfers", t["doc_id"], "x"))
check("عينة على الجزء المحوّل بتمنع إلغاء التحويل", msg is not None, msg)

# 9) سلسلة تحويلين: أ←ب←ج
lot = ready("ch")
wa = codes.save("warehouses", None, {"name": "ch-a"})
wb = codes.save("warehouses", None, {"name": "ch-b"})
t1 = transfers.create_warehouse_transfer("2026-12-12", 1, wa, "", "",
                                         [{"lot_id": lot, "kilos": 40, "count_tops": 4}])
b = db.query("SELECT new_lot_id n FROM transfer_lines WHERE doc_id=%s", (t1["doc_id"],))[0]["n"]
t2 = transfers.create_warehouse_transfer("2026-12-13", wa, wb, "", "",
                                         [{"lot_id": b, "kilos": 20, "count_tops": 2}])
msg = refused(lambda: documents.cancel_document("transfers", t1["doc_id"], "x"))
check("سلسلة: إلغاء التحويل الأول ممنوع والتاني ساري", msg is not None, msg)
documents.cancel_document("transfers", t2["doc_id"], "x")
check("سلسلة: إلغاء التحويل التاني تم و1300 مطابق", gap() < D("0.1"), gap())
documents.cancel_document("transfers", t1["doc_id"], "x")
check("سلسلة: وبعدها الأول تم و1300 مطابق", gap() < D("0.1"), gap())

# 10) جزء شقيق: تصحيح على جزء ما بيمنعش إلغاء تحويل الجزء التاني
lot = ready("sib")
w1 = codes.save("warehouses", None, {"name": "sib-1"})
w2 = codes.save("warehouses", None, {"name": "sib-2"})
ta = transfers.create_warehouse_transfer("2026-12-12", 1, w1, "", "",
                                         [{"lot_id": lot, "kilos": 30, "count_tops": 3}])
tb = transfers.create_warehouse_transfer("2026-12-12", 1, w2, "", "",
                                         [{"lot_id": lot, "kilos": 30, "count_tops": 3}])
pa = db.query("SELECT new_lot_id n FROM transfer_lines WHERE doc_id=%s", (ta["doc_id"],))[0]["n"]
fix(pa, "70")
msg = refused(lambda: documents.cancel_document("transfers", tb["doc_id"], "x"))
check("تصحيح على جزء شقيق ما بيمنعش إلغاء التحويل التاني", msg is None, msg)
check("بعد إلغاء التحويل الشقيق 1300 مطابق", gap() < D("0.1"), gap())

# تحويل اللوط كله وبعده مستند ساري: الإلغاء يترفض لحد ما المستند يتلغي
lot = ready("whole")
wh = codes.save("warehouses", None, {"name": "whole-wh"})
t = transfers.create_warehouse_transfer("2026-12-12", 1, wh, "", "",
                                        [{"lot_id": lot, "kilos": 100, "count_tops": 10}])
rv = revaluation.create("2026-12-13", wh, "", [{"lot_id": lot, "new_cost": D("90")}])
msg = refused(lambda: documents.cancel_document("transfers", t["doc_id"], "x"))
check("إلغاء تحويل اللوط كله وبعده إعادة تقييم بيترفض", msg is not None, msg)
documents.cancel_document("revaluations", rv["doc_id"], "x")
documents.cancel_document("transfers", t["doc_id"], "x")
check("بعد إلغاء التقييم التحويل بيتلغي و1300 مطابق", gap() < D("0.1"), gap())

# تحديث تكلفة اتلغى ينفع يتسجل تاني بنفس البنود
p = purchases.create_purchase("raw", "2026-12-10", 1, 1, "readd", "", [
    {"product_id": 1, "kilos": 100, "count_tops": 10, "price": 50}])
rc = dye.create_dye_receipt("2026-12-11", 1, 1, "d", "", [
    {"lot_id": lot_of(p["doc_id"]), "raw_kilos": 100, "finished_kilos": 90, "count_tops": 9,
     "color_id": 1, "dye_price": 20, "pack_price": 0}])
items = [{"kind": "finishing", "amount": 900}]
small_ops.add_costs("2026-12-12", rc["doc_id"], "", items)
first = db.query("SELECT id FROM dye_updates WHERE receipt_id=%s", (rc["doc_id"],))[0]["id"]
documents.cancel_document("dye_updates", first, "x")
check("إعادة تسجيل تحديث ملغي بتتقبل",
      refused(lambda: small_ops.add_costs("2026-12-12", rc["doc_id"], "", items)) is None)
check("ولسه التكرار الساري بيترفض",
      refused(lambda: small_ops.add_costs("2026-12-12", rc["doc_id"], "", items)) is not None)
check("1300 مطابق بعد إعادة التسجيل", gap() < D("0.1"), gap())

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
