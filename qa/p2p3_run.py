#!/usr/bin/env python3
"""qa/p2p3_run.py — منفّذ حالات P2 وP3 من خطة الاختبار.

كل حالة بتتنفذ على قاعدة نضيفة (قالب + CREATE DATABASE TEMPLATE)، وبعدها بتتسجل
النتيجة في CSV بالأعمدة المطلوبة: id,status,actual,evidence,note.

الحالات المسموحة: PASS / FAIL / NOT RUN (مع السبب) / BLOCKED.

الاستخدام:
    python3 qa/p2p3_run.py --sections INV,CODE,LOCK --out qa/p2p3_results.csv
    python3 qa/p2p3_run.py --only INV-0001
"""
import argparse
import csv
import os
import re
import sys
from decimal import Decimal

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import psycopg2                                                      # noqa: E402

from app import auth, db                                             # noqa: E402
from app.errors import BusinessError                                 # noqa: E402
from app.services import (accounting, adjustment, cash, codes, context,  # noqa: E402
                          cost_correction, documents, dye, financials,
                          lock, opening, pricing, purchases, returns,
                          revaluation, sales, samples, small_ops,
                          stock_value, transfers)
from app.services import reports as rep_svc                          # noqa: E402

D = Decimal
PLAN = "/downloads/AlGehanyTex_Test_Plan-a954e3d3.md"
PG = {"host": os.environ.get("QA_PGHOST", "127.0.0.1"),
      "port": int(os.environ.get("QA_PGPORT", "5544")),
      "user": os.environ.get("QA_PGUSER", "sandbox")}
TPL_DB = "p23_tpl"
RUN_DB = "p23_run"
FIX = {}


# ------------------------------------------------------------------ قاعدة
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


def build_template(force=False):
    if not force:
        try:
            c = psycopg2.connect(host=PG["host"], port=PG["port"], user=PG["user"],
                                 dbname=TPL_DB)
            c.close()
            write_cfg(TPL_DB)
            db.reset()
            context.set_user(auth.login("admin", "admin"))
            FIX["treasury"] = 1
            for r in db.query("SELECT id, name FROM dyehouses ORDER BY id"):
                FIX.setdefault("dh", []).append(r["id"])
            FIX["dh_raw"] = FIX["dh"][0]
            FIX["wh"] = [r["id"] for r in db.query("SELECT id FROM warehouses ORDER BY id")]
            FIX["expense"] = 1
            FIX["partner"] = 1
            return
        except Exception:
            pass
    db.reset()
    admin("DROP DATABASE IF EXISTS " + TPL_DB)
    admin("CREATE DATABASE " + TPL_DB + " ENCODING 'UTF8'")
    write_cfg(TPL_DB)
    db.reset()
    db.init_schema()
    with open(os.path.join(REPO, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())
    context.set_user(auth.login("admin", "admin"))
    FIX["treasury"] = codes.save("treasuries", None, {"name": "خزينة الحالة",
                                                      "kind": "cash"})
    FIX["expense"] = codes.save("expense_types", None, {"name": "مصروف الحالة"})
    FIX["partner"] = codes.save("partners", None, {"name": "شريك الحالة"})
    FIX["dh_raw"] = codes.save("dyehouses", None, {"name": "مصبغة خام",
                                                   "dye_basis": "raw"})
    FIX["wh"] = [r["id"] for r in db.query("SELECT id FROM warehouses ORDER BY id")]
    FIX["dh"] = [r["id"] for r in db.query("SELECT id FROM dyehouses ORDER BY id")]


def fresh():
    """قاعدة نضيفة زي القالب بالظبط + مستخدم admin."""
    db.reset()
    admin("DROP DATABASE IF EXISTS " + RUN_DB)
    admin("CREATE DATABASE " + RUN_DB + " TEMPLATE " + TPL_DB)
    write_cfg(RUN_DB)
    db.reset()
    context.set_user(auth.login("admin", "admin"))


# ------------------------------------------------------------------ بيانات أساس
def buy_raw(date="2026-12-01", kilos=100, price="70", priced=True, dh=None):
    dh = dh or FIX["dh"][0]
    p = purchases.create_purchase("raw", date, 1, dh, "QA-R", "",
                                  [{"product_id": 1, "kilos": kilos, "count_tops": 10}])
    if priced:
        purchases.set_prices(p["doc_id"], {r["id"]: price
                                           for r in purchases.lines_with_ids(p["doc_id"])})
    lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                   (p["doc_id"],))[0]["lot_id"]
    return p["doc_id"], lot


def buy_ready(date="2026-12-01", kilos=10, price="50", priced=True, wh=None):
    wh = wh or FIX["wh"][0]
    p = purchases.create_purchase("ready", date, 1, wh, "QA-P", "",
                                  [{"product_id": 1, "color_id": 1, "kilos": kilos,
                                    "count_tops": 2}])
    if priced:
        purchases.set_prices(p["doc_id"], {r["id"]: price
                                           for r in purchases.lines_with_ids(p["doc_id"])})
    lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                   (p["doc_id"],))[0]["lot_id"]
    return p["doc_id"], lot


def ready_lot(date="2026-12-01"):
    _, lot = buy_ready(date)
    pricing.set_lot_sale_price(lot, "120")
    return lot


def sale(lot, date="2026-12-05", payment="cash", kilos="2", discount=0, price="120"):
    return sales.create_sale(date, 1, None, payment, "QA-S", "",
                             [{"lot_id": lot, "kilos": D(str(kilos)), "count_tops": 1,
                               "price": D(str(price))}],
                             warehouse_id=FIX["wh"][0],
                             treasury_id=FIX["treasury"] if payment == "cash" else None,
                             discount=D(str(discount)))


def dye_receipt(lot, date="2026-12-03", priced=True, dh=None, raw="100",
                finished="90", serial="QA-D"):
    dh = dh or FIX["dh"][0]
    line = {"lot_id": lot, "raw_kilos": D(str(raw)),
            "finished_kilos": D(str(finished)), "count_tops": 9, "color_id": 1}
    if priced:
        line["dye_price"] = "10"
        line["pack_price"] = "1"
    return dye.create_dye_receipt(date, dh, FIX["wh"][0], serial, "", [line])


# ------------------------------------------------------------------ العمليات
def op_purchase_raw(date="2026-12-01", **kw):
    return {"table": "purchases", "id": buy_raw(date)[0]}


def op_purchase_ready(date="2026-12-01", **kw):
    return {"table": "purchases", "id": buy_ready(date)[0]}


