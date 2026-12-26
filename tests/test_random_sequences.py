"""تسلسلات عشوائية (مراجعة 26 ديسمبر، بند 5): 100 تسلسل من عمليات حقيقية.

بعد كل خطوة بيتأكد إن 1300 (المخزون الجاهز) و1310 (الخام عند المصابغ) مطابقين
للرصيد الفعلي في دفتر المخزن. أي عملية تترفض (زي الإلغاء اللي وراه مستند ساري)
بتتحسب رفض صحيح، والفحص بيكمل بعدها.
"""
import os
import random
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.errors import BusinessError
from app.services import cost_correction
from app.services import (accounting, adjustment, context, documents, dye, opening,
                          pricing, purchases, returns, revaluation, sales, samples,
                          small_ops, transfers)

fails = []
checks = 0
SEEDS = [20261226, 7, 42, 99, 1234]
SEQUENCES_PER_SEED = int(os.environ.get("SEQ_N", "15"))
STEPS = int(os.environ.get("SEQ_STEPS", "20"))
OPS_OK = {}


def check(name, cond, extra=""):
    global checks
    checks += 1
    if cond:
        print("PASS " + name)
    else:
        print("FAIL " + name + ((" | " + str(extra)) if extra else ""))
        fails.append(name)


def bal(code):
    return Decimal(str(accounting.account_balance(code)))


def stock_value_1300():
    rows = db.query(
        "SELECT ROUND(b.kilos * COALESCE(l.cost_per_kg, 0), 2) AS v FROM stock_balances b "
        "JOIN lots l ON l.id = b.lot_id WHERE l.status = 'active' "
        "AND l.stage IN ('ready', 'dyed') AND (b.kilos <> 0 OR b.count_tops <> 0)")
    return sum((Decimal(str(r["v"] or 0)) for r in rows), Decimal("0.00"))


def stock_value_1310():
    rows = db.query(
        "SELECT ROUND(l.kilos * COALESCE(l.cost_per_kg, 0), 2) AS v FROM lots l "
        "WHERE l.status = 'active' AND l.stage = 'raw' AND l.dyehouse_id IS NOT NULL "
        "AND l.received = FALSE AND l.kilos <> 0")
    return sum((Decimal(str(r["v"] or 0)) for r in rows), Decimal("0.00"))


# سماحية التقريب: القيد بيتقرّب لكل حركة والتقرير لكل لوط، فبيفضل فرق قروش.
# الفرق لازم يفضل تحت 10 قروش، وأي فرق أكبر من كده عيب حقيقي.
TOLERANCE = Decimal("0.10")


def invariants(tag):
    v13 = stock_value_1300()
    v13a = stock_value_1310()
    check(f"{tag}: 1300 مطابق للمخزون", abs(bal("1300") - v13) <= TOLERANCE,
          (bal("1300"), v13))
    check(f"{tag}: 1310 مطابق للخام عند المصابغ", abs(bal("1310") - v13a) <= TOLERANCE,
          (bal("1310"), v13a))


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
context.set_user(auth.login("admin", "admin"))
invariants("بداية")

RNG = random.Random(0)


def pick_lot(ready=True, min_kilos=1):
    cond = ("l.stage IN ('ready', 'dyed')" if ready else
            "l.stage = 'raw' AND l.received = FALSE AND l.dyehouse_id IS NOT NULL")
    rows = db.query(
        "SELECT l.id, b.kilos, b.warehouse_id FROM lots l "
        "JOIN stock_balances b ON b.lot_id = l.id "
        "WHERE l.status = 'active' AND b.kilos > %s AND " + cond +
        " ORDER BY l.id DESC LIMIT 20", (min_kilos,))
    if ready and rows:
        return rows[0]
    if not ready:
        rows = db.query(
            "SELECT l.id, l.kilos, l.dyehouse_id FROM lots l WHERE l.status = 'active' "
            "AND l.stage = 'raw' AND l.received = FALSE AND l.dyehouse_id IS NOT NULL "
            "AND l.kilos > 1 ORDER BY l.id DESC LIMIT 20")
        return rows[0] if rows else None
    return None


