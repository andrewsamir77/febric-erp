#!/usr/bin/env python3
"""qa/fuzz.py — التسلسلات العشوائية (البند 1 من تكليف الاختبار).

بيشتغل على خدمات app/services الحقيقية على PostgreSQL حقيقي، وما بيعدّلش
أي حاجة في البرنامج.

- كل تسلسل: شراء افتتاحي (جاهز أو خام) + عدد خطوات عشوائية.
- بعد كل خطوة ناجحة: الثوابت الخمسة (1300، 1310، ميزان المراجعة، كشوف الأطراف،
  دفتر المخزن، الرصيد السالب).
- كل خطوة بتتسجل في ملف JSONL: التسلسل، الخطوة، العملية، النتيجة، وأي فرق.

الاستخدام:
    python3 qa/fuzz.py --seeds 1000-1499 --steps 50 --out qa/fuzz_results.jsonl

النتيجة قابلة للاستكمال: أي seed موجود في ملف النتائج بيتخطى.
"""
import argparse
import json
import os
import random
import sys
import traceback
from decimal import Decimal

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import auth, db                                            # noqa: E402
from app.errors import BusinessError                                # noqa: E402
from app.services import (accounting, adjustment, cash, codes, context,  # noqa: E402
                          cost_correction, documents, dye, financials, opening,
                          pricing, purchases, returns, revaluation, sales,
                          samples, small_ops, stock_value, transfers)
from app.services import reports as rep_svc                         # noqa: E402

D = Decimal
TOL = D("0.05")            # سماحية التقريب (نص قرش أعلى من التقريب لقرش)
DATES = ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-05", "2026-12-07",
         "2026-12-09", "2026-12-11", "2026-12-13"]

# ------------------------------------------------------------------ حالة عامة
OPS_OK = {}
OPS_TRY = {}
MUST_REJECT_OK = {}
MUST_REJECT_TRY = {}
VIOLATIONS = []
ROUNDING = []
OUT = None
DRIFT = {}          # (seed, check) -> آخر فرق معروف


def emit(obj):
    OUT.write(json.dumps(obj, ensure_ascii=False, default=str) + "\n")
    OUT.flush()


# ------------------------------------------------------------------ الثوابت
def q(sql, args=()):
    return db.query(sql, args)


def bal(code):
    return D(str(accounting.account_balance(code)))


def inv_values():
    ready = stock_value.total_value(stock_value.lots_with_cost(stage="ready"))
    raw = stock_value.total_value(stock_value.lots_with_cost(stage="raw"))
    return D(ready), D(raw)