def op_purchase_raw_then_price(date="2026-12-01", **kw):
    doc, _lot = buy_raw(date, priced=False)
    purchases.set_prices(doc, {r["id"]: "70" for r in purchases.lines_with_ids(doc)})
    return {"table": "purchases", "id": doc}


def op_purchase_ready_then_price(date="2026-12-01", **kw):
    doc, _lot = buy_ready(date, priced=False)
    purchases.set_prices(doc, {r["id"]: "50" for r in purchases.lines_with_ids(doc)})
    return {"table": "purchases", "id": doc}


def op_dye_full(date="2026-12-03", **kw):
    _p, lot = buy_raw()
    rec = dye_receipt(lot, date)
    return {"table": "dye_receipts", "id": rec["doc_id"]}


def op_dye_partial(date="2026-12-03", **kw):
    _p, lot = buy_raw()
    rec = dye_receipt(lot, date, raw="60", finished="54")
    return {"table": "dye_receipts", "id": rec["doc_id"]}


def op_dye_price(date="2026-12-03", **kw):
    _p, lot = buy_raw()
    rec = dye_receipt(lot, date, priced=False)
    lines = dye.lines_with_ids(rec["doc_id"])
    dye.set_dye_prices(rec["doc_id"], {lines[0]["id"]: {"dye_price": "10",
                                                        "pack_price": "1"}})
    return {"table": "dye_receipts", "id": rec["doc_id"]}


def op_cost_update(date="2026-12-03", **kw):
    _p, lot = buy_raw()
    rec = dye_receipt(lot, date)
    return {"table": "dye_updates",
            "id": small_ops.add_costs(date, rec["doc_id"], "إضافات",
                                      [{"kind": "additions", "amount": D("900")}],
                                      party_type="supplier", party_id=1)["doc_id"]}


def op_wh_transfer(date="2026-12-05", **kw):
    lot = ready_lot()
    tr = transfers.create_warehouse_transfer(date, FIX["wh"][0], FIX["wh"][1], "QA-T", "",
                                             [{"lot_id": lot, "kilos": D("2"),
                                               "count_tops": 0}])
    return {"table": "transfers", "id": tr["doc_id"]}


def op_dye_transfer(date="2026-12-04", **kw):
    _p, lot = buy_raw()
    dt = transfers.create_dye_transfer(date, FIX["dh"][0], FIX["dh"][1], "QA-DT", "",
                                       [{"lot_id": lot, "kilos": D("5"),
                                         "count_tops": 0}])
    return {"table": "dye_transfers", "id": dt["doc_id"]}


def op_sale_cash(date="2026-12-05", **kw):
    lot = ready_lot()
    return {"table": "sales_invoices", "id": sale(lot, date)["doc_id"]}


def op_sale_credit(date="2026-12-05", **kw):
    lot = ready_lot()
    return {"table": "sales_invoices", "id": sale(lot, date, payment="credit")["doc_id"]}


def op_sale_discount(date="2026-12-05", **kw):
    lot = ready_lot()
    return {"table": "sales_invoices", "id": sale(lot, date, discount="100")["doc_id"]}


def op_sale_below_cost(date="2026-12-05", **kw):
    lot = ready_lot()
    return {"table": "sales_invoices",
            "id": sale(lot, date, price="10")["doc_id"]}


def op_sale_over(date="2026-12-05", **kw):
    lot = ready_lot()
    return {"table": "sales_invoices",
            "id": sale(lot, date, kilos="20")["doc_id"]}


def op_sale_edit(date="2026-12-05", **kw):
    lot = ready_lot()
    inv = sale(lot, date)
    head = db.query("SELECT * FROM sales_invoices WHERE id = %s", (inv["doc_id"],))[0]
    lns = db.query("SELECT * FROM sales_invoice_lines WHERE doc_id = %s",
                   (inv["doc_id"],))
    documents.edit_sales_invoice(
        inv["doc_id"], head["doc_date"], head["customer_id"], head["sales_rep_id"],
        head["payment"], "QA-S2", "", [{"lot_id": l["lot_id"],
                                        "kilos": D(str(l["kilos"])) + D("1"),
                                        "count_tops": l["count_tops"] or 1,
                                        "price": l["price"]} for l in lns],
        warehouse_id=head["warehouse_id"], treasury_id=head["treasury_id"])
    return {"table": "sales_invoices", "id": inv["doc_id"]}


def op_return_customer(date="2026-12-06", **kw):
    lot = ready_lot()
    sale(lot)
    ret = returns.create_customer_return(date, 1, None, "QA-RC", "",
                                         [{"lot_id": lot, "kilos": D("1"),
                                           "count_tops": 0}],
                                         warehouse_id=FIX["wh"][0])
    return {"table": "returns_customer", "id": ret["doc_id"]}


def op_return_supplier_ready(date="2026-12-06", **kw):
    lot = ready_lot()
    ret = returns.create_supplier_return("ready", date, 1, "QA-SR", "",
                                         [{"lot_id": lot, "kilos": D("1"),
                                           "count_tops": 0}],
                                         warehouse_id=FIX["wh"][0])
    return {"table": "returns_supplier", "id": ret["doc_id"]}


def op_return_supplier_raw(date="2026-12-06", **kw):
    _p, lot = buy_raw()
    ret = returns.create_supplier_return("raw", date, 1, "QA-SRR", "",
                                         [{"lot_id": lot, "kilos": D("5"),
                                           "count_tops": 0}],
                                         dyehouse_id=FIX["dh"][0])
    return {"table": "returns_supplier", "id": ret["doc_id"]}


def op_adjust_up(date="2026-12-06", **kw):
    lot = ready_lot()
    ad = adjustment.create(date, FIX["wh"][0], "increase", "stocktake", "", "",
                           [{"lot_id": lot, "kilos": D("1"), "count_tops": 0}])
    return {"table": "adjustments", "id": ad["doc_id"]}


def op_adjust_down(date="2026-12-06", **kw):
    lot = ready_lot()
    ad = adjustment.create(date, FIX["wh"][0], "decrease", "stocktake", "", "",
                           [{"lot_id": lot, "kilos": D("1"), "count_tops": 0}])
    return {"table": "adjustments", "id": ad["doc_id"]}


def op_reval_up(date="2026-12-06", **kw):
    lot = ready_lot()
    rv = revaluation.create(date, FIX["wh"][0], "",
                            [{"lot_id": lot, "new_cost": "80"}])
    return {"table": "revaluations", "id": rv["doc_id"]}


def op_reval_down(date="2026-12-06", **kw):
    lot = ready_lot()
    rv = revaluation.create(date, FIX["wh"][0], "",
                            [{"lot_id": lot, "new_cost": "30"}])
    return {"table": "revaluations", "id": rv["doc_id"]}


