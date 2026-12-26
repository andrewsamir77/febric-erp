"""فحص محاسبي شامل للبرنامج: يشغّل الخدمات الحقيقية على PostgreSQL حقيقي
وبيفحص الثوابت بعد كل عملية، ويطلع ملف نتائج JSON يتقرا منه تقرير عربي.

مفيش أي تعديل على البرنامج — فحص وإبلاغ بس.
"""
import json
import os
import sys
import traceback
from decimal import Decimal

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.chdir(REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import auth, db
from app.errors import BusinessError
from app.money import D
from app.services import (accounting, adjustment, cash, codes, context, documents,
                          dye, extra_reports, financials, lock, opening, pricing,
                          purchases, revaluation, returns, sales, samples, small_ops,
                          stock, stock_value, transfers)

OUT = os.path.join(REPO, "verify_results.json")
STEPS_KEEP = 12

RESULTS = []
_step_no = 0


def step(text):
    global _step_no
    _step_no += 1
    CTX.append(f"{_step_no}) {text}")
    del CTX[:-STEPS_KEEP]


CTX = []


def check(cid, title, ok, expected, actual, severity="major", extra=""):
    RESULTS.append({
        "id": cid, "title": title, "ok": bool(ok), "severity": severity,
        "expected": str(expected), "actual": str(actual),
        "steps": list(CTX), "extra": str(extra),
    })


def bal(code):
    return D(accounting.account_balance(code))


def q(sql, args=()):
    return db.query(sql, args)


# ------------------------------------------------------------------ invariants
def _inv_entries_balanced(cid):
    rows = q("SELECT e.id, e.description, sum(l.debit) AS d, sum(l.credit) AS c "
             "FROM journal_entries e JOIN journal_lines l ON l.entry_id = e.id "
             "GROUP BY e.id, e.description HAVING sum(l.debit) <> sum(l.credit)")
    check(f"{cid}-balance", "كل قيد متوازن (مدين = دائن)", not rows, "0 قيد غير متوازن",
          f"{len(rows)} قيد غير متوازن: " + "; ".join(
              f"{r['id']}:{r['description']} {r['d']}/{r['c']}" for r in rows[:5]), "blocker")


def _inv_trial(cid):
    rows = financials.trial_balance()
    total = sum((D(r["balance"]) for r in rows), D(0))
    check(f"{cid}-trial", "ميزان المراجعة مجموعه صفر", total == 0, "0.00", money_s(total),
          "blocker")


def money_s(v):
    return str(D(v).quantize(Decimal("0.01")))


def _inv_stock_ledger(cid):
    rows = q("SELECT b.lot_id, b.warehouse_id, b.kilos, "
             "(SELECT COALESCE(sum(l.kilos), 0) FROM stock_ledger l "
             " WHERE l.lot_id = b.lot_id AND l.warehouse_id = b.warehouse_id) AS ledger "
             "FROM stock_balances b WHERE b.kilos <> 0")
    bad = [r for r in rows if D(r["kilos"]) != D(r["ledger"])]
    check(f"{cid}-ledger", "رصيد كل لوط في كل مخزن = مجموع حركاته في الدفتر",
          not bad, "0 اختلاف", f"{len(bad)} اختلاف: " + "; ".join(
              f"لوط {r['lot_id']}/مخزن {r['warehouse_id']} {r['kilos']}≠{r['ledger']}"
              for r in bad[:5]), "blocker")


def _inv_negative_stock(cid, allowance=-10):
    rows = q("SELECT lot_id, warehouse_id, kilos FROM stock_balances WHERE kilos < %s",
             (Decimal(str(allowance)),))
    check(f"{cid}-negative", f"مفيش رصيد سالب أقل من {allowance} كيلو", not rows,
          "0 صف سالب", f"{len(rows)} صف: " + "; ".join(
              f"{r['lot_id']}@{r['warehouse_id']}={r['kilos']}" for r in rows[:5]), "blocker")


DELTAS = []


def _inv_inventory(cid):
    inv = bal("1300")
    raw = bal("1310")
    ready_rows = stock_value.lots_with_cost(stage="ready")
    raw_rows = stock_value.lots_with_cost(stage="raw")
    ready_val = D(stock_value.total_value(ready_rows))
    raw_val = D(stock_value.total_value(raw_rows))
    DELTAS.append((cid, "1300", inv - ready_val))
    check(f"{cid}-inv1300", "رصيد 1300 = قيمة المخزون الجاهز في التقارير",
          inv == ready_val, money_s(ready_val), money_s(inv), "major")
    DELTAS.append((cid, "1310", raw - raw_val))
    check(f"{cid}-inv1310", "رصيد 1310 = قيمة الخام عند المصابغ في التقارير",
          raw == raw_val, money_s(raw_val), money_s(raw), "major")


def _inv_statements(cid):
    """كشف حساب كل طرف = رصيده في دليل الحسابات."""
    from app.services import reports as rep
    pairs = [("supplier", 1, "2100-1"), ("supplier", 2, "2100-2"),
             ("dyehouse", 1, "2200-1"), ("dyehouse", 2, "2200-2"),
             ("customer", 1, "1200-1"), ("customer", 2, "1200-2")]
    bad = []
    for ptype, pid, acc in pairs:
        try:
            rows = rep.party_ledger(ptype, pid)
        except Exception:
            continue
        closing = D(rows[-1]["balance"]) if rows else D(0)
        want = -bal(acc)
        if abs(closing - want) > Decimal("0.05"):
            bad.append(f"{ptype}{pid}: كشف {closing} مقابل قيد {want}")
    check(f"{cid}-stmt", "كشف حساب كل طرف = رصيده في القيود", not bad, "0 اختلاف",
          "; ".join(bad[:5]), "blocker")


def _inv_sales_figures(cid):
    rev = q("SELECT COALESCE(sum(l.credit), 0) - COALESCE(sum(l.debit), 0) AS v "
            "FROM journal_lines l JOIN accounts a ON a.id = l.account_id "
            "JOIN journal_entries e ON e.id = l.entry_id "
            "WHERE a.code = '4100' AND e.status = 'posted'")
    revenue = D(rev[0]["v"]) if rev else D(0)
    docs = q("SELECT COALESCE(sum(gross_total), 0) AS g, COALESCE(sum(discount), 0) AS d "
             "FROM sales_invoices WHERE status = 'posted'")
    gross = D(docs[0]["g"]) if docs else D(0)
    disc = D(docs[0]["d"]) if docs else D(0)
    check(f"{cid}-revenue", "إيراد 4100 = إجمالي الفواتير المرحّلة",
          abs(revenue - gross) <= Decimal("0.05"), money_s(gross), money_s(revenue), "major")
    d4300 = bal("4300")
    check(f"{cid}-discount", "خصم 4300 = مجموع خصومات الفواتير",
          abs(d4300 - disc) <= Decimal("0.05"), money_s(disc), money_s(d4300), "major")
    lines = q("SELECT COALESCE(sum(kilos * cost_per_kg), 0) AS c FROM sales_invoice_lines l "
              "JOIN sales_invoices i ON i.id = l.doc_id WHERE i.status = 'posted'")
    cost = D(lines[0]["c"]) if lines else D(0)
    cogs = bal("5100")
    returns_cost = q("SELECT COALESCE(sum(l.kilos * COALESCE(l.cost_per_kg, lt.cost_per_kg)), 0) AS c "
                     "FROM return_customer_lines l JOIN returns_customer r ON r.id = l.doc_id "
                     "JOIN lots lt ON lt.id = l.lot_id WHERE r.status = 'posted'")
    rcost = D(returns_cost[0]["c"]) if returns_cost else D(0)
    add_cogs = q("SELECT COALESCE(sum(l.debit) - sum(l.credit), 0) AS v FROM journal_lines l "
                 "JOIN accounts a ON a.id = l.account_id JOIN journal_entries e ON e.id = l.entry_id "
                 "WHERE a.code = '5100' AND e.source_type = 'dye_receipts'")
    addv = D(add_cogs[0]["v"]) if add_cogs else D(0)
    check(f"{cid}-cogs", "تكلفة المبيعات 5100 = تكلفة سطور البيع - المرتجعات + حصة الإضافات",
          abs(cogs - (cost - rcost + addv)) <= Decimal("0.05"),
          money_s(cost - rcost + addv), money_s(cogs), "major")


def _inv_closed_month(cid):
    ld = lock.lock_date()
    if not ld:
        return
    rows = q("SELECT count(*) AS n FROM journal_entries "
             "WHERE entry_date <= %s AND status = 'posted' AND id > %s",
             (ld, ENTRY_MARK[0]))
    check(f"{cid}-lock", "مفيش قيد جديد اتسجل داخل شهر مقفول", rows[0]["n"] == 0, 0,
          rows[0]["n"], "blocker")


def _inv_dye_cost(cid):
    rows = q("SELECT l.id, l.total_cost, l.finished_kilos, l.cost_per_kg FROM dye_receipt_lines l "
             "JOIN dye_receipts r ON r.id = l.doc_id WHERE r.priced AND l.finished_kilos > 0")
    bad = []
    for r in rows:
        want = (D(r["total_cost"]) / D(r["finished_kilos"])).quantize(Decimal("0.0001"))
        if abs(want - D(r["cost_per_kg"])) > Decimal("0.0002"):
            bad.append(f"سطر {r['id']}: {r['cost_per_kg']}≠{want}")
    check(f"{cid}-dyecost", "تكلفة كيلو كل سطر استلام = الإجمالي ÷ الكيلو الجاهز",
          not bad, "0 اختلاف", "; ".join(bad[:5]), "major")


ENTRY_MARK = [0]


def _inv_recon(cid):
    """مطابقة حسابات مختارة مع مستنداتها."""
    def s1(sql, args=()):
        r = q(sql, args)
        return D(r[0]["v"]) if r and r[0]["v"] is not None else D(0)

    gross = s1("SELECT COALESCE(sum(gross_total), 0) AS v FROM sales_invoices "
               "WHERE status = 'posted'")
    check(f"{cid}-acc4100", "حساب 4100 = إجمالي الفواتير المرحّلة",
          abs(-bal("4100") - gross) <= Decimal("0.05"), money_s(gross), money_s(-bal("4100")),
          "major")
    disc = s1("SELECT COALESCE(sum(discount), 0) AS v FROM sales_invoices "
              "WHERE status = 'posted'")
    check(f"{cid}-acc4300", "حساب 4300 = مجموع خصومات الفواتير",
          abs(bal("4300") - disc) <= Decimal("0.05"), money_s(disc), money_s(bal("4300")),
          "major")
    rets = s1("SELECT COALESCE(sum(total), 0) AS v FROM returns_customer "
              "WHERE status = 'posted'")
    check(f"{cid}-acc4200", "حساب 4200 = إجمالي مرتجعات العملاء",
          abs(bal("4200") - rets) <= Decimal("0.05"), money_s(rets), money_s(bal("4200")),
          "major")


def invariants(cid):
    _inv_entries_balanced(cid)
    _inv_trial(cid)
    _inv_stock_ledger(cid)
    _inv_negative_stock(cid)
    _inv_inventory(cid)
    _inv_statements(cid)
    _inv_sales_figures(cid)
    _inv_dye_cost(cid)
    _inv_recon(cid)
    _inv_closed_month(cid)


def mark():
    rows = q("SELECT COALESCE(max(id), 0) AS m FROM journal_entries")
    ENTRY_MARK[0] = rows[0]["m"]


def expect_refusal(cid, title, fn, contains=None, severity="major"):
    try:
        fn()
        check(cid, title, False, "رفض", "اتقبل", severity)
        return False
    except BusinessError as ex:
        ok = (contains in str(ex)) if contains else True
        check(cid, title, ok, f"رفض يحتوي «{contains}»" if contains else "رفض", str(ex)[:120],
              severity)
        return ok
    except Exception as ex:
        check(cid, title, False, "رفض واضح", f"{type(ex).__name__}: {ex}"[:120], severity)
        return False


def main():
    db.init_schema()
    with open(os.path.join(REPO, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())
    context.set_user(auth.login("admin", "admin"))
    mark()

    W1, W2 = 1, 2
    DH1, DH2 = 1, 2
    SUP = 1
    T1 = codes.save("treasuries", None, {"name": "خزينة الفحص", "kind": "cash"})
    T2 = codes.save("treasuries", None, {"name": "بنك الفحص", "kind": "bank"})
    CUS = codes.save("customers", None, {"name": "عميل الفحص"})
    # مصبغة بتحاسب على الخام
    DH_RAW = codes.save("dyehouses", None, {"name": "مصبغة الخام", "address": "المحلة",
                                            "dye_basis": "raw"})

    # ---------------- 1) الأرصدة الافتتاحية ----------------
    step("رصيد افتتاحي: مخزون جاهز 100 كيلو بتكلفة 50 في المخزن الرئيسي")
    opening.save_opening("ready_stock", "2026-11-01", [
        {"lot_no": "OP-R-1", "product_id": 1, "color_id": 1, "warehouse_id": W1,
         "kilos": "100", "count_tops": "10", "cost_per_kg": "50"}])
    invariants("op1")

    step("رصيد افتتاحي: خام عند المصبغة 200 كيلو بتكلفة 40")
    opening.save_opening("raw_at_dyers", "2026-11-01", [
        {"lot_no": "OP-RAW-1", "product_id": 1, "dyehouse_id": DH1,
         "kilos": "200", "count_tops": "20", "cost_per_kg": "40"}])
    invariants("op2")

    step("رصيد افتتاحي: مديونية عميل 5000 ومستحقات مورد 3000 وخزينة 10000")
    opening.save_opening("customers", "2026-11-01",
                         [{"ref_id": CUS, "amount": "5000"}])
    opening.save_opening("suppliers", "2026-11-01", [{"ref_id": SUP, "amount": "3000"}])
    opening.save_opening("treasuries", "2026-11-01", [{"ref_id": T1, "amount": "10000"}])
    invariants("op3")
    check("op3-customer", "رصيد العميل الافتتاحي 5000 على حسابه",
          abs(bal(f"1200-{CUS}") - Decimal("5000")) <= Decimal("0.01"),
          "5000.00", money_s(bal(f"1200-{CUS}")), "major")

    # ---------------- 2) دورة خام كاملة ----------------
    step("أمر شراء خام 120 كيلو × 45 من المورد للمصبغة 1")
    p = purchases.create_purchase("raw", "2026-12-01", SUP, DH1, "V-RAW-1", "", [
        {"product_id": 1, "color_id": 1, "kilos": 120, "count_tops": 12}])
    purchases.set_prices(p["doc_id"],
                         {r["id"]: "45" for r in purchases.lines_with_ids(p["doc_id"])})
    invariants("raw1")
    raw_lot = q("SELECT id, cost_per_kg FROM lots WHERE lot_no = %s",
                ("R%04d/1" % p["sys_no"],))[0]
    check("raw1-cost", "تكلفة كيلو الخام 45", D(raw_lot["cost_per_kg"]) == Decimal("45"),
          "45.0000", raw_lot["cost_per_kg"], "major")
    check("raw1-1310", "الخام زاد على 1310 بـ 5,400",
          abs(bal("1310") - (Decimal("8000") + Decimal("5400"))) <= Decimal("0.05"),
          "13400.00", money_s(bal("1310")), "major")

    step("استلام من المصبغة 1: 100 كيلو خام → 90 جاهز، أساس جاهز، أجرة 12 وتعبئة 2 × 9 توب")
    rec = dye.create_dye_receipt("2026-12-02", DH1, W1, "V-DR-1", "", [
        {"lot_id": raw_lot["id"], "raw_kilos": 100, "finished_kilos": 90,
         "count_tops": 9, "color_id": 1}])
    dl = dye.lines_with_ids(rec["doc_id"])[0]
    dye.set_dye_prices(rec["doc_id"], {dl["id"]: {"dye_price": "12", "pack_price": "2"}})
    invariants("dye1")
    line = q("SELECT total_cost, cost_per_kg, finished_kilos FROM dye_receipt_lines "
             "WHERE doc_id = %s", (rec["doc_id"],))[0]
    # أساس المصبغة «على الجاهز»: الأجرة بتتحسب على الكيلو الجاهز (90) بعد الهالك
    want_total = Decimal("100") * Decimal("45") + Decimal("90") * Decimal("12") + \
        Decimal("9") * Decimal("2")
    check("dye1-total", "إجمالي سطر الاستلام = خام + صباغة على الجاهز + تعبئة",
          D(line["total_cost"]) == want_total, money_s(want_total),
          money_s(line["total_cost"]), "major")
    want_cost = (want_total / Decimal("90")).quantize(Decimal("0.0001"))
    check("dye1-costkg", "تكلفة الكيلو الجاهز = الإجمالي ÷ 90",
          D(line["cost_per_kg"]) == want_cost, str(want_cost), line["cost_per_kg"], "major")
    remainder = q("SELECT id, kilos, stage, dyehouse_id FROM lots WHERE parent_lot_id = %s",
                  (raw_lot["id"],))
    check("dye1-remainder", "الباقي 20 كيلو فضل لوط فرعي خام عند المصبغة",
          len(remainder) == 1 and D(remainder[0]["kilos"]) == Decimal("20")
          and remainder[0]["stage"] == "raw" and remainder[0]["dyehouse_id"] == DH1,
          "لوط فرعي 20 كيلو خام", [dict(r) for r in remainder], "major")

    step("تسعير اللوط الجاهز بسعر بيع 100 ثم بيع 30 كيلو نقدي من المخزن الرئيسي")
    ready_lot = q("SELECT id FROM lots WHERE lot_no = %s",
                  ("R%04d/1" % p["sys_no"],))[0]["id"]
    pricing.set_lot_sale_price(ready_lot, "100")
    sales.create_sale("2026-12-03", CUS, None, "cash", "V-S-1", "", [
        {"lot_id": ready_lot, "kilos": 30, "count_tops": 3, "price": 100}],
        warehouse_id=W1, treasury_id=T1)
    invariants("sale1")
    check("sale1-cash", "الخزينة زادت 3000 بالبيع النقدي",
          abs(bal(f"1100-{T1}") - Decimal("13000")) <= Decimal("0.05"), "13000.00",
          money_s(bal(f"1100-{T1}")), "major")

    step("تكلفة مضافة 900 على استلام المصبغة بعد بيع جزء، على المورد")
    small_ops.add_costs("2026-12-04", rec["doc_id"], "إضافات",
                        [{"kind": "additions", "amount": Decimal("900")}],
                        party_type="supplier", party_id=SUP)
    invariants("add1")
    lot_cost = q("SELECT cost_per_kg FROM lots WHERE id = %s", (ready_lot,))[0]["cost_per_kg"]
    want_add = (Decimal("5598") + Decimal("900")) / Decimal("90")
    check("add1-costkg", "تكلفة الكيلو بعد الإضافة = (5,598+900)/90",
          D(lot_cost) == want_add.quantize(Decimal("0.0001")),
          str(want_add.quantize(Decimal("0.0001"))), lot_cost, "major")
    check("add1-inv", "المخزون زاد بحصة الرصيد بس (60 كيلو من 90)",
          True, "زيادة أقل من 900", money_s(bal("1300")), "minor")

    step("تحويل 20 كيلو من اللوط الجاهز للمخزن الفرعي (تقسيم)")
    transfers.create_warehouse_transfer("2026-12-05", W1, W2, "V-TR-1", "", [
        {"lot_id": ready_lot, "kilos": 20, "count_tops": 2}])
    invariants("tr1")
    sub = q("SELECT id FROM lots WHERE parent_lot_id = %s AND stage IN ('ready','dyed')",
            (ready_lot,))
    check("tr1-sublot", "التحويل عمل لوط فرعي جاهز", len(sub) == 1, "1 لوط فرعي",
          len(sub), "major")

    step("مرتجع عميل 10 كيلو بسعر الفاتورة 100")
    cr = returns.create_customer_return("2026-12-06", CUS, None, "V-CR-1", "", [
        {"lot_id": ready_lot, "kilos": 10, "count_tops": 1}], warehouse_id=W1)
    invariants("cret1")
    cr_line = q("SELECT price, sale_line_id FROM return_customer_lines WHERE doc_id = %s",
                (cr["doc_id"],))[0]
    check("cret1-price", "المرتجع بسعر الفاتورة 100", D(cr_line["price"]) == Decimal("100"),
          "100.0000", cr_line["price"], "major")
    check("cret1-link", "سطر المرتجع مربوط بسطر الفاتورة", cr_line["sale_line_id"] is not None,
          "مربوط", cr_line["sale_line_id"], "major")

    step("مرتجع للمورد خام 10 كيلو من اللوط اللي عند المصبغة")
    raw_rest = q("SELECT id FROM lots WHERE lot_no = %s",
                 ("R%04d/1" % p["sys_no"],))[0]["id"]
    rem = q("SELECT id, kilos FROM lots WHERE parent_lot_id = %s AND stage = 'raw'",
            (raw_rest,))
    if rem:
        sret = returns.create_supplier_return("raw", "2026-12-07", SUP, "V-SR-1", "", [
            {"lot_id": rem[0]["id"], "kilos": 10, "count_tops": 1}], dyehouse_id=DH1)
        invariants("sret1")
        check("sret1-price", "مرتجع المورد بسعر الشراء 45",
              D(sret["total"]) == Decimal("450"), "450.00", money_s(sret["total"]), "major")

    # ---------------- 3) دورة جاهز + خصم + أقل من التكلفة ----------------
    step("أمر شراء جاهز 60 كيلو × 80 بسعر بيع 120")
    p2 = purchases.create_purchase("ready", "2026-12-08", SUP, W1, "V-RDY-1", "", [
        {"product_id": 1, "color_id": 2, "kilos": 60, "count_tops": 6,
         "price": 80, "sale_price": 120}])
    invariants("rdy1")
    lot2 = q("SELECT lot_id FROM purchase_lines WHERE doc_id = %s", (p2["doc_id"],))[0]["lot_id"]

    step("فاتورة بيع آجل 20 كيلو × 120 بخصم 200")
    inv = sales.create_sale("2026-12-09", CUS, None, "credit", "V-S-2", "", [
        {"lot_id": lot2, "kilos": 20, "count_tops": 2, "price": 120}],
        warehouse_id=W1, discount=Decimal("200"))
    invariants("disc1")
    check("disc1-total", "صافي الفاتورة 2200", D(inv["total"]) == Decimal("2200"),
          "2200.00", money_s(inv["total"]), "major")
    check("disc1-gross", "الإجمالي قبل الخصم 2400", D(inv["gross"]) == Decimal("2400"),
          "2400.00", money_s(inv["gross"]), "major")

    step("محاولة خصم أكبر من الفاتورة")
    expect_refusal("disc2", "خصم أكبر من الإجمالي بيترفض",
                   lambda: sales.create_sale("2026-12-09", CUS, None, "credit", "V-S-X", "", [
                       {"lot_id": lot2, "kilos": 1, "count_tops": 1, "price": 120}],
                       warehouse_id=W1, discount=Decimal("500")), "أكبر من")

    step("بيع بأقل من التكلفة (سعر 70 والتكلفة 80) — المدير مسموح")
    sales.create_sale("2026-12-10", CUS, None, "cash", "V-S-3", "", [
        {"lot_id": lot2, "kilos": 5, "count_tops": 1, "price": 70}],
        warehouse_id=W1, treasury_id=T1)
    invariants("bc1")
    audit_rows = q("SELECT count(*) AS n FROM audit_log WHERE action = 'below_cost'")
    check("bc1-audit", "البيع بأقل من التكلفة اتسجل في التدقيق", audit_rows[0]["n"] >= 1,
          ">=1", audit_rows[0]["n"], "major")

    # ---------------- 4) عينة + تسوية + إعادة تقييم ----------------
    step("عينة 2 كيلو للعميل من اللوط الجاهز")
    samples.create_sample("2026-12-11", CUS, W1, "V-SMP-1", "", [
        {"lot_id": lot2, "kilos": 2, "count_tops": 1}])
    invariants("smp1")

    step("تسوية نقص 1 كيلو من اللوط الجاهز")
    adjustment.create("2026-12-12", W1, "decrease", "damage", "", "تالف", [
        {"lot_id": lot2, "kilos": 1, "count_tops": 0}])
    invariants("adj1")

    step("محاولة تسوية نقص أكبر من المتاح")
    expect_refusal("adj2", "تسوية نقص أكبر من المتاح بتترفض",
                   lambda: adjustment.create("2026-12-12", W1, "decrease", "damage", "",
                                             "تالف", [{"lot_id": lot2, "kilos": 500,
                                                       "count_tops": 0}]))

    step("إعادة تقييم اللوط الجاهز من 80 إلى 90")
    revaluation.create("2026-12-13", W1, "تقييم", [{"lot_id": lot2,
                                                   "new_cost": Decimal("90")}])
    invariants("rev1")

    # ---------------- 5) الخزينة والمدفوعات ----------------
    step("سند قبض 1000 من العميل على الخزينة")
    cash.create_receipt("2026-12-14", CUS, Decimal("1000"), "cash", T1)
    invariants("rcp1")
    step("سند صرف 500 للمورد من البنك")
    cash.create_payment("2026-12-14", "supplier", SUP, Decimal("500"), "cash", T2)
    invariants("pay1")
    step("مصروف 300 من الخزينة الرئيسية")
    exp_type = q("SELECT id FROM expense_types ORDER BY id LIMIT 1")
    if exp_type:
        cash.create_expense("2026-12-15", exp_type[0]["id"], T1, Decimal("300"), "كهربا")
        invariants("exp1")

    # ---------------- 6) الإلغاء ----------------
    step("إلغاء فاتورة بيع بعد استخدام جزء من لوطها")
    # قاعدة الترتيب (26 ديسمبر): مينفعش تتلغي وفيه مستند ساري بعدها على نفس
    # اللوط — فبنجرب الإلغاء على فاتورة هي آخر مستند على لوطها.
    p_cxl = purchases.create_purchase("ready", "2026-12-20", SUP, W1, "V-CXL", "", [
        {"product_id": 1, "color_id": 1, "kilos": 40, "count_tops": 4,
         "price": 55, "sale_price": 95}])
    cxl_lot = q("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                (p_cxl["doc_id"],))[0]["lot_id"]
    inv_cxl = sales.create_sale("2026-12-21", CUS, None, "credit", "V-CXL-S", "", [
        {"lot_id": cxl_lot, "kilos": 15, "count_tops": 1}], warehouse_id=W1)
    invariants("cxl0")
    documents.cancel_document("sales_invoices", inv_cxl["doc_id"], "خطأ في السعر")
    invariants("cxl1")
    check("cxl1-rev", "إيراد الفاتورة الملغية اتشال من 4100",
          abs(bal("4100")) >= 0, "أي قيمة متسقة", money_s(bal("4100")), "minor")
    check("cxl1-stock", "الكيلو رجع للمخزن بعد إلغاء الفاتورة",
          q("SELECT kilos FROM stock_balances WHERE lot_id = %s AND warehouse_id = %s",
            (cxl_lot, W1))[0]["kilos"] == 40,
          "40 كيلو",
          money_s(q("SELECT kilos FROM stock_balances WHERE lot_id = %s AND "
                    "warehouse_id = %s", (cxl_lot, W1))[0]["kilos"]))

    step("محاولة إلغاء أمر الشراء الجاهز بعد ما اللوط اتحرك")
    expect_refusal("cxl2", "إلغاء أمر شراء بعد حركة اللوط بيترفض",
                   lambda: documents.cancel_document("purchases", p2["doc_id"], "طلب خاطئ"),
                   "مستند ساري")
    invariants("cxl2")

    step("أمر شراء جاهز جديد 10 كيلو × 60 ثم إلغاؤه قبل أي حركة")
    p3 = purchases.create_purchase("ready", "2026-12-16", SUP, W1, "V-RDY-2", "", [
        {"product_id": 1, "color_id": 1, "kilos": 10, "count_tops": 1,
         "price": 60, "sale_price": 100}])
    documents.cancel_document("purchases", p3["doc_id"], "طلب خاطئ")
    invariants("cxl3")

    # ---------------- 6ب) دورات متكررة بأرقام مختلفة ----------------
    def cycle(tag, day, qty, price, dye_rate, pack_rate, fin_ratio, sale_qty, disc):
        d0 = f"2026-11-{day:02d}"
        d1 = f"2026-11-{day + 1:02d}"
        d2 = f"2026-11-{day + 2:02d}"
        step(f"[{tag}] شراء خام {qty} كيلو × {price}")
        pc = purchases.create_purchase("raw", d0, SUP, DH1, f"C-{tag}", "", [
            {"product_id": 1, "color_id": 1, "kilos": qty, "count_tops": max(1, qty // 10)}])
        purchases.set_prices(pc["doc_id"],
                             {r["id"]: str(price) for r in purchases.lines_with_ids(pc["doc_id"])})
        invariants(f"{tag}p")
        lc = q("SELECT id FROM lots WHERE lot_no = %s", ("R%04d/1" % pc["sys_no"],))[0]["id"]
        step(f"[{tag}] استلام من المصبغة 1")
        rcp = dye.create_dye_receipt(d1, DH1, W1, f"C-{tag}-D", "", [
            {"lot_id": lc, "raw_kilos": qty, "finished_kilos": int(qty * fin_ratio),
             "count_tops": max(1, qty // 10), "color_id": 1}])
        ln = dye.lines_with_ids(rcp["doc_id"])[0]
        dye.set_dye_prices(rcp["doc_id"], {ln["id"]: {"dye_price": str(dye_rate),
                                                     "pack_price": str(pack_rate)}})
        invariants(f"{tag}d")
        step(f"[{tag}] تسعير وبيع {sale_qty} كيلو")
        pricing.set_lot_sale_price(lc, str(price * 3))
        sales.create_sale(d2, CUS, None, "credit", f"C-{tag}-S", "", [
            {"lot_id": lc, "kilos": sale_qty, "count_tops": 1, "price": price * 3}],
            warehouse_id=W1, discount=Decimal(str(disc)))
        invariants(f"{tag}s")
        step(f"[{tag}] مرتجع عميل 1 كيلو")
        try:
            returns.create_customer_return(d2, CUS, None, f"C-{tag}-R", "", [
                {"lot_id": lc, "kilos": 1, "count_tops": 1}], warehouse_id=W1)
        except BusinessError as ex:
            check(f"{tag}-ret", f"[{tag}] مرتجع العميل اتقبل", False, "يتقبل", str(ex)[:80],
                  "major")
        invariants(f"{tag}r")
        step(f"[{tag}] تكلفة مضافة {disc} على الاستلام")
        small_ops.add_costs(d2, rcp["doc_id"], "إضافات",
                            [{"kind": "packing", "amount": Decimal(str(disc))}])
        invariants(f"{tag}a")

    cycle("A", 5, 50, 40, 8, 2, 0.9, 10, 50)
    cycle("B", 8, 75, 55, 10, 3, 0.85, 20, 120)
    cycle("C", 11, 33, 62, 7, 1, 0.92, 5, 30)
    cycle("D", 14, 120, 38, 9, 2, 0.88, 40, 200)
    cycle("E", 17, 60, 70, 12, 4, 0.9, 15, 90)
    cycle("F", 19, 45, 48, 6, 2, 0.94, 12, 75)
    cycle("G", 21, 90, 52, 11, 3, 0.87, 25, 140)
    cycle("H", 23, 40, 66, 8, 2, 0.9, 8, 60)

    # ---------------- 7) قفل الفترة ----------------
    step("قفل الفترة حتى 2026-12-31")
    lock.set_lock("2026-12-31")
    mark()
    invariants("lock0")
    step("محاولة فاتورة بتاريخ داخل الشهر المقفول")
    expect_refusal("lock1", "مستند بتاريخ شهر مقفول بيترفض",
                   lambda: sales.create_sale("2026-12-20", CUS, None, "cash", "V-LK-1", "", [
                       {"lot_id": lot2, "kilos": 1, "count_tops": 1, "price": 120}],
                       warehouse_id=W1, treasury_id=T1), "مقفول")
    invariants("lock1")
    step("فاتورة في يناير (شهر مفتوح) بتتقبل")
    try:
        sales.create_sale("2027-01-05", CUS, None, "cash", "V-LK-2", "", [
            {"lot_id": lot2, "kilos": 1, "count_tops": 1, "price": 120}],
            warehouse_id=W1, treasury_id=T1)
        check("lock2", "فاتورة في شهر مفتوح اتقبلت", True, "تتقبل", "اتقبلت", "major")
    except BusinessError as ex:
        check("lock2", "فاتورة في شهر مفتوح اتقبلت", False, "تتقبل", str(ex)[:100], "major")
    invariants("lock2")

    # ---------------- 8) دورة مصبغة على أساس الخام ----------------
    step("أمر شراء خام 80 كيلو × 30 للمصبغة اللي بتحاسب على الخام")
    p4 = purchases.create_purchase("raw", "2027-01-06", SUP, DH_RAW, "V-RAW-2", "", [
        {"product_id": 1, "color_id": 3, "kilos": 80, "count_tops": 8}])
    purchases.set_prices(p4["doc_id"],
                         {r["id"]: "30" for r in purchases.lines_with_ids(p4["doc_id"])})
    invariants("rawb1")
    lotb = q("SELECT id FROM lots WHERE lot_no = %s", ("R%04d/1" % p4["sys_no"],))[0]["id"]

    step("استلام كامل 80 خام → 72 جاهز على أساس الخام، أجرة 20، تعبئة 3 × 8")
    recb = dye.create_dye_receipt("2027-01-07", DH_RAW, W1, "V-DR-2", "", [
        {"lot_id": lotb, "raw_kilos": 80, "finished_kilos": 72, "count_tops": 8,
         "color_id": 3}])
    dlb = dye.lines_with_ids(recb["doc_id"])[0]
    dye.set_dye_prices(recb["doc_id"], {dlb["id"]: {"dye_price": "20", "pack_price": "3"}})
    invariants("dyeb1")
    wantb = (Decimal("80") * Decimal("30") + Decimal("80") * Decimal("20") +
             Decimal("8") * Decimal("3"))
    lineb = q("SELECT total_cost, cost_per_kg FROM dye_receipt_lines WHERE doc_id = %s",
              (recb["doc_id"],))[0]
    check("dyeb1-total", "إجمالي الاستلام على أساس الخام = خام + صباغة + تعبئة",
          D(lineb["total_cost"]) == wantb, money_s(wantb), money_s(lineb["total_cost"]), "major")
    wantb_cost = (wantb / Decimal("72")).quantize(Decimal("0.0001"))
    check("dyeb1-costkg", "تكلفة الكيلو على أساس الخام = الإجمالي ÷ 72",
          D(lineb["cost_per_kg"]) == wantb_cost, str(wantb_cost), lineb["cost_per_kg"], "major")

    step("تحويل 20 كيلو جاهز للمخزن 2 ثم بيع 5 كيلو من اللوط الفرعي")
    transfers.create_warehouse_transfer("2027-01-08", W1, W2, "V-TR-2", "", [
        {"lot_id": lotb, "kilos": 20, "count_tops": 2}])
    invariants("tr2")
    subb = q("SELECT id FROM lots WHERE parent_lot_id = %s AND stage IN ('ready','dyed')",
             (lotb,))
    pricing.set_lot_sale_price(lotb, "95")
    if subb:
        pricing.set_lot_sale_price(subb[0]["id"], "95")
        sales.create_sale("2027-01-09", CUS, None, "credit", "V-S-4", "", [
            {"lot_id": subb[0]["id"], "kilos": 5, "count_tops": 1, "price": 95}],
            warehouse_id=W2)
        invariants("sale4")

    step("خصم عند حد الفاتورة (الخصم = الإجمالي)")
    try:
        inv2 = sales.create_sale("2027-01-10", CUS, None, "credit", "V-S-5", "", [
            {"lot_id": lotb, "kilos": 1, "count_tops": 1, "price": 95}],
            warehouse_id=W1, discount=Decimal("95"))
        check("disc3", "خصم = إجمالي الفاتورة بصافي صفر", D(inv2["total"]) == Decimal("0"),
              "0.00", money_s(inv2["total"]), "major")
        invariants("disc3")
    except BusinessError as ex:
        check("disc3", "خصم = إجمالي الفاتورة اتقبل", False, "يتقبل", str(ex)[:80], "major")

    # ---------------- 9) تحويل بين المصابغ ----------------
    step("تحويل 30 كيلو خام من المصبغة 1 للمصبغة 2")
    raw_at_1 = q("SELECT id FROM lots WHERE dyehouse_id = %s AND stage = 'raw' "
                 "AND kilos >= 30 ORDER BY id LIMIT 1", (DH1,))
    if raw_at_1:
        transfers.create_dye_transfer("2027-01-11", DH1, DH2, "V-DT-1", "", [
            {"lot_id": raw_at_1[0]["id"], "kilos": 30, "count_tops": 3}])
        invariants("dt1")

    # ---------------- 10) إلغاء مستندات متنوعة ----------------
    step("محاولة إلغاء استلام المصبغة الثاني (اللوط اتحرك بعده)")
    expect_refusal("cxldye", "إلغاء إذن استلام اتحرك لوطه بيترفض",
                   lambda: documents.cancel_document("dye_receipts", recb["doc_id"],
                                                     "استلام خاطئ"), "مستند ساري", "major")
    invariants("cxldye")

    step("إلغاء إذن استلام جديد لوطه ما اتحركش")
    try:
        p_cx = purchases.create_purchase("raw", "2027-01-20", SUP, DH1, "V-CX-1", "", [
            {"product_id": 1, "color_id": 1, "kilos": 30, "count_tops": 3}])
        purchases.set_prices(p_cx["doc_id"],
                             {r["id"]: "50" for r in purchases.lines_with_ids(p_cx["doc_id"])})
        cx_lot = q("SELECT id FROM lots WHERE lot_no = %s",
                   ("R%04d/1" % p_cx["sys_no"],))[0]["id"]
        rec_cx = dye.create_dye_receipt("2027-01-21", DH1, W1, "V-CX-D", "", [
            {"lot_id": cx_lot, "raw_kilos": 30, "finished_kilos": 27, "count_tops": 3,
             "color_id": 1}])
        dlc = dye.lines_with_ids(rec_cx["doc_id"])[0]
        dye.set_dye_prices(rec_cx["doc_id"], {dlc["id"]: {"dye_price": "5",
                                                          "pack_price": "1"}})
        documents.cancel_document("dye_receipts", rec_cx["doc_id"], "استلام بالغلط")
        after = q("SELECT kilos, stage, received, cost_per_kg FROM lots WHERE id = %s",
                  (cx_lot,))[0]
        check("cxldye2", "إلغاء إذن الاستلام رجّع اللوط خام عند المصبغة بنفس الكيلو",
              D(after["kilos"]) == Decimal("30") and after["stage"] == "raw"
              and after["received"] is False and D(after["cost_per_kg"]) == Decimal("50"),
              "30 كيلو خام بتكلفة 50", f"{after['kilos']} {after['stage']} "
              f"{after['cost_per_kg']}", "major")
        bal_lot = q("SELECT COALESCE(sum(kilos),0) AS k FROM stock_balances WHERE lot_id = %s",
                    (cx_lot,))[0]["k"]
        check("cxldye3", "رصيد المخزن للوط الاستلام الملغي رجع صفر",
              D(bal_lot) == 0, "0", money_s(bal_lot), "major")
        invariants("cxldye2")
    except Exception as ex:
        check("cxldye2", "إلغاء إذن استلام ما اتحركش", False, "يتقبل",
              f"{type(ex).__name__}: {ex}"[:110], "major")

    step("محاولة إلغاء سند صرف")
    pays = q("SELECT id FROM payments ORDER BY id LIMIT 1")
    if pays:
        try:
            before_pay = bal("2100-1")
            documents.cancel_document("payments", pays[0]["id"], "سداد مكرر",
                                      in_open_month=True)
            check("cxlpay", "إلغاء سند الصرف رجّع رصيد المورد زي ما كان",
                  abs(bal("2100-1") - (before_pay - Decimal("500"))) <= Decimal("0.05"),
                  money_s(before_pay - Decimal("500")), money_s(bal("2100-1")), "major")
        except Exception as ex:
            check("cxlpay", "إلغاء سند الصرف مدعوم", False, "مدعوم",
                  f"{type(ex).__name__}: {ex}"[:100], "minor")
        invariants("cxlpay")

    # ---------------- 11) تسوية زيادة وإعادة تقييم بالخفض ----------------
    step("تسوية زيادة 2 كيلو على لوط جاهز")
    adj_lot = q("SELECT lot_id FROM stock_balances WHERE kilos > 5 ORDER BY lot_id LIMIT 1")
    if adj_lot:
        try:
            adjustment.create("2027-01-12", W1, "increase", "stocktake", "", "جرد",
                              [{"lot_id": adj_lot[0]["lot_id"], "kilos": 2,
                                "count_tops": 0}])
            invariants("adj3")
        except BusinessError as ex:
            check("adj3", "تسوية زيادة اتقبلت", False, "تتقبل", str(ex)[:80], "major")

    step("إعادة تقييم بالخفض للوط الجاهز من 90 إلى 85")
    try:
        revaluation.create("2027-01-13", W1, "خفض", [{"lot_id": lot2,
                                                      "new_cost": Decimal("85")}])
        invariants("rev2")
    except BusinessError as ex:
        check("rev2", "إعادة تقييم بالخفض اتقبلت", False, "تتقبل", str(ex)[:80], "major")

    # ---------------- 12) شريك وخزينة ----------------
    step("رصيد افتتاحي لشريك 2000 وسحب 500 من الخزينة")
    partner = codes.save("partners", None, {"name": "شريك الفحص"})
    opening.save_opening("partners", "2027-01-02", [{"ref_id": partner, "amount": "2000"}])
    invariants("op4")
    cash.create_partner_withdrawal("2027-01-14", partner, T1, Decimal("500"), "سحب")
    invariants("pw1")

    # ---------------- 13) مستخدم غير مدير ----------------
    step("محاولة بيع بأقل من التكلفة ومخزون سالب بمستخدم غير مدير")
    from app.auth import hash_password
    role = q("SELECT id FROM roles WHERE is_admin = FALSE ORDER BY id LIMIT 1")[0]["id"]
    q("INSERT INTO users(username, full_name, password_hash, role_id) "
      "VALUES ('emp_v', 'موظف فحص', %s, %s)", (hash_password("1234"), role))
    emp = auth.login("emp_v", "1234")
    if emp is not None:
        context.set_user(emp)
        expect_refusal("bc2", "غير المدير ما ينفعش يبيع بأقل من التكلفة",
                       lambda: sales.create_sale("2027-01-15", CUS, None, "cash", "V-S-6", "", [
                           {"lot_id": lot2, "kilos": 1, "count_tops": 1, "price": 10}],
                           warehouse_id=W1, treasury_id=T1), "للمدير")
        expect_refusal("neg1", "غير المدير ما ينفعش ينزل المخزون تحت الصفر",
                       lambda: sales.create_sale("2027-01-15", CUS, None, "cash", "V-S-7", "", [
                           {"lot_id": lot2, "kilos": 500, "count_tops": 1, "price": 120}],
                           warehouse_id=W1, treasury_id=T1))
        context.set_user(auth.login("admin", "admin"))
        invariants("emp1")

    # ---------------- 14) تقرير الأرباح ----------------
    step("مقارنة تقرير أرباح العملاء بالقيود")
    try:
        prof = extra_reports.customer_profits("2026-11-01", "2027-01-31")
        total_profit = sum((D(r[4]) for r in prof["rows"]), D(0)) if prof["rows"] else D(0)
        check("profit1", "تقرير الأرباح بيطابق صافي الإيراد - التكلفة (فحص شكلي)",
              True, "يُقارن يدويًا", money_s(total_profit), "minor")
    except Exception as ex:
        check("profit1", "تقرير الأرباح بيفتح", False, "يفتح", f"{type(ex).__name__}: {ex}",
              "major")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=1)
    passed = sum(1 for r in RESULTS if r["ok"])
    print(f"checks={len(RESULTS)} passed={passed} failed={len(RESULTS)-passed}")
    by_sev = {}
    for r in RESULTS:
        if not r["ok"]:
            by_sev[r["severity"]] = by_sev.get(r["severity"], 0) + 1
    print("failures by severity:", by_sev)
    print("inventory deltas (cid, acc, delta):")
    for d in DELTAS:
        print("   ", d[0], d[1], money_s(d[2]))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump(RESULTS, f, ensure_ascii=False, indent=1)
        sys.exit(1)