def check_step(seed, step, op):
    """الثوابت الخمسة. بترجع قائمة بالمخالفات."""
    bad = []

    ready, raw = inv_values()
    a1300, a1310 = bal("1300"), bal("1310")
    d13, d13a = a1300 - ready, a1310 - raw
    for code, acc_val, calc, delta in (("1300", a1300, ready, d13),
                                       ("1310", a1310, raw, d13a)):
        if delta == 0:
            continue
        what = ("قيمة المخزون الجاهز" if code == "1300" else "قيمة الخام عند المصابغ")
        msg = f"{code}={acc_val} مقابل {what} {calc} (فرق {delta})"
        if abs(delta) <= TOL:
            # فرق تقريب (قرش أو أقل) — بيتسجل في سجل الفروق مش عيب
            ROUNDING.append({"seed": seed, "step": step, "op": op, "check": code,
                             "delta": str(delta), "message": msg})
            emit({"type": "rounding", "seed": seed, "step": step, "op": op,
                  "check": code, "delta": str(delta), "message": msg})
        else:
            bad.append((code, msg + " — فرق حقيقي", str(delta)))

    # ميزان المراجعة = صفر
    rows = financials.trial_balance()
    total = sum((D(str(r["balance"])) for r in rows), D(0))
    if total != 0:
        bad.append(("trial", f"مجموع ميزان المراجعة {total}", str(total)))

    # كل قيد متوازن
    unbal = q("SELECT count(*) AS n FROM (SELECT e.id FROM journal_entries e "
              "JOIN journal_lines l ON l.entry_id = e.id GROUP BY e.id "
              "HAVING sum(l.debit) <> sum(l.credit)) t")
    if unbal[0]["n"]:
        bad.append(("balance", f"{unbal[0]['n']} قيد غير متوازن", str(unbal[0]["n"])))

    # كشف كل طرف = رصيد حسابه
    parties = [("customer", r["id"], "1200") for r in q("SELECT id FROM customers ORDER BY id")]
    parties += [("supplier", r["id"], "2100") for r in q("SELECT id FROM suppliers ORDER BY id")]
    parties += [("dyehouse", r["id"], "2200") for r in q("SELECT id FROM dyehouses ORDER BY id")]
    for ptype, pid, acc in parties:
        try:
            rows = rep_svc.party_ledger(ptype, pid)
        except Exception as ex:                      # noqa: BLE001
            bad.append(("statement", f"كشف {ptype}{pid} وقع: {ex!r}", ""))
            continue
        closing = D(str(rows[-1]["balance"])) if rows else D(0)
        # كشف العميل = مدين - دائن (زي حساب 1200)، والمورد/المصبغة = دائن - مدين
        # (عكس حساب 2100/2200). الاتنين لازم يطابقوا رصيد الحساب.
        acc_bal = bal(f"{acc}-{pid}")
        want = acc_bal if ptype == "customer" else -acc_bal
        if abs(closing - want) > TOL:
            bad.append(("statement", f"كشف {ptype}{pid} = {closing} مقابل قيد {want}",
                        str(closing - want)))

    # رصيد كل لوط = مجموع حركاته
    led = q("SELECT b.lot_id, b.warehouse_id, b.kilos, (SELECT COALESCE(sum(l.kilos),0) "
            "FROM stock_ledger l WHERE l.lot_id = b.lot_id AND l.warehouse_id = b.warehouse_id) "
            "AS ledger FROM stock_balances b WHERE b.kilos <> 0")
    for r in led:
        if D(str(r["kilos"])) != D(str(r["ledger"])):
            bad.append(("ledger", f"لوط {r['lot_id']}/مخزن {r['warehouse_id']}: رصيد "
                                  f"{r['kilos']} مقابل حركات {r['ledger']}",
                        str(D(str(r['kilos'])) - D(str(r['ledger'])))))

    # مفيش رصيد أقل من −10 كجم
    neg = q("SELECT lot_id, warehouse_id, kilos FROM stock_balances WHERE kilos < %s",
            (D("-10"),))
    for r in neg:
        bad.append(("negative", f"لوط {r['lot_id']}/مخزن {r['warehouse_id']} = {r['kilos']} كجم",
                    str(r["kilos"])))

    for code, msg, delta in bad:
        VIOLATIONS.append({"seed": seed, "step": step, "op": op, "check": code,
                           "message": msg, "delta": delta})
        emit({"type": "violation", "seed": seed, "step": step, "op": op,
              "check": code, "message": msg, "delta": delta})
    return bad


# ------------------------------------------------------------------ بيانات أساس
FIX = {}