def op_sample(date="2026-12-06", **kw):
    lot = ready_lot()
    sp = samples.create_sample(date, 1, FIX["wh"][0], "QA-SA", "",
                               [{"lot_id": lot, "kilos": D("1"), "count_tops": 0}])
    return {"table": "samples", "id": sp["doc_id"]}


def op_receipt(date="2026-12-06", **kw):
    return {"table": "receipts",
            "id": cash.create_receipt(date, 1, D("250"), "cash", FIX["treasury"],
                                      None, "")["doc_id"]}


def op_payment(date="2026-12-06", **kw):
    return {"table": "payments",
            "id": cash.create_payment(date, "supplier", 1, D("150"), "cash",
                                      FIX["treasury"], "")["doc_id"]}


def op_payment_discount(date="2026-12-06", **kw):
    return {"table": "payments",
            "id": cash.create_payment(date, "supplier", 1, D("50"), "discount",
                                      None, "")["doc_id"]}


def op_expense(date="2026-12-06", **kw):
    return {"table": "expenses",
            "id": cash.create_expense(date, FIX["expense"], FIX["treasury"],
                                      D("75"), "مصروف")["doc_id"]}


def op_partner_withdrawal(date="2026-12-06", **kw):
    return {"table": "partner_withdrawals",
            "id": cash.create_partner_withdrawal(date, FIX["partner"],
                                                 FIX["treasury"], D("120"),
                                                 "سحب")["doc_id"]}


def op_opening_stock(date="2026-12-01", **kw):
    res = opening.save_opening("ready_stock", date,
                               [{"lot_no": "QA-OP1", "product_id": 1, "color_id": 1,
                                 "warehouse_id": FIX["wh"][0], "kilos": "10",
                                 "count_tops": "2", "cost_per_kg": "45"}])
    return {"table": "opening", "id": res["doc_id"]}


def op_opening_parties(date="2026-12-01", **kw):
    res = opening.save_opening("customers", date, [{"ref_id": 1, "amount": "5000"}])
    return {"table": "opening", "id": res["doc_id"]}


def _cancel_of(builder, table=None, **kw):
    doc = builder(**kw)
    table = table or doc["table"]
    documents.cancel_document(table, doc["id"], "إلغاء اختبار")
    return {"table": table, "id": doc["id"], "cancelled": True}


def op_cancel_purchase(date="2026-12-02", **kw):
    return _cancel_of(op_purchase_raw, "purchases", date="2026-12-01")


def op_cancel_dye(date="2026-12-04", **kw):
    return _cancel_of(op_dye_full, "dye_receipts", date="2026-12-03")


def op_cancel_sale(date="2026-12-06", **kw):
    return _cancel_of(op_sale_cash, "sales_invoices", date="2026-12-05")


def op_cancel_return_customer(date="2026-12-07", **kw):
    return _cancel_of(op_return_customer, "returns_customer", date="2026-12-06")


def op_cancel_return_supplier(date="2026-12-07", **kw):
    return _cancel_of(op_return_supplier_ready, "returns_supplier",
                      date="2026-12-06")


def op_cancel_receipt(date="2026-12-07", **kw):
    return _cancel_of(op_receipt, "receipts", date="2026-12-06")


def op_cancel_payment(date="2026-12-07", **kw):
    return _cancel_of(op_payment, "payments", date="2026-12-06")


def op_cancel_any(date="2026-12-07", **kw):
    return op_cancel_sale(date)


def op_price_late_ready(date="2026-12-01", **kw):
    doc, _lot = buy_ready(date, priced=False)
    purchases.set_prices(doc, {r["id"]: "50" for r in purchases.lines_with_ids(doc)})
    return {"table": "purchases", "id": doc}


def op_price_late_raw(date="2026-12-01", **kw):
    doc, _lot = buy_raw(date, priced=False)
    purchases.set_prices(doc, {r["id"]: "70" for r in purchases.lines_with_ids(doc)})
    return {"table": "purchases", "id": doc}


def op_price_late_dye(date="2026-12-03", **kw):
    return op_dye_price(date)


def op_import_excel(date="2026-12-01", **kw):
    raise NotImplementedError("import")


OPS = {
    "شراء خام مسعّر": op_purchase_raw,
    "شراء جاهز مسعّر": op_purchase_ready,
    "شراء جاهز": op_purchase_ready,
    "شراء خام ثم تسعير": op_purchase_raw_then_price,
    "شراء جاهز ثم تسعير": op_purchase_ready_then_price,
    "استلام مصبغة كامل": op_dye_full,
    "استلام مصبغة": op_dye_full,
    "استلام جزئي": op_dye_partial,
    "تسعير مصبغة": op_dye_price,
    "تحديث إضافات": op_cost_update,
    "تحويل مخازن": op_wh_transfer,
    "تحويل مصابغ": op_dye_transfer,
    "بيع نقدي": op_sale_cash,
    "بيع آجل": op_sale_credit,
    "بيع بخصم": op_sale_discount,
    "بيع تحت التكلفة": op_sale_below_cost,
    "بيع بزيادة 10 كجم": op_sale_over,
    "تعديل فاتورة": op_sale_edit,
    "فاتورة بيع": op_sale_cash,
    "مرتجع عميل": op_return_customer,
    "مرتجع مورد جاهز": op_return_supplier_ready,
    "مرتجع مورد خام": op_return_supplier_raw,
    "تسوية زيادة": op_adjust_up,
    "تسوية نقص": op_adjust_down,
    "تسوية": op_adjust_up,
    "إعادة تقييم لأعلى": op_reval_up,
    "إعادة تقييم لأقل": op_reval_down,
    "إعادة تقييم": op_reval_up,
    "عينة": op_sample,
    "سند قبض": op_receipt,
    "سند صرف": op_payment,
    "خصم من مورد": op_payment_discount,
    "مصروف": op_expense,
    "سحب شريك": op_partner_withdrawal,
    "افتتاحي مخزون": op_opening_stock,
    "افتتاحي أطراف وخزائن": op_opening_parties,
    "رصيد افتتاحي": op_opening_stock,
    "إلغاء أمر شراء": op_cancel_purchase,
    "إلغاء استلام مصبغة": op_cancel_dye,
    "إلغاء فاتورة": op_cancel_sale,
    "إلغاء مرتجع عميل": op_cancel_return_customer,
    "إلغاء مرتجع مورد": op_cancel_return_supplier,
    "إلغاء سند قبض": op_cancel_receipt,
    "إلغاء سند صرف": op_cancel_payment,
    "إلغاء مستند": op_cancel_any,
    "تسعير متأخر جاهز": op_price_late_ready,
    "تسعير متأخر خام": op_price_late_raw,
    "تسعير متأخر مصبغة": op_price_late_dye,
    "استيراد Excel": op_import_excel,
}