def seq(tag):
    """تسلسل واحد: شراء + عمليات عشوائية على نفس اللوط."""
    global checks
    made = []          # (table, doc_id) اللي اتعمل في التسلسل ده
    ready = RNG.random() < 0.6
    qty = RNG.choice([30, 40, 50, 60])
    price = RNG.choice([40, 50, 55, 60])
    if ready:
        p = purchases.create_purchase("ready", "2026-12-01", 1, 1, f"{tag}-P", "", [
            {"product_id": 1, "color_id": 1, "kilos": qty, "count_tops": qty // 10}])
        purchases.set_prices(p["doc_id"], {r["id"]: str(price)
                                           for r in purchases.lines_with_ids(p["doc_id"])})
        lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                       (p["doc_id"],))[0]["lot_id"]
        pricing.set_lot_sale_price(lot, str(price + 40))
        made.append(("purchases", p["doc_id"]))
    else:
        p = purchases.create_purchase("raw", "2026-12-01", 1, 1, f"{tag}-P", "", [
            {"product_id": 1, "color_id": 1, "kilos": qty, "count_tops": qty // 10}])
        purchases.set_prices(p["doc_id"], {r["id"]: str(price)
                                           for r in purchases.lines_with_ids(p["doc_id"])})
        lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                       (p["doc_id"],))[0]["lot_id"]
        made.append(("purchases", p["doc_id"]))
    invariants(tag + "-p")

    for step in range(STEPS):
        name = f"{tag}-{step}"
        op = RNG.choice(["sale", "return_c", "return_s", "transfer", "adjust",
                         "sample", "revalue", "dye", "cost", "cancel", "edit",
                         "dye_transfer", "opening", "cost_fix", "return_raw"])
        try:
            if op == "sale":
                r = pick_lot(ready=True)
                if r:
                    k = max(Decimal("1"), min(Decimal(str(r["kilos"])) / 2,
                                              Decimal("10")))
                    inv = sales.create_sale("2026-12-05", 1, None, "cash", f"{name}-S",
                                            "", [{"lot_id": r["id"], "kilos": k,
                                                  "count_tops": 1}],
                                            warehouse_id=r["warehouse_id"])
                    made.append(("sales_invoices", inv["doc_id"]))
            elif op == "return_c":
                r = pick_lot(ready=True)
                if r:
                    ret = returns.create_customer_return(
                        "2026-12-06", 1, None, f"{name}-R", "",
                        [{"lot_id": r["id"], "kilos": Decimal("1"),
                          "count_tops": 0}], warehouse_id=r["warehouse_id"])
                    made.append(("returns_customer", ret["doc_id"]))
            elif op == "return_s":
                r = pick_lot(ready=True)
                if r:
                    sr = returns.create_supplier_return(
                        "ready", "2026-12-06", 1, f"{name}-SR", "",
                        [{"lot_id": r["id"], "kilos": Decimal("1"),
                          "count_tops": 0}], warehouse_id=r["warehouse_id"])
                    made.append(("returns_supplier", sr["doc_id"]))
            elif op == "transfer":
                r = pick_lot(ready=True)
                if r and r["warehouse_id"]:
                    dest = 2 if r["warehouse_id"] == 1 else 1
                    tr = transfers.create_warehouse_transfer(
                        "2026-12-07", r["warehouse_id"], dest, f"{name}-T", "",
                        [{"lot_id": r["id"], "kilos": Decimal("2"),
                          "count_tops": 0}])
                    made.append(("transfers", tr["doc_id"]))
            elif op == "adjust":
                r = pick_lot(ready=True)
                if r:
                    kind = RNG.choice(["increase", "decrease"])
                    k = Decimal("1")
                    if kind == "decrease" and Decimal(str(r["kilos"])) < 3:
                        kind = "increase"
                    ad = adjustment.create("2026-12-08", r["warehouse_id"], kind,
                                           "stocktake", "", "",
                                           [{"lot_id": r["id"], "kilos": k,
                                             "count_tops": 0}])
                    made.append(("adjustments", ad["doc_id"]))
            elif op == "sample":
                r = pick_lot(ready=True)
                if r:
                    sp = samples.create_sample("2026-12-08", 1, r["warehouse_id"],
                                               f"{name}-SA", "",
                                               [{"lot_id": r["id"], "kilos": Decimal("1"),
                                                 "count_tops": 0}])
                    made.append(("samples", sp["doc_id"]))
            elif op == "revalue":
                r = pick_lot(ready=True)
                if r:
                    rv = revaluation.create("2026-12-09", r["warehouse_id"], "",
                                            [{"lot_id": r["id"], "new_cost": "75"}])
                    made.append(("revaluations", rv["doc_id"]))
            elif op == "dye":
                r = pick_lot(ready=False)
                if r:
                    rec = dye.create_dye_receipt(
                        "2026-12-04", r["dyehouse_id"], 1, f"{name}-D", "",
                        [{"lot_id": r["id"], "raw_kilos": r["kilos"],
                          "finished_kilos": Decimal(str(r["kilos"])) * Decimal("0.9"),
                          "count_tops": 1, "color_id": 1}])
                    dl = dye.lines_with_ids(rec["doc_id"])[0]
                    dye.set_dye_prices(rec["doc_id"],
                                       {dl["id"]: {"dye_price": "12", "pack_price": "2"}})
                    made.append(("dye_receipts", rec["doc_id"]))
                    pricing.set_lot_sale_price(r["id"], "200")
            elif op == "cost":
                rows = db.query("SELECT id FROM dye_receipts WHERE priced "
                                "ORDER BY id DESC LIMIT 1")
                if rows:
                    cu = small_ops.add_costs(
                        "2026-12-10", rows[0]["id"], "إضافات",
                        [{"kind": "additions", "amount": Decimal("100")}],
                        party_type="supplier", party_id=1)
                    made.append(("dye_updates", cu["doc_id"]))
            elif op == "edit":
                invs = db.query("SELECT id FROM sales_invoices WHERE status = 'posted' "
                                "ORDER BY id DESC LIMIT 5")
                if invs:
                    iid = invs[0]["id"]
                    head = db.query("SELECT * FROM sales_invoices WHERE id = %s",
                                    (iid,))[0]
                    lns = db.query("SELECT * FROM sales_invoice_lines WHERE doc_id = %s",
                                   (iid,))
                    if lns:
                        documents.edit_sales_invoice(
                            iid, head["doc_date"], head["customer_id"],
                            head["sales_rep_id"], head["payment"],
                            f"{name}-E", head["notes"],
                            [{"lot_id": l["lot_id"], "kilos": l["kilos"],
                              "count_tops": l["count_tops"] or 1,
                              "price": l["price"]} for l in lns],
                            warehouse_id=head["warehouse_id"],
                            treasury_id=head["treasury_id"])
            elif op == "dye_transfer":
                r = pick_lot(ready=False)
                if r:
                    dest = 2 if r["dyehouse_id"] == 1 else 1
                    dt = transfers.create_dye_transfer(
                        "2026-12-11", r["dyehouse_id"], dest, f"{name}-DT", "",
                        [{"lot_id": r["id"], "kilos": Decimal("1"),
                          "count_tops": 0}])
                    made.append(("dye_transfers", dt["doc_id"]))
            elif op == "cost_fix":
                r = pick_lot(ready=True)
                if r:
                    cf = cost_correction.create(
                        "2026-12-10", "تسلسل",
                        [{"lot_id": r["id"], "new_cost": RNG.choice(["45", "65", "80"])}])
                    made.append(("cost_corrections", cf["doc_id"]))
            elif op == "return_raw":
                r = pick_lot(ready=False)
                if r:
                    rr = returns.create_supplier_return(
                        "raw", "2026-12-06", 1, f"{name}-RR", "",
                        [{"lot_id": r["id"], "kilos": Decimal("1"), "count_tops": 0}],
                        dyehouse_id=r["dyehouse_id"])
                    made.append(("returns_supplier", rr["doc_id"]))
            elif op == "opening":
                kind = RNG.choice(["ready_stock", "raw_at_dyers"])
                wh = RNG.choice([1, 2])
                line = {"lot_no": f"{name}-OP", "product_id": 1, "color_id": 1,
                        "kilos": Decimal("5"), "count_tops": 1,
                        "cost_per_kg": Decimal("45")}
                if kind == "ready_stock":
                    line["warehouse_id"] = wh
                else:
                    line["dyehouse_id"] = RNG.choice([1, 2])
                op_res = opening.add_forgotten_lots(kind, "2026-12-11", [line],
                                                    "لوط منسي")
                made.append(("opening", op_res["doc_id"]))
                if kind == "ready_stock":
                    new_lot = db.query("SELECT id FROM lots WHERE lot_no = %s",
                                       (line["lot_no"],))[0]["id"]
                    pricing.set_lot_sale_price(new_lot, "95")
            elif op == "cancel" and made:
                table, doc_id = RNG.choice(made)
                documents.cancel_document(table, doc_id, "تسلسل عشوائي")
        except BusinessError as ex:
            # الرفض مسموح (اعتماديات/ترتيب/رصيد مش كافي) — المهم الأرقام تفضل مظبوطة
            if os.environ.get("SEQ_DEBUG"):
                print("REFUSED", op, "->", ex)
        else:
            OPS_OK[op] = OPS_OK.get(op, 0) + 1
        invariants(name)

    # كل الأرصدة المعلقة ما تسيبش سالب
    neg = db.query("SELECT count(*) AS n FROM stock_balances WHERE kilos < 0")[0]["n"]
    check(f"{tag}: مفيش رصيد سالب", neg == 0, neg)


for seed in SEEDS:
    RNG.seed(seed)
    for i in range(SEQUENCES_PER_SEED):
        seq("S%d-%02d" % (seed, i))

ALL_OPS = ["sale", "return_c", "return_s", "transfer", "adjust", "sample",
           "revalue", "dye", "cost", "cancel", "edit", "dye_transfer", "opening",
           "cost_fix", "return_raw"]
for op in ALL_OPS:
    check(f"العملية {op} نجحت مرة على الأقل", OPS_OK.get(op, 0) > 0, OPS_OK)
print("ops:", OPS_OK)

print(f"checks={checks} seeds={len(SEEDS)} "
      f"sequences={len(SEEDS) * SEQUENCES_PER_SEED} steps={STEPS}")
print()
print("FAILED: " + ", ".join(fails[:10]) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