def setup_fixtures():
    db.init_schema()
    with open(os.path.join(REPO, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())
    context.set_user(auth.login("admin", "admin"))
    FIX["treasury"] = codes.save("treasuries", None, {"name": "خزينة الفحص", "kind": "cash"})
    FIX["bank"] = codes.save("treasuries", None, {"name": "بنك الفحص", "kind": "bank"})
    FIX["expense"] = codes.save("expense_types", None, {"name": "إيجار الفحص"})
    FIX["partner"] = codes.save("partners", None, {"name": "شريك الفحص"})
    FIX["dh_raw"] = codes.save("dyehouses", None, {"name": "مصبغة الخام",
                                                   "dye_basis": "raw"})
    FIX["customer"] = q("SELECT id FROM customers ORDER BY id")[0]["id"]
    FIX["supplier"] = q("SELECT id FROM suppliers ORDER BY id")[0]["id"]
    FIX["product"] = q("SELECT id FROM products ORDER BY id")[0]["id"]
    FIX["color"] = q("SELECT id FROM colors ORDER BY id")[0]["id"]
    FIX["rep"] = q("SELECT id FROM sales_reps ORDER BY id")[0]["id"]
    FIX["wh"] = [r["id"] for r in q("SELECT id FROM warehouses ORDER BY id")]
    FIX["dh"] = [r["id"] for r in q("SELECT id FROM dyehouses ORDER BY id")]


def pick_lot(ready=True, min_kilos=2):
    if ready:
        rows = q("SELECT l.id, b.kilos, b.warehouse_id FROM lots l "
                 "JOIN stock_balances b ON b.lot_id = l.id "
                 "WHERE l.status = 'active' AND l.stage IN ('ready','dyed') "
                 "AND b.kilos >= %s ORDER BY l.id DESC LIMIT 30", (D(str(min_kilos)),))
        return random.choice(rows) if rows else None
    rows = q("SELECT l.id, l.kilos, l.dyehouse_id FROM lots l WHERE l.status = 'active' "
             "AND l.stage = 'raw' AND l.received = FALSE AND l.dyehouse_id IS NOT NULL "
             "AND l.kilos > %s ORDER BY l.id DESC LIMIT 30", (D(str(min_kilos)),))
    return random.choice(rows) if rows else None


def live_docs(table, limit=20):
    try:
        return q(f"SELECT id FROM {table} WHERE status = 'posted' ORDER BY id DESC LIMIT {limit}")
    except Exception:                                   # noqa: BLE001
        return []


def cancelled_docs(table, limit=20):
    try:
        return q(f"SELECT id FROM {table} WHERE status = 'cancelled' ORDER BY id DESC LIMIT {limit}")
    except Exception:                                   # noqa: BLE001
        return []


# ------------------------------------------------------------------ العمليات
def op_purchase_ready():
    wh = random.choice(FIX["wh"])
    kilos = random.choice([30, 50, 80])
    p = purchases.create_purchase("ready", random.choice(DATES), FIX["supplier"], wh,
                                  f"FZ-{random.randint(100000, 999999)}", "",
                                  [{"product_id": FIX["product"], "color_id": FIX["color"],
                                    "kilos": kilos, "count_tops": kilos // 10}])
    return {"table": "purchases", "id": p["doc_id"]}


def op_purchase_raw():
    dh = random.choice(FIX["dh"] + [FIX["dh_raw"]])
    kilos = random.choice([50, 100])
    p = purchases.create_purchase("raw", random.choice(DATES), FIX["supplier"], dh,
                                  f"FZ-{random.randint(100000, 999999)}", "",
                                  [{"product_id": FIX["product"], "kilos": kilos,
                                    "count_tops": kilos // 10}])
    return {"table": "purchases", "id": p["doc_id"]}


def op_price_late():
    rows = q("SELECT id FROM purchases WHERE priced = FALSE AND status = 'posted' "
             "ORDER BY id DESC LIMIT 10")
    if not rows:
        return None
    doc = random.choice(rows)["id"]
    lines = purchases.lines_with_ids(doc)
    if not lines:
        return None
    price = random.choice(["45", "52", "61", "70"])
    purchases.set_prices(doc, {r["id"]: price for r in lines},
                         {r["id"]: str(D(price) + 30) for r in lines})
    return {"table": "purchases", "id": doc}


def op_dye(partial=False):
    lot = pick_lot(ready=False, min_kilos=3)
    if not lot:
        return None
    raw = D(str(lot["kilos"]))
    finished = (raw * D("0.9") if not partial else raw * D("0.5")).quantize(D("0.01"))
    rec = dye.create_dye_receipt(random.choice(DATES), lot["dyehouse_id"],
                                 random.choice(FIX["wh"]),
                                 f"FZ-{random.randint(100000, 999999)}", "",
                                 [{"lot_id": lot["id"], "raw_kilos": raw,
                                   "finished_kilos": finished,
                                   "count_tops": max(1, int(finished) // 10),
                                   "color_id": FIX["color"]}])
    dl = dye.lines_with_ids(rec["doc_id"])[0]
    dye.set_dye_prices(rec["doc_id"], {dl["id"]: {"dye_price": "12", "pack_price": "2"}})
    pricing.set_lot_sale_price(lot["id"], "200")
    return {"table": "dye_receipts", "id": rec["doc_id"]}


def op_dye_unpriced():
    """إذن استلام غير مسعّر — بيتسعّر بعدين (تسعير متأخر)."""
    lot = pick_lot(ready=False, min_kilos=3)
    if not lot:
        return None
    raw = D(str(lot["kilos"]))
    rec = dye.create_dye_receipt(random.choice(DATES), lot["dyehouse_id"],
                                 random.choice(FIX["wh"]),
                                 f"FZ-{random.randint(100000, 999999)}", "",
                                 [{"lot_id": lot["id"], "raw_kilos": raw,
                                   "finished_kilos": (raw * D("0.8")).quantize(D("0.01")),
                                   "count_tops": max(1, int(raw) // 10),
                                   "color_id": FIX["color"]}])
    return {"table": "dye_receipts", "id": rec["doc_id"]}


def op_dye_price():
    rows = q("SELECT id FROM dye_receipts WHERE priced = FALSE AND status = 'posted' "
             "ORDER BY id DESC LIMIT 10")
    if not rows:
        return None
    doc = random.choice(rows)["id"]
    lines = dye.lines_with_ids(doc)
    if not lines:
        return None
    dye.set_dye_prices(doc, {r["id"]: {"dye_price": "10", "pack_price": "1"}
                             for r in lines})
    return {"table": "dye_receipts", "id": doc}


def op_cost_update():
    rows = q("SELECT id FROM dye_receipts WHERE priced AND status = 'posted' "
             "ORDER BY id DESC LIMIT 10")
    if not rows:
        return None
    rec = random.choice(rows)["id"]
    res = small_ops.add_costs(random.choice(DATES), rec, "إضافات",
                              [{"kind": "additions",
                                "amount": D(random.choice(["100", "250", "900"]))}],
                              party_type=random.choice(["supplier", "dyehouse"]),
                              party_id=FIX["supplier"] if True else None)
    return {"table": "dye_updates", "id": res["doc_id"]}


def op_wh_transfer(whole=False):
    lot = pick_lot(ready=True, min_kilos=3)
    if not lot or not lot["warehouse_id"]:
        return None
    dest = random.choice([w for w in FIX["wh"] if w != lot["warehouse_id"]])
    kilos = D(str(lot["kilos"])) if whole else D("2")
    tr = transfers.create_warehouse_transfer(random.choice(DATES), lot["warehouse_id"],
                                            dest, f"FZ-{random.randint(100000, 999999)}",
                                            "", [{"lot_id": lot["id"], "kilos": kilos,
                                                  "count_tops": 0}])
    return {"table": "transfers", "id": tr["doc_id"]}


def op_dye_transfer():
    lot = pick_lot(ready=False, min_kilos=3)
    if not lot:
        return None
    dest = random.choice([d for d in FIX["dh"] + [FIX["dh_raw"]] if d != lot["dyehouse_id"]])
    dt = transfers.create_dye_transfer(random.choice(DATES), lot["dyehouse_id"], dest,
                                       f"FZ-{random.randint(100000, 999999)}", "",
                                       [{"lot_id": lot["id"], "kilos": D("1"),
                                         "count_tops": 0}])
    return {"table": "dye_transfers", "id": dt["doc_id"]}


def _sale(payment, discount=False):
    rows = q("SELECT l.id, b.kilos, b.warehouse_id, b.count_tops FROM lots l "
             "JOIN stock_balances b ON b.lot_id = l.id "
             "WHERE l.status = 'active' AND l.stage IN ('ready','dyed') "
             "AND b.kilos >= 3 AND b.count_tops >= 1 ORDER BY l.id DESC LIMIT 30")
    if not rows:
        return None
    lot = random.choice(rows)
    kilos = D("2") if D(str(lot["kilos"])) > 4 else D("1")
    disc = 0
    if discount:
        disc = D("1")
    inv = sales.create_sale(random.choice(DATES), FIX["customer"], FIX["rep"], payment,
                            f"FZ-{random.randint(100000, 999999)}", "",
                            [{"lot_id": lot["id"], "kilos": kilos, "count_tops": 1}],
                            warehouse_id=lot["warehouse_id"],
                            treasury_id=FIX["treasury"] if payment == "cash" else None,
                            discount=disc)
    return {"table": "sales_invoices", "id": inv["doc_id"]}


def op_sale_cash():
    return _sale("cash")


def op_sale_credit():
    return _sale("credit")


def op_sale_discount():
    return _sale("cash", discount=True)


def op_sale_edit():
    rows = q("SELECT id FROM sales_invoices WHERE status = 'posted' ORDER BY id DESC LIMIT 10")
    if not rows:
        return None
    iid = random.choice(rows)["id"]
    head = q("SELECT * FROM sales_invoices WHERE id = %s", (iid,))[0]
    lns = q("SELECT * FROM sales_invoice_lines WHERE doc_id = %s", (iid,))
    if not lns:
        return None
    documents.edit_sales_invoice(
        iid, head["doc_date"], head["customer_id"], head["sales_rep_id"],
        head["payment"], f"FZ-{random.randint(100000, 999999)}", head["notes"] or "",
        [{"lot_id": l["lot_id"], "kilos": l["kilos"], "count_tops": l["count_tops"] or 1,
          "price": l["price"]} for l in lns],
        warehouse_id=head["warehouse_id"], treasury_id=head["treasury_id"],
        discount=head["discount"] or 0)
    return {"table": "sales_invoices", "id": iid}


def op_return_customer():
    rows = q("SELECT l.lot_id AS id, i.warehouse_id, "
             "l.kilos - COALESCE((SELECT sum(rl.kilos) FROM return_customer_lines rl "
             "  JOIN returns_customer rc ON rc.id = rl.doc_id "
             "  WHERE rl.lot_id = l.lot_id AND rc.customer_id = i.customer_id "
             "  AND rc.status = 'posted'), 0) AS open_kilos "
             "FROM sales_invoice_lines l JOIN sales_invoices i ON i.id = l.doc_id "
             "WHERE i.status = 'posted' AND i.customer_id = %s "
             "ORDER BY i.id DESC LIMIT 40", (FIX["customer"],))
    rows = [r for r in rows if D(str(r["open_kilos"] or 0)) >= 1]
    if not rows:
        return None
    lot = random.choice(rows)
    ret = returns.create_customer_return(random.choice(DATES), FIX["customer"], FIX["rep"],
                                         f"FZ-{random.randint(100000, 999999)}", "",
                                         [{"lot_id": lot["id"], "kilos": D("1"),
                                           "count_tops": 0}],
                                         warehouse_id=lot["warehouse_id"])
    return {"table": "returns_customer", "id": ret["doc_id"]}


def op_return_supplier(ready=True):
    lot = pick_lot(ready=ready, min_kilos=3)
    if not lot:
        return None
    if ready:
        sr = returns.create_supplier_return("ready", random.choice(DATES), FIX["supplier"],
                                            f"FZ-{random.randint(100000, 999999)}", "",
                                            [{"lot_id": lot["id"], "kilos": D("1"),
                                              "count_tops": 0}],
                                            warehouse_id=lot["warehouse_id"])
    else:
        sr = returns.create_supplier_return("raw", random.choice(DATES), FIX["supplier"],
                                            f"FZ-{random.randint(100000, 999999)}", "",
                                            [{"lot_id": lot["id"], "kilos": D("1"),
                                              "count_tops": 0}],
                                            dyehouse_id=lot["dyehouse_id"])
    return {"table": "returns_supplier", "id": sr["doc_id"]}


def op_adjustment():
    lot = pick_lot(ready=True, min_kilos=1)
    if not lot:
        return None
    kind = random.choice(["increase", "decrease"])
    if kind == "decrease" and D(str(lot["kilos"])) < 4:
        kind = "increase"
    ad = adjustment.create(random.choice(DATES), lot["warehouse_id"], kind, "stocktake",
                           "", "", [{"lot_id": lot["id"], "kilos": D("1"),
                                     "count_tops": 0}])
    return {"table": "adjustments", "id": ad["doc_id"]}


def op_revaluation():
    lot = pick_lot(ready=True, min_kilos=1)
    if not lot:
        return None
    rv = revaluation.create(random.choice(DATES), lot["warehouse_id"], "",
                            [{"lot_id": lot["id"],
                              "new_cost": random.choice(["55", "75", "95"])}])
    return {"table": "revaluations", "id": rv["doc_id"]}


def op_sample():
    lot = pick_lot(ready=True, min_kilos=2)
    if not lot:
        return None
    sp = samples.create_sample(random.choice(DATES), FIX["customer"], lot["warehouse_id"],
                               f"FZ-{random.randint(100000, 999999)}", "",
                               [{"lot_id": lot["id"], "kilos": D("1"), "count_tops": 0}])
    return {"table": "samples", "id": sp["doc_id"]}


def op_receipt():
    res = cash.create_receipt(random.choice(DATES), FIX["customer"], D("250"), "cash",
                              FIX["treasury"], FIX["rep"], "")
    return {"table": "receipts", "id": res["doc_id"]}


def op_payment():
    res = cash.create_payment(random.choice(DATES), "supplier", FIX["supplier"], D("150"),
                              "cash", FIX["treasury"], "")
    return {"table": "payments", "id": res["doc_id"]}


def op_expense():
    res = cash.create_expense(random.choice(DATES), FIX["expense"], FIX["treasury"],
                              D("75"), "مصروف فحص")
    return {"table": "expenses", "id": res["doc_id"]}


def op_partner_withdrawal():
    res = cash.create_partner_withdrawal(random.choice(DATES), FIX["partner"],
                                         FIX["treasury"], D("120"), "سحب فحص")
    return {"table": "partner_withdrawals", "id": res["doc_id"]}


def op_cost_correction():
    lot = pick_lot(ready=True, min_kilos=1)
    if not lot:
        return None
    cc = cost_correction.create(random.choice(DATES), "تصحيح فحص",
                                [{"lot_id": lot["id"],
                                  "new_cost": random.choice(["45", "65", "80"])}])
    return {"table": "cost_corrections", "id": cc["doc_id"]}


def op_opening():
    kind = random.choice(["ready_stock", "raw_at_dyers"])
    lot_no = f"FZOP-{random.randint(100000, 999999)}"
    line = {"lot_no": lot_no, "product_id": FIX["product"], "color_id": FIX["color"],
            "kilos": D("5"), "count_tops": 1, "cost_per_kg": D("45")}
    if kind == "ready_stock":
        line["warehouse_id"] = random.choice(FIX["wh"])
    else:
        line["dyehouse_id"] = random.choice(FIX["dh"])
    res = opening.add_forgotten_lots(kind, random.choice(DATES), [line], "لوط منسي")
    return {"table": "opening", "id": res["doc_id"]}


CANCEL_TABLES = ["purchases", "sales_invoices", "returns_customer", "returns_supplier",
                 "transfers", "dye_transfers", "adjustments", "revaluations", "samples",
                 "dye_receipts", "dye_updates", "cost_corrections", "receipts",
                 "payments", "expenses", "partner_withdrawals"]


def op_cancel(made):
    if not made:
        return None
    table, doc_id = random.choice(made)
    documents.cancel_document(table, doc_id, "إلغاء عشوائي في الفحص")
    return {"table": table, "id": doc_id, "cancelled": True}


# عمليات لازم تترفض على مستندات ملغية
def must_reject_ops():
    """(اسم، دالة) — بتترجع True لو اترفضت (المطلوب)."""
    out = []

    def price_cancelled():
        rows = cancelled_docs("purchases")
        if not rows:
            return None
        doc = random.choice(rows)["id"]
        lines = purchases.lines_with_ids(doc)
        if not lines:
            return None
        purchases.set_prices(doc, {r["id"]: "50" for r in lines})
        return True                      # اتقبل = عيب

    def edit_cancelled_sale():
        rows = cancelled_docs("sales_invoices")
        if not rows:
            return None
        iid = random.choice(rows)["id"]
        head = q("SELECT * FROM sales_invoices WHERE id = %s", (iid,))[0]
        lns = q("SELECT * FROM sales_invoice_lines WHERE doc_id = %s", (iid,))
        documents.edit_sales_invoice(iid, head["doc_date"], head["customer_id"],
                                     head["sales_rep_id"], head["payment"], "X", "",
                                     [{"lot_id": l["lot_id"], "kilos": l["kilos"],
                                       "count_tops": l["count_tops"] or 1,
                                       "price": l["price"]} for l in lns],
                                     warehouse_id=head["warehouse_id"])
        return True

    def cost_on_cancelled_receipt():
        rows = cancelled_docs("dye_receipts")
        if not rows:
            return None
        small_ops.add_costs(random.choice(DATES), random.choice(rows)["id"], "إضافات",
                            [{"kind": "additions", "amount": D("50")}],
                            party_type="supplier", party_id=FIX["supplier"])
        return True

    out.append(("price_cancelled", price_cancelled))
    out.append(("edit_cancelled_sale", edit_cancelled_sale))
    out.append(("cost_on_cancelled_receipt", cost_on_cancelled_receipt))
    return out


# العمليات العادية
OPS = [
    ("purchase_ready", op_purchase_ready, 6),
    ("purchase_raw", op_purchase_raw, 6),
    ("price_late", op_price_late, 5),
    ("dye_full", lambda: op_dye(False), 5),
    ("dye_partial", lambda: op_dye(True), 4),
    ("dye_price", op_dye_price, 4),
    ("dye_unpriced", op_dye_unpriced, 4),
    ("cost_update", op_cost_update, 4),
    ("wh_transfer", op_wh_transfer, 5),
    ("wh_transfer_whole", lambda: op_wh_transfer(True), 3),
    ("dye_transfer", op_dye_transfer, 3),
    ("sale_cash", op_sale_cash, 6),
    ("sale_credit", op_sale_credit, 6),
    ("sale_discount", op_sale_discount, 3),
    ("sale_edit", op_sale_edit, 3),
    ("return_customer", op_return_customer, 4),
    ("return_supplier_ready", lambda: op_return_supplier(True), 3),
    ("return_supplier_raw", lambda: op_return_supplier(False), 3),
    ("adjustment", op_adjustment, 4),
    ("revaluation", op_revaluation, 3),
    ("sample", op_sample, 3),
    ("receipt", op_receipt, 3),
    ("payment", op_payment, 3),
    ("expense", op_expense, 2),
    ("partner_withdrawal", op_partner_withdrawal, 2),
    ("cost_correction", op_cost_correction, 3),
    ("opening", op_opening, 2),
    ("cancel", None, 6),
]


def run_sequence(seed, steps):
    """تسلسل واحد بـ seed ثابت. بيرجع ملخص."""
    random.seed(seed)
    made = []
    first = random.choice([op_purchase_ready, op_purchase_raw])
    try:
        doc = first()
        if doc:
            made.append((doc["table"], doc["id"]))
    except BusinessError as ex:
        emit({"type": "refused", "seed": seed, "step": -1, "op": "purchase",
              "message": str(ex)})
    check_step(seed, -1, "purchase")

    for step in range(steps):
        name, fn, weight = random.choices(OPS, weights=[o[2] for o in OPS])[0]
        OPS_TRY[name] = OPS_TRY.get(name, 0) + 1
        try:
            doc = op_cancel(made) if fn is None else fn()
        except BusinessError as ex:
            emit({"type": "refused", "seed": seed, "step": step, "op": name,
                  "message": str(ex)})
            doc = None
        except Exception as ex:                          # noqa: BLE001
            emit({"type": "defect", "seed": seed, "step": step, "op": name,
                  "error": f"{type(ex).__name__}: {ex}",
                  "trace": traceback.format_exc()[-1500:]})
            doc = None
        else:
            OPS_OK[name] = OPS_OK.get(name, 0) + 1
            if doc and not doc.get("cancelled"):
                made.append((doc["table"], doc["id"]))

        check_step(seed, step, name)

        # عمليات على مستندات ملغية — لازم تترفض
        if step % 5 == 4:
            for mr_name, mr_fn in must_reject_ops():
                try:
                    accepted = mr_fn()
                except BusinessError:
                    MUST_REJECT_OK[mr_name] = MUST_REJECT_OK.get(mr_name, 0) + 1
                    MUST_REJECT_TRY[mr_name] = MUST_REJECT_TRY.get(mr_name, 0) + 1
                    continue
                except Exception as ex:                  # noqa: BLE001
                    emit({"type": "defect", "seed": seed, "step": step, "op": mr_name,
                          "error": f"{type(ex).__name__}: {ex}",
                          "trace": traceback.format_exc()[-1200:]})
                    MUST_REJECT_TRY[mr_name] = MUST_REJECT_TRY.get(mr_name, 0) + 1
                    continue
                if accepted is None:
                    continue                             # مفيش مستند ملغي — مش محاولة
                MUST_REJECT_TRY[mr_name] = MUST_REJECT_TRY.get(mr_name, 0) + 1
                emit({"type": "accepted_should_reject", "seed": seed, "step": step,
                      "op": mr_name,
                      "message": "العملية على مستند ملغي اتقبلت — المفروض تترفض"})

    return {"type": "sequence", "seed": seed, "steps": steps, "docs": len(made)}


def parse_seeds(spec):
    out = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-")
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


# ------------------------------------------------------------------ قاعدة معزولة لكل تسلسل
import psycopg2                                                    # noqa: E402

PG = {"host": os.environ.get("FUZZ_PGHOST", "127.0.0.1"),
      "port": int(os.environ.get("FUZZ_PGPORT", "5544")),
      "user": os.environ.get("FUZZ_PGUSER", "sandbox")}
TPL_DB = os.environ.get("FUZZ_TPL_DB", "fuzz_tpl")
RUN_DB = os.environ.get("FUZZ_RUN_DB", "fuzz_run")


def write_cfg(dbname):
    with open(os.path.join(REPO, "config.local.ini"), "w", encoding="utf-8") as f:
        f.write("[database]\nhost = %s\nport = %s\nname = %s\nuser = %s\npassword =\n"
                % (PG["host"], PG["port"], dbname, PG["user"]))


def admin(sql, args=()):
    c = psycopg2.connect(host=PG["host"], port=PG["port"], user=PG["user"],
                         dbname="postgres")
    c.autocommit = True
    try:
        with c.cursor() as cur:
            cur.execute(sql, args)
    finally:
        c.close()


def build_template():
    """قاعدة قالب فيها الجداول والبيانات الأساسية بس (من غير أي مستندات)."""
    db.reset()
    admin("DROP DATABASE IF EXISTS " + TPL_DB)
    admin("CREATE DATABASE " + TPL_DB + " ENCODING 'UTF8'")
    write_cfg(TPL_DB)
    db.reset()
    setup_fixtures()


def clone_run_db():
    """نسخة نضيفة من القالب لكل تسلسل — عشان كل تسلسل يتكرر لوحده."""
    db.reset()
    admin("DROP DATABASE IF EXISTS " + RUN_DB)
    admin("CREATE DATABASE " + RUN_DB + " TEMPLATE " + TPL_DB)
    write_cfg(RUN_DB)
    db.reset()


def done_seeds(path):
    done = set()
    if not os.path.exists(path):
        return done
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                obj = json.loads(line)
            except Exception:                        # noqa: BLE001
                continue
            if obj.get("type") == "sequence":
                done.add(obj["seed"])
    return done


def replay(seed, steps):
    """يعيد تسلسل واحد على قاعدة نضيفة ويطبع كل خطوة بفرق 1300/1310 — للتشخيص والتقليل."""
    clone_run_db()
    random.seed(seed)
    made = []
    first = random.choice([op_purchase_ready, op_purchase_raw])
    doc = first()
    if doc:
        made.append((doc["table"], doc["id"]))
    ready, raw = inv_values()
    print("step -1 purchase d1300=%s d1310=%s" % (bal("1300") - ready, bal("1310") - raw))
    for step in range(steps):
        name, fn, _w = random.choices(OPS, weights=[o[2] for o in OPS])[0]
        res = "ok"
        try:
            doc = op_cancel(made) if fn is None else fn()
        except BusinessError as ex:
            res = "refused: " + str(ex)[:60]
            doc = None
        except Exception as ex:                          # noqa: BLE001
            res = "DEFECT %s: %s" % (type(ex).__name__, ex)
            doc = None
        else:
            if doc and not doc.get("cancelled"):
                made.append((doc["table"], doc["id"]))
        if step % 5 == 4:
            for _mr_name, mr_fn in must_reject_ops():
                try:
                    mr_fn()
                except Exception:                        # noqa: BLE001
                    pass
        ready, raw = inv_values()
        print("step %d %-22s %-34s %-22s d1300=%s d1310=%s"
              % (step, name, res, str(doc), bal("1300") - ready, bal("1310") - raw),
              flush=True)


def main():
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="1000-1499")
    ap.add_argument("--steps", type=int, default=50)
    ap.add_argument("--out", default=os.path.join(REPO, "qa", "fuzz_results.jsonl"))
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--max-seeds", type=int, default=0)
    ap.add_argument("--replay", type=int, default=0)
    ap.add_argument("--replay-steps", type=int, default=0)
    ap.add_argument("--shared", action="store_true",
                    help="قاعدة واحدة مشتركة لكل التسلسلات (اختبار تراكمي طويل)")
    args = ap.parse_args()

    if args.replay:
        build_template()
        replay(args.replay, args.replay_steps or args.steps)
        return 0

    seeds = parse_seeds(args.seeds)
    done = set() if args.fresh else done_seeds(args.out)
    todo = [s for s in seeds if s not in done]
    if args.max_seeds:
        todo = todo[:args.max_seeds]
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    OUT = open(args.out, "a", encoding="utf-8")

    build_template()
    emit({"type": "run", "seeds": args.seeds, "steps": args.steps,
          "postgres": (lambda: (write_cfg(TPL_DB), db.reset(),
                                q("SELECT version() AS v")[0]["v"])[-1])(),
          "todo": len(todo), "already_done": len(done)})
    shared = bool(args.shared)
    if shared:
        clone_run_db()
    for i, seed in enumerate(todo):
        if not shared:
            clone_run_db()
        emit(run_sequence(seed, args.steps))
        if (i + 1) % 25 == 0:
            print("... %d/%d seeds, real=%d rounding=%d"
                  % (i + 1, len(todo), len(VIOLATIONS), len(ROUNDING)), flush=True)

    never = {op: OPS_TRY.get(op, 0) for op, _fn, _w in OPS
             if OPS_TRY.get(op, 0) > 0 and OPS_OK.get(op, 0) == 0}
    deltas = [abs(D(str(r["delta"]))) for r in ROUNDING]
    summary = {"ops_ok": OPS_OK, "ops_try": OPS_TRY, "never_succeeded": never,
               "must_reject_ok": MUST_REJECT_OK, "must_reject_try": MUST_REJECT_TRY,
               "real_violations": len(VIOLATIONS),
               "rounding_events": len(ROUNDING),
               "max_rounding_delta": str(max(deltas)) if deltas else "0",
               "sequences_done": len(done) + len(todo)}
    emit({"type": "summary", **summary})
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    OUT.close()
    return 1 if (VIOLATIONS or never) else 0


if __name__ == "__main__":
    sys.exit(main())