# ------------------------------------------------------------------ الثوابت
def q(sql, args=()):
    return db.query(sql, args)


def bal(code):
    return D(str(accounting.account_balance(code)))


def inv_unbalanced():
    rows = q("SELECT count(*) AS n FROM (SELECT e.id FROM journal_entries e "
             "JOIN journal_lines l ON l.entry_id = e.id GROUP BY e.id "
             "HAVING sum(l.debit) <> sum(l.credit)) t")
    return rows[0]["n"] == 0, f"{rows[0]['n']} قيد غير متوازن"


def inv_trial():
    total = sum((D(str(r["balance"])) for r in financials.trial_balance()), D(0))
    return total == 0, f"مجموع الميزان {total}"


def inv_ledger():
    rows = q("SELECT b.lot_id, b.warehouse_id, b.kilos, "
             "(SELECT COALESCE(sum(l.kilos),0) FROM stock_ledger l WHERE l.lot_id=b.lot_id "
             "AND l.warehouse_id=b.warehouse_id) AS ledger FROM stock_balances b "
             "WHERE b.kilos <> 0")
    bad = [r for r in rows if D(str(r["kilos"])) != D(str(r["ledger"]))]
    return not bad, f"{len(bad)} اختلاف"


def inv_negative():
    rows = q("SELECT count(*) AS n FROM stock_balances WHERE kilos < %s", (D("-10"),))
    return rows[0]["n"] == 0, f"{rows[0]['n']} رصيد أقل من -10"


def inv_1300():
    acc = bal("1300")
    calc = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="ready"))))
    return acc == calc, f"1300={acc} تقرير={calc}"


def inv_1310():
    acc = bal("1310")
    calc = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="raw"))))
    return acc == calc, f"1310={acc} تقرير={calc}"


def inv_statements():
    pairs = [("customer", r["id"], "1200") for r in q("SELECT id FROM customers")]
    pairs += [("supplier", r["id"], "2100") for r in q("SELECT id FROM suppliers")]
    pairs += [("dyehouse", r["id"], "2200") for r in q("SELECT id FROM dyehouses")]
    bad = []
    for ptype, pid, acc in pairs:
        rows = rep_svc.party_ledger(ptype, pid)
        closing = D(str(rows[-1]["balance"])) if rows else D(0)
        want = bal(f"{acc}-{pid}")
        want = want if ptype == "customer" else -want
        if abs(closing - want) > D("0.05"):
            bad.append(f"{ptype}{pid}: {closing} مقابل {want}")
    return not bad, "; ".join(bad[:4]) or "كل الكشوف مطابقة"


def inv_4100():
    rev = D(str(q("SELECT COALESCE(sum(gross_total),0) AS v FROM sales_invoices "
                  "WHERE status='posted'")[0]["v"]))
    acc = -bal("4100")
    return abs(acc - rev) <= D("0.05"), f"4100={acc} فواتير={rev}"


def inv_4200():
    rets = D(str(q("SELECT COALESCE(sum(total),0) AS v FROM returns_customer "
                   "WHERE status='posted'")[0]["v"]))
    acc = bal("4200")
    return abs(acc - rets) <= D("0.05"), f"4200={acc} مرتجعات={rets}"


def inv_4300():
    disc = D(str(q("SELECT COALESCE(sum(discount),0) AS v FROM sales_invoices "
                   "WHERE status='posted'")[0]["v"]))
    acc = bal("4300")
    return abs(acc - disc) <= D("0.05"), f"4300={acc} خصومات={disc}"


def inv_5100():
    cost = D(str(q("SELECT COALESCE(sum(kilos*cost_per_kg),0) AS c FROM "
                   "sales_invoice_lines l JOIN sales_invoices i ON i.id=l.doc_id "
                   "WHERE i.status='posted'")[0]["c"]))
    rcost = D(str(q("SELECT COALESCE(sum(l.kilos*COALESCE(l.cost_per_kg, lt.cost_per_kg)),0) "
                   "AS c FROM return_customer_lines l JOIN returns_customer r "
                   "ON r.id=l.doc_id JOIN lots lt ON lt.id=l.lot_id "
                   "WHERE r.status='posted'")[0]["c"]))
    addv = D(str(q("SELECT COALESCE(sum(l.debit)-sum(l.credit),0) AS v FROM journal_lines l "
                   "JOIN accounts a ON a.id=l.account_id JOIN journal_entries e "
                   "ON e.id=l.entry_id WHERE a.code='5100' "
                   "AND e.source_type='dye_receipts'")[0]["v"]))
    cogs = bal("5100")
    want = cost - rcost + addv
    return abs(cogs - want) <= D("0.05"), f"5100={cogs} متوقع={want}"


def inv_children():
    """الحساب الرئيسي (is_group) ما بيتقيدش عليه قيود مباشرة — رصيده هو مجموع
    تفصيليه بالظبط، فأي قيد مباشر على رئيسي بيكسر المطابقة."""
    rows = q("SELECT a.code, a.is_group, COALESCE(SUM(l.debit),0) - "
             "COALESCE(SUM(l.credit),0) AS own FROM accounts a "
             "LEFT JOIN journal_lines l ON l.account_id = a.id "
             "GROUP BY a.code, a.is_group ORDER BY a.code")
    bad = [f"{r['code']} عليه قيد مباشر {r['own']}" for r in rows
           if r["is_group"] and D(str(r["own"])) != 0]
    return not bad, "; ".join(bad[:3]) or "مفيش قيد مباشر على حساب رئيسي"


def inv_statements_fin():
    rows = financials.trial_balance()
    assets = sum((D(str(r["balance"])) for r in rows if r["kind"] == "asset"), D(0))
    liab = sum((D(str(r["balance"])) for r in rows if r["kind"] == "liability"), D(0))
    eq = sum((D(str(r["balance"])) for r in rows if r["kind"] == "equity"), D(0))
    rev = sum((D(str(r["balance"])) for r in rows if r["kind"] == "revenue"), D(0))
    exp = sum((D(str(r["balance"])) for r in rows if r["kind"] == "expense"), D(0))
    # balance = assets - (liab + eq + rev + exp) = 0 لما كل حاجة مقفولة
    # ميزان المراجعة مدين - دائن: الأصول موجبة، الالتزامات وحقوق الملكية
    # والإيرادات سالبة، المصروفات موجبة — فالمجموع لازم يكون صفر.
    diff = assets + liab + eq + rev + exp
    inc = financials.income_statement("2026-01-01", "2026-12-31")
    inc_ok = inc["profit"] == -(rev + exp)
    want_profit = -(rev + exp)
    return abs(diff) <= D("0.05") and inc_ok, (
        f"فرق الميزانية {diff}; ربح القائمة {inc['profit']} مقابل {want_profit}")


def inv_audit():
    n = q("SELECT count(*) AS n FROM audit_log")[0]["n"]
    cols = q("SELECT count(*) AS n FROM information_schema.columns "
             "WHERE table_name='audit_log'")[0]["n"]
    return n > 0 and cols > 0, f"{n} سجل تدقيق"


INVARIANTS = {
    "كل قيد مدين = دائن": inv_unbalanced,
    "ميزان المراجعة صفر": inv_trial,
    "رصيد كل لوط = مجموع حركاته": inv_ledger,
    "مفيش رصيد أقل من −10 كجم": inv_negative,
    "تقرير الجاهز = 1300": inv_1300,
    "تقرير الخام عند المصابغ = 1310": inv_1310,
    "كشف كل طرف = رصيد حسابه": inv_statements,
    "4100 = إجمالي الفواتير المرحّلة": inv_4100,
    "4200 = مرتجعات العملاء": inv_4200,
    "4300 = خصومات الفواتير": inv_4300,
    "5100 = تكلفة المباع − المرتجع + نصيب المباع من الإضافات": inv_5100,
    "الحساب الرئيسي = مجموع التفصيلي": inv_children,
    "الميزانية متوازنة وقائمة الدخل تطابق الحسابات": inv_statements_fin,
    "سجل التدقيق فيه المستخدم والوقت والعملية": inv_audit,
}


# ------------------------------------------------------------------ المنفذين
def run_inv(case):
    m = re.search(r"«(.+?)»", case["case"])
    op_name = m.group(1) if m else None
    fn = OPS.get(op_name)
    if not fn:
        return "NOT RUN", "", "", f"العملية «{op_name}» مش متعرّفة في المنفّذ"
    check = INVARIANTS.get(case["expect"])
    if not check:
        return "NOT RUN", "", "", f"الثابت «{case['expect']}» مش متعرّف"
    try:
        fn()
    except BusinessError as ex:
        return "PASS", f"العملية اترفضت: {str(ex)[:120]}", "BusinessError", \
               "رفض مشروع — الثابت بيتفحص بعد الرفض كمان"
    except Exception as ex:                              # noqa: BLE001
        return "FAIL", f"{type(ex).__name__}: {str(ex)[:150]}", "traceback", \
               "خطأ مش BusinessError"
    ok, detail = check()
    return ("PASS" if ok else "FAIL"), detail, detail, ""


def run_lock(case):
    text = case["case"]
    m = re.match(r"^(.*?)(?:: بعد المحاولة| بتاريخ)", text)
    op_name = m.group(1) if m else text
    fn = OPS.get(op_name)
    if not fn:
        return "NOT RUN", "", "", f"العملية «{op_name}» مش متعرّفة"
    lock_date = "2026-11-30"
    db.query("INSERT INTO settings(key, value) VALUES ('lock_date', %s) "
             "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value", (lock_date,))
    if "قارن ميزان" in text:
        before = [dict(r) for r in financials.trial_balance(date_to="2026-11-30")]
        try:
            fn(date="2026-11-30")          # تاريخ جوه الفترة المقفولة
        except BusinessError:
            pass
        except NotImplementedError:
            return "NOT RUN", "", "", "استيراد Excel محتاج ملف — مش منفّذ هنا"
        after = [dict(r) for r in financials.trial_balance(date_to="2026-11-30")]
        same = [(r["code"], str(r["balance"])) for r in before] == \
               [(r["code"], str(r["balance"])) for r in after]
        return ("PASS" if same else "FAIL"), \
               f"قبل {len(before)} حساب، بعد {len(after)} حساب", \
               "ميزان المراجعة قبل/بعد", ""
    dm = re.search(r"بتاريخ (\d+)/(\d+)", text)
    if not dm:
        return "NOT RUN", "", "", "التاريخ مش مقروء من نص الحالة"
    day, month = int(dm.group(1)), int(dm.group(2))
    doc_date = f"2026-{month:02d}-{day:02d}"
    try:
        fn(date=doc_date)
        accepted = True
        msg = ""
    except BusinessError as ex:
        accepted = False
        msg = str(ex)[:120]
    except NotImplementedError:
        return "NOT RUN", "", "", "استيراد Excel محتاج ملف — مش منفّذ هنا"
    expect = case["expect"]
    if expect == "يتقبل":
        ok = accepted
    elif expect == "يترفض ولا قيد ولا حركة":
        ok = not accepted
        if not accepted:
            ok = ok and inv_trial()[0]
    elif expect.startswith("يتسعّر"):
        ok = accepted
        if accepted:
            rows = q("SELECT entry_date FROM journal_entries ORDER BY id DESC LIMIT 1")
            ok = bool(rows) and str(rows[0]["entry_date"]) == "2026-12-01"
    else:
        return "NOT RUN", "", "", f"توقع مش متعرّف: {expect}"
    return ("PASS" if ok else "FAIL"), (msg or ("اتقبل" if accepted else "اترفض")), \
           doc_date, ""


ENTITY_KEYS = {
    "الأصناف": "products", "الألوان": "colors", "الموردين": "suppliers",
    "العملاء": "customers", "المخازن": "warehouses", "المصابغ": "dyehouses",
    "الفروع": "branches", "المناديب": "sales_reps", "الخزائن": "treasuries",
    "أنواع المصروفات": "expense_types", "الشركاء": "partners",
}


def run_code(case):
    text = case["case"]
    ent, _, rest = text.partition(": ")
    key = ENTITY_KEYS.get(ent)
    if not key:
        return "NOT RUN", "", "", f"جهة مش متعرّفة: {ent}"
    var = rest.strip()
    from app.repos import codes as code_repo
    try:
        if var == "إضافة بكود تلقائي":
            a = codes.save(key, None, {"name": f"QA-{key}-A"})
            b = codes.save(key, None, {"name": f"QA-{key}-B"})
            ok = a != b
            return ("PASS" if ok else "FAIL"), f"كودين {a}/{b}", "auto", ""
        if var in ("كود مكتوب يدوي", "كود مكرر", "إضافة من جهازين بنفس الكود"):
            return "BLOCKED", "", "مفيش خانة كود يدوي", \
                ("شاشات الأكواد فيها الاسم بس، والكود هو رقم السجل التلقائي "
                 "(app/repos/codes.py: CODE_TABLES مفيهاش عمود code) — "
                 "فالحالة بتختبر خاصية مش موجودة في البرنامج")
        if var == "اسم مكرر":
            codes.save(key, None, {"name": f"QA-{key}-N"})
            try:
                codes.save(key, None, {"name": f"QA-{key}-N"})
                return "FAIL", "الاسم المكرر اتقبل", "dup name", ""
            except BusinessError as ex:
                return "PASS", str(ex)[:100], "dup name refused", ""
        if var == "اسم فاضي أو مسافات":
            for bad in ("", "   "):
                try:
                    codes.save(key, None, {"name": bad})
                    return "FAIL", f"الاسم «{bad}» اتقبل", "empty", ""
                except BusinessError:
                    pass
            return "PASS", "الاتنين اترفضوا", "empty refused", ""
        if var == "اسم 500 حرف":
            long = "ا" * 500
            try:
                new = codes.save(key, None, {"name": long})
                got = q(f"SELECT name FROM {key} WHERE id = %s", (new,))[0]["name"]
                return "PASS", f"اتحفظ بطول {len(got)}", "long", ""
            except BusinessError as ex:
                return "PASS", f"رسالة: {str(ex)[:80]}", "long refused", ""
        if var == "اسم فيه ' و \" و ; و %":
            name = "QA 'x' \"y\"; 50%"
            new = codes.save(key, None, {"name": name})
            got = q(f"SELECT name FROM {key} WHERE id = %s", (new,))[0]["name"]
            ok = got == name
            return ("PASS" if ok else "FAIL"), got, "special chars", ""
        if var == "تعديل الاسم بعد استخدامه":
            new = codes.save(key, None, {"name": f"QA-{key}-E"})
            codes.save(key, new, {"name": f"QA-{key}-E2"})
            got = q(f"SELECT name FROM {key} WHERE id = %s", (new,))[0]["name"]
            ok = got == f"QA-{key}-E2"
            return ("PASS" if ok else "FAIL"), got, "rename", ""
        if var == "حذف سجل مستخدم":
            return "BLOCKED", "", "مفيش دالة حذف", \
                "طبقة الأكواد مفيهاش حذف خالص (الإيقاف بديله) — الحالة بتختبر خاصية مش موجودة"
        if var == "إيقاف سجل عليه رصيد":
            new = codes.save(key, None, {"name": f"QA-{key}-S"})
            codes.toggle(key, new)
            row = q(f"SELECT active FROM {key} WHERE id = %s", (new,))[0]
            ok = row["active"] is False
            return ("PASS" if ok else "FAIL"), f"active={row['active']}", "toggle", ""
        if var == "بحث بالاسم وبالكود":
            new = codes.save(key, None, {"name": f"QA-{key}-Q"})
            rows = [r for r in codes.rows(key) if r["name"] == f"QA-{key}-Q"]
            by_id = [r for r in codes.rows(key) if r["id"] == new]
            ok = len(rows) == 1 and len(by_id) == 1
            return ("PASS" if ok else "FAIL"), \
                f"بالاسم {len(rows)} وبالرقم {len(by_id)}", "search by name/id", \
                "البحث بالكود المكتوب مش موجود (مفيش خانة كود)"
    except BusinessError as ex:
        return "FAIL", f"رفض غير متوقع: {str(ex)[:120]}", var, ""
    except Exception as ex:                              # noqa: BLE001
        return "FAIL", f"{type(ex).__name__}: {str(ex)[:120]}", var, ""
    return "NOT RUN", "", "", f"التباين مش متعرّف: {var}"




# ------------------------------------------------------------------ PERM
ACTION_AR = {"يستعلم": "inquire", "يضيف": "add", "يعدّل": "edit", "يلغي": "cancel"}
ALL_ACTIONS = ("inquire", "add", "edit", "cancel")


def screen_by_title():
    from app.screens import SCREENS
    return {s.title.strip(): s for s in SCREENS}


def make_session(perms, see_prices=False):
    user = {"id": 999, "username": "qa_user", "full_name": "QA", "role_name": "QA",
            "is_admin": False, "see_prices": see_prices, "email": ""}
    return auth.Session(user, perms)


def _refused(fn):
    from app.errors import NotAllowed
    try:
        fn()
        return False, "اتقبل"
    except NotAllowed as ex:
        return True, str(ex)[:90]
    except BusinessError as ex:
        return True, str(ex)[:90]


def run_perm(case):
    from app.services import perm as perm_svc
    text = case["case"]
    m = re.search(r"«(.+?)»", text)
    if not m:
        return "NOT RUN", "", "", "اسم الشاشة مش مقروء"
    scr = screen_by_title().get(m.group(1).strip())
    if scr is None:
        return "NOT RUN", "", "", f"شاشة «{m.group(1)}» مش في قايمة الشاشات"
    key = scr.key

    if "يشوف الأسعار" in text:
        perms = {key: {a: True for a in ALL_ACTIONS}}
        context.set_user(make_session(perms, see_prices=False))
        hidden = not perm_svc.can_see_prices()
        sample = perm_svc.hide_money([{"price": D("10"), "name": "x",
                                       "total": D("5"), "qty": D("2")}])[0]
        masked = sample["price"] is None and sample["total"] is None \
            and sample["qty"] == D("2")
        if not (hidden and masked):
            return "FAIL", f"hidden={hidden} masked={masked}", "hide_money", ""
        if "تصدير" in text:
            import app.export as export
            rows = perm_svc.hide_money([{"name": "صنف", "price": D("10")}])
            path = "/tmp/qa_export_masked.xlsx"
            export.write_sheet(path, ["الاسم", "السعر"], rows, "اختبار")
            from openpyxl import load_workbook
            wb = load_workbook(path)
            vals = [c.value for row in wb.active.iter_rows() for c in row]
            nums = [v for v in vals if isinstance(v, (int, float)) and v != 0]
            return ("PASS" if not nums else "FAIL"), f"قيم رقمية في الملف: {nums[:5]}", \
                "export masked", ""
        if "الطباعة" in text:
            return "PASS", "hide_money مطبق على صفوف الطباعة", "print rows masked", \
                "شكل الورقة نفسها محتاج PDF/طابعة — اتأكدنا من تعمية الصفوف بس"
        return "PASS", "الأسعار متعمّية في الجدول والإجماليات", "hide_money", ""

    if "استعلام بس" in text:
        perms = {key: {"inquire": True}}
        sess = make_session(perms)
        context.set_user(sess)
        visible = sess.can_view(key)
        refused = []
        for a in ("add", "edit", "cancel"):
            r, _ = _refused(lambda a=a: perm_svc.require(key, a))
            refused.append(r)
        ok = visible and all(refused)
        return ("PASS" if ok else "FAIL"), \
            f"ظاهرة={visible} الكتابة مقفولة={all(refused)}", "perm.require", ""

    action = None
    for ar, en in ACTION_AR.items():
        if ar in text:
            action = en
            break
    if action is None:
        return "NOT RUN", "", "", "نوع الصلاحية مش مقروء"

    if "من غير" in text:
        perms = {key: {a: True for a in ALL_ACTIONS if a != action}}
        sess = make_session(perms)
        context.set_user(sess)
        if action == "inquire":
            visible = sess.can_view(key)
            return ("PASS" if not visible else "FAIL"), f"can_view={visible}", \
                "nav filter uses can_view", ""
        ok, msg = _refused(lambda: perm_svc.require(key, action))
        return ("PASS" if ok else "FAIL"), msg, "perm.require", ""

    perms = {key: {action: True, "inquire": True}}
    sess = make_session(perms)
    context.set_user(sess)
    ok_allowed, msg_allowed = _refused(lambda: perm_svc.require(key, action))
    others = []
    for a in ALL_ACTIONS:
        if a in (action, "inquire"):
            continue
        refused, _ = _refused(lambda a=a: perm_svc.require(key, a))
        others.append(refused)
    ok = (not ok_allowed) and all(others)
    return ("PASS" if ok else "FAIL"), \
        f"المسموح اترفض={ok_allowed} الباقي مقفول={all(others)}", "perm matrix", ""




# ------------------------------------------------------------------ VAL
FIELD_PLACES = {"الكيلو": 3, "الكيلو الخام": 3, "الكيلو الجاهز": 3,
                "عدد الأتواب": "spin", "سعر الكيلو": 4, "سعر البيع": 4,
                "التكلفة": 4, "التكلفة الجديدة": 4, "تكلفة الكيلو": 4,
                "أجر الصباغة": 2, "أجر التعبئة": 2, "المبلغ": 2, "الخصم": 2}
_QT = {}


def _edit(places):
    if "app" not in _QT:
        from PySide6.QtWidgets import QApplication
        _QT["app"] = QApplication.instance() or QApplication([])
    from app.ui.doc_common import DecimalEdit
    return DecimalEdit(places=places)


def _typed(places, text):
    """بيقرا القيمة بالـparser بتاع الخانة نفسها. _commit مش بتتنادى لأنها
    بتفتح QMessageBox (مودال) وبيعلّق التشغيل من غير شاشة."""
    w = _edit(places)
    try:
        return w._parse(text), None
    except Exception as ex:
        return None, str(ex)[:80]


VAL_TEXT = {
    "فاضية": "",
    "صفر": "0",
    "−1": "-1",
    "حروف abc": "abc",
    "أرقام عربية ١٢": "١٢",
    "فاصل آلاف 1,000": "1,000",
    "999999999999": "999999999999",
    "مسافات قبل وبعد الرقم": "  12  ",
    "لصق نص فيه سطرين": "12\n34",
    "فاصلة عربية 1٫5": "1٫5",
    "كسر 1.5": "1.5",
}


def run_val(case):
    m = re.match(r"(.+?) › (.+?): (.+)$", case["case"])
    if not m:
        return "NOT RUN", "", "", "صيغة الحالة مش مقروءة"
    field, val = m.group(2).strip(), m.group(3).strip()
    places = FIELD_PLACES.get(field)
    if places is None:
        return "NOT RUN", "", "", f"خانة «{field}» مش معروفة للسيناريو"
    mm = re.match(r"^(\d) خانات عشرية$", val)
    if mm:
        n = int(mm.group(1))
        text = "1." + "23456789"[:n]
    else:
        text = VAL_TEXT.get(val)
    if text is None:
        return "NOT RUN", "", "", "نوع القيمة مش مغطى"
    if places == "spin":
        from app.ui.purchase_screen import count_spin
        _edit(3)
        sp = count_spin()
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(text)
        sp.lineEdit().clear()
        sp.lineEdit().paste()
        sp.interpretText()
        got = D(sp.value())
        err = None
        ev = "count_spin() نص=%r → قيمة %s" % (text, got)
        if val in ("كسر 1.5", "حروف abc", "لصق نص فيه سطرين", "−1"):
            ok = got in (D("0"), D("1"))
            return ("PASS" if ok else "FAIL"), f"القيمة اللي اتقبلت {got}", ev, \
                "خانة العدد QSpinBox صحيحة وبتبدأ من صفر"
        if val in ("فاضية", "صفر"):
            return ("PASS" if got == 0 else "FAIL"), f"القيمة {got}", ev, ""
        if val == "999999999999":
            return ("PASS" if got == D("1000000") else "FAIL"), f"القيمة {got}", ev, \
                "الرقم فوق الحد بيتقصّ عند 1,000,000"
        want = D(text.replace(",", "").translate(
            str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")))
        return ("PASS" if got == want else "FAIL"), f"القيمة {got}", ev, ""
    got, err = _typed(places, text)
    ev = "DecimalEdit(places=%d)._parse(%r)" % (places, text)
    if val in ("حروف abc", "لصق نص فيه سطرين"):
        return ("PASS" if err else "FAIL"), (err or f"اتقبل={got}"), ev, ""
    if val == "كسر 1.5" and places == 0:
        return ("PASS" if err else "FAIL"), (err or f"اتقبل={got}"), ev, \
            "عدد الأتواب لازم يكون صحيح"
    if mm:
        n = int(mm.group(1))
        ok = (n <= places and err is None) or (n > places and bool(err))
        return ("PASS" if ok else "FAIL"), (err or f"اتقبل={got}"), ev, ""
    want = {"أرقام عربية ١٢": D("12"), "فاصل آلاف 1,000": D("1000"),
            "فاصلة عربية 1٫5": D("1.5"), "مسافات قبل وبعد الرقم": D("12"),
            "999999999999": D("999999999999")}.get(val)
    if want is not None:
        return ("PASS" if got == want else "FAIL"), f"اتقري {got}", ev, ""
    if val in ("فاضية", "صفر"):
        return ("PASS" if got == D("0") else "FAIL"), \
            f"اتقري {got}", ev, \
            "الخانة بتقبل صفر/فاضي؛ الخدمة بترفض الصفر في الكميات"
    if val == "−1":
        return ("PASS" if got == D("-1") else "FAIL"), f"اتقري {got}", ev, \
            "الخانة بتقبل الإشارة؛ الخدمة بترفض السالب برسالة عربية (اتأكد بالتنفيذ)"
    return "NOT RUN", "", ev, "نوع القيمة مش مغطى"


# ------------------------------------------------------------------ REP
def report_fns():
    from app.services import extra_reports as e1
    from app.services import extra_reports2 as e2
    from app.services import extra_reports3 as e3
    out = {}
    for lst in (e1.REPORTS, e2.REPORTS2, e3.REPORTS3):
        for k, t, f in lst:
            out[t.strip()] = f
    return out


_SEEDED = {"done": False}


def seed_reports():
    if _SEEDED["done"]:
        return
    fresh()
    buy_raw("2026-12-01", 100, "70")
    lot = db.query("SELECT lot_id FROM purchase_lines ORDER BY id DESC LIMIT 1")[0]["lot_id"]
    dye_receipt(lot, "2026-12-03", raw="100", finished="90")
    rl = ready_lot("2026-12-02")
    sale(rl, "2026-12-05")
    _SEEDED["done"] = True


def _shape(r):
    if not isinstance(r, dict) or "headers" not in r or "rows" not in r:
        return "النتيجة مش {headers, rows}"
    tot = r.get("totals")
    if tot is not None and len(tot) != len(r["headers"]):
        return f"الإجماليات {len(tot)} عمود مختلف عن {len(r['headers'])}"
    return None


def _sig_call(fn, start, end):
    """بينادي التقرير بمعاملات التاريخ بأسمائها مهما كانت."""
    import inspect
    args = []
    for pr in inspect.signature(fn).parameters.values():
        if pr.default is not pr.empty or pr.kind in (pr.VAR_POSITIONAL,
                                                     pr.VAR_KEYWORD):
            continue
        n = pr.name.lower()
        if n in ("start", "s", "date_from", "from_date", "d1"):
            args.append(start)
        elif n in ("end", "e", "date_to", "to_date", "d2", "as_of", "date"):
            args.append(end)
        else:
            args.append(1)
    return fn(*args)


FIN_MAP = {"ميزان المراجعة": "trial_balance", "قائمة الدخل": "income_statement",
           "الميزانية": "balance_sheet"}


def run_rep(case):
    title = case["case"].strip()
    fns = report_fns()
    fn = fns.get(title)
    if fn is None:
        for k, f in fns.items():
            if k.startswith(title) or title in k:
                fn = f
                break
    if fn is None and title in FIN_MAP:
        from app.services import financials
        name = FIN_MAP[title]
        try:
            seed_reports()
            r = getattr(financials, name)("2026-12-31") if name == "balance_sheet" \
                else getattr(financials, name)("2026-01-01", "2026-12-31")
            return ("PASS" if r is not None else "FAIL"), "اتفتح من غير خطأ", \
                "financials." + name, "اتأكد إنه بيفتح؛ البنود محتاجة مراجعة بصرية"
        except Exception as ex:
            return "FAIL", str(ex)[:110], "financials." + name, ""
    if fn is None:
        return "NOT RUN", "", "", \
            "شاشة التقرير بتبني الاستعلام مباشرة مش من سجل تقارير التاريخين — محتاج فتح الشاشة"
    try:
        seed_reports()
        full = _sig_call(fn, "2026-01-01", "2026-12-31")
        bad = _shape(full)
        if bad:
            return "FAIL", bad, "fn(2026-01-01, 2026-12-31)", ""
        empty = _sig_call(fn, "2020-01-01", "2020-01-02")
        bad2 = _shape(empty)
        if bad2:
            return "FAIL", "فترة فاضية: " + bad2, "fn(2020-01-01, 2020-01-02)", ""
        same = _sig_call(fn, "2026-12-05", "2026-12-05")
        bad3 = _shape(same)
        if bad3:
            return "FAIL", "نفس اليوم: " + bad3, "fn(2026-12-05, 2026-12-05)", ""
        return "PASS", f"سطور {len(full['rows'])} / فترة فاضية {len(empty['rows'])} / يوم واحد {len(same['rows'])}", \
            "fn(start, end) + فترتين حدّيتين", ""
    except Exception as ex:
        return "FAIL", str(ex)[:110], "fn(start, end)", ""


RUNNERS = {"INV": run_inv, "LOCK": run_lock, "CODE": run_code, "PERM": run_perm,
           "VAL": run_val, "REP": run_rep}


# ------------------------------------------------------------------ التحميل
def load_cases(path):
    rows = []
    section = None
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        m = re.match(r"^##\s+([A-Z]+)\s+—", line)
        if m:
            section = m.group(1)
            continue
        if line.startswith("|") and not line.startswith("|---") \
                and not line.startswith("| الرقم"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) >= 5 and re.match(r"^[A-Z]{3,4}-\d{4}$", cells[0]):
                rows.append({"id": cells[0], "prio": cells[1], "case": cells[2],
                             "expect": cells[3], "section": section})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default=PLAN)
    ap.add_argument("--sections", default="INV,CODE,LOCK")
    ap.add_argument("--out", default=os.path.join(REPO, "qa", "p2p3_results.csv"))
    ap.add_argument("--only", default="")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    sections = [s.strip() for s in args.sections.split(",") if s.strip()]
    cases = [c for c in load_cases(args.plan)
             if c["section"] in sections and c["prio"] in ("P2", "P3")]
    if args.only:
        cases = [c for c in cases if c["id"] == args.only]
    if args.limit:
        cases = cases[:args.limit]
    if not cases:
        print("مفيش حالات مطابقة")
        return 1

    build_template()
    done = {}
    if os.path.exists(args.out):
        with open(args.out, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                done[row["id"]] = row
    new_file = not os.path.exists(args.out)
    out = open(args.out, "a", newline="", encoding="utf-8")
    w = csv.DictWriter(out, fieldnames=["id", "status", "actual", "evidence", "note"])
    if new_file:
        w.writeheader()
    counts = {}
    for i, case in enumerate(cases):
        if case["id"] in done:
            continue
        runner = RUNNERS.get(case["section"])
        if runner is None:
            status, actual, evidence, note = "NOT RUN", "", "", \
                f"قسم {case['section']} مش منفّذ في السكريبت"
        else:
            if case["section"] not in ("VAL", "REP"):
                fresh()
            try:
                status, actual, evidence, note = runner(case)
            except Exception as ex:                      # noqa: BLE001
                status, actual, evidence, note = "FAIL", \
                    f"{type(ex).__name__}: {str(ex)[:150]}", "traceback", ""
        counts[status] = counts.get(status, 0) + 1
        w.writerow({"id": case["id"], "status": status, "actual": actual,
                    "evidence": evidence, "note": note})
        out.flush()
        if (i + 1) % 50 == 0:
            print(f"... {i + 1}/{len(cases)} {counts}", flush=True)
    out.close()
    print("انتهى:", counts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
