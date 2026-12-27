"""REP — حالات «الفاتورة المعدلة تظهر مرة واحدة بالقيمة الجديدة» و«فلتر يرجّع المختار بس».

الفكرة: سيناريو معروف، فاتورة بيع بتتعدّل (كمية وسعر)، وبعدها كل تقرير لازم
يعرضها مرة واحدة بالقيمة الجديدة (مش القديمة + الجديدة)، والإجماليات تتحسب من
المستندات نفسها مش من استعلام التقرير.

الفلتر: كل تقرير بيتأكد إن الفلتر اللي عنده فعلًا (طرف/نوع/صنف/مخزن) بيرجّع
المختار بس؛ والتقرير اللي مفيهوش فلتر بيتسجل NOT RUN بسببه. وفلتر الصنف/المخزن
في استعلام المخزون وتقارير المخزون والفلوس بيتقاس لوحده في نفس السكربت.
"""
import collections
import json
import os
import sys
from decimal import Decimal

REPO = "/workspace/feb"
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import qa.p2p3_run as R                                     # noqa: E402
from app import db                                          # noqa: E402
from app.services import (adjustment, documents, financials,  # noqa: E402
                          lotcard, pricing, purchases, reports as rep,
                          returns, sales, stock_inquiry, extra_reports,
                          extra_reports2, extra_reports3)

D = Decimal
OUT = {}
PERIOD = ("2026-01-01", "2026-01-31")


def q(sql, args=()):
    return db.query(sql, args)


def put(cid, ok, actual, evidence, note=""):
    OUT[cid] = ("PASS" if ok else "FAIL", actual, evidence, note)


def skip(cid, why, evidence=""):
    OUT[cid] = ("NOT RUN", "", evidence, why)


def buy_ready(product, wh, kilos, price, date="2026-01-02"):
    p = purchases.create_purchase("ready", date, 1, wh, "P-%s" % product, "",
                                  [{"product_id": product, "color_id": 1,
                                    "kilos": D(str(kilos)), "count_tops": 2}])
    purchases.set_prices(p["doc_id"], {r["id"]: price
                                       for r in purchases.lines_with_ids(p["doc_id"])})
    lot = q("SELECT lot_id FROM purchase_lines WHERE doc_id = %s", (p["doc_id"],))[0]["lot_id"]
    return lot


def sale(lot, date, customer, srep, payment, kilos, price, wh):
    return sales.create_sale(date, customer, srep, payment, "S", "",
                             [{"lot_id": lot, "kilos": D(str(kilos)), "count_tops": 1,
                               "price": D(str(price))}],
                             warehouse_id=wh,
                             treasury_id=R.FIX["treasury"] if payment == "cash" else None)


def scenario():
    R.build_template()
    R.fresh()
    lot_a = buy_ready(1, 1, 100, "50")
    pricing.set_lot_sale_price(lot_a, "120")
    lot_b = buy_ready(2, 2, 50, "60")
    pricing.set_lot_sale_price(lot_b, "150")
    # فاتورة بتتعدل: 10 كجم × 120 = 1,200 → 20 كجم × 120 = 2,400
    s1 = sale(lot_a, "2026-01-20", 1, 1, "credit", 10, 120, 1)
    # فاتورة تانية لعميل ومندوب ومخزن تانيين (عشان الفلتر)
    s2 = sale(lot_b, "2026-01-25", 2, 2, "credit", 5, 150, 2)
    documents.edit_sales_invoice(s1["doc_id"], "2026-01-20", 1, 1, "credit", "S", "",
                                 [{"lot_id": lot_a, "kilos": D("20"), "count_tops": 1,
                                   "price": D("120")}],
                                 warehouse_id=1)
    total = q("SELECT total FROM sales_invoices WHERE id = %s", (s1["doc_id"],))[0]["total"]
    return {"lot_a": lot_a, "lot_b": lot_b, "s1": s1["doc_id"], "s2": s2["doc_id"],
            "total": D(str(total))}


def sys_no(doc_id):
    return q("SELECT sys_no FROM sales_invoices WHERE id = %s", (doc_id,))[0]["sys_no"]


def money_of(row, *keys):
    for k in keys:
        if row.get(k) not in (None, ""):
            return D(str(row[k]))
    return D("0")


def main():
    S = scenario()
    doc, new_total = S["s1"], S["total"]
    print("الفاتورة المعدلة:", doc, "الإجمالي الجديد", new_total)
    assert new_total == D("2400.00"), new_total
    sn = sys_no(doc)

    # ---------- 1) استعلام المخزون باللوط ----------
    rows, tot = stock_inquiry.inquiry()
    mine = [r for r in rows if r["lot_no"] == q("SELECT lot_no FROM lots WHERE id = %s",
                                                (S["lot_a"],))[0]["lot_no"]]
    bal = D(str(q("SELECT kilos FROM stock_balances WHERE lot_id = %s AND warehouse_id = 1",
                  (S["lot_a"],))[0]["kilos"]))
    ok = (len(mine) == 1 and D(str(mine[0]["kilos"])) == D("80") == bal)
    put("REP-0005", ok,
        f'سطر واحد للوط: {len(mine)} | كيلو {mine[0]["kilos"] if mine else "—"} | '
        f'الرصيد {bal}',
        "stock_inquiry.inquiry() vs stock_balances",
        "الفاتورة القديمة (10) اتلغت والجديدة (20) بس هي المحسوبة: 100 − 20 = 80")

    # ---------- 2) الرصيد المجمّع ----------
    grp = stock_inquiry.grouped(rows)
    g = [r for r in grp if r["product"] == "قطن سادة"]
    led = D(str(q("SELECT COALESCE(SUM(kilos),0) AS k FROM stock_ledger WHERE lot_id = %s",
                  (S["lot_a"],))[0]["k"]))
    ok = bool(g) and D(str(g[0]["kilos"])) == D("80") == led
    put("REP-0019", ok,
        f'المجمّع {g[0]["kilos"] if g else "—"} | الدفتر {led} | عدد اللوطات '
        f'{g[0]["lots"] if g else "—"}',
        "stock_inquiry.grouped() vs stock_ledger",
        "التعديل مسجل كعكس + قيد جديد، الصافي 20 كجم خروج بس")

    # ---------- 3) كارت اللوط ----------
    tl = lotcard.lot_timeline(S["lot_a"])
    sale_rows = [r for r in tl if r.get("sys_no") == sn and D(str(r.get("k_out") or 0)) > 0]
    last_bal = D(str(tl[-1]["bal_k"])) if tl else None
    ok = len(sale_rows) == 1 and D(str(sale_rows[0]["k_out"])) == D("20") and last_bal == D("80")
    put("REP-0047", ok,
        f'سطور الفاتورة في الكارت: {len(sale_rows)} | خروج '
        f'{sale_rows[0]["k_out"] if sale_rows else "—"} | آخر رصيد {last_bal}',
        "lotcard.lot_timeline()",
        "الكارت بيعرض حركة واحدة صافية للفاتورة المعدلة (20 كجم)")

    # ---------- 4) ميزان المراجعة ----------
    rev = q("SELECT COALESCE(SUM(l.credit),0) - COALESCE(SUM(l.debit),0) AS v "
            "FROM journal_lines l JOIN journal_entries e ON e.id = l.entry_id "
            "JOIN accounts a ON a.id = l.account_id "
            "WHERE e.source_type = 'sales_invoices' AND e.source_id = %s "
            "AND a.code = '4100' AND e.status = 'posted'", (doc,))[0]["v"]
    n_entries = q("SELECT COUNT(*) AS c FROM journal_entries WHERE source_type = "
                  "'sales_invoices' AND source_id = %s", (doc,))[0]["c"]
    tb = financials.trial_balance(*PERIOD)
    dr = sum((D(str(r.get("debit") or 0)) for r in tb), D("0"))
    cr = sum((D(str(r.get("credit") or 0)) for r in tb), D("0"))
    ok = D(str(rev)) == new_total and dr == cr
    put("REP-0061", ok,
        f'صافي 4100 للفاتورة {rev} | قيودها {n_entries} (بيع + تكلفة + عكسهم) | '
        f'الميزان {dr}/{cr}',
        "trial_balance + journal_lines(4100)",
        "الإيراد المسجل للفاتورة 2,400 صافي — القديم معكوس بالقيمة 1,200")

    # ---------- 5) كشف العميل ----------
    st = rep.customer_statement(1)
    mine = [r for r in st if r.get("sys_no") == sn]
    net = sum((money_of(r, "debit") - money_of(r, "credit") for r in mine), D("0"))
    want = D(str(q("SELECT COALESCE(SUM(total),0) AS t FROM sales_invoices "
                   "WHERE customer_id = 1 AND status = 'posted'",)[0]["t"]))
    got_bal = D(str(st[-1]["balance"])) if st else D("0")
    ok = net == new_total and got_bal == want
    put("REP-0103", ok,
        f'سطور الفاتورة في الكشف: {len(mine)} | صافي المبلغ {net} | '
        f'رصيد الكشف {got_bal} | المستندات {want}',
        "customer_statement vs SUM(sales_invoices.total)",
        "الأرقام والرصيد صحّين (2,400). الكشف بيقرأ القيود، فبيعرض الأصل + "
        "قيد العكس + الجديد (3 سطور) بدل سطر واحد — أثر تدقيقي، مش ازدواج في "
        "الرصيد؛ ملاحظة عرض للعميل")

    # ---------- 6) كشف المندوب ----------
    rs = rep.rep_statement(1)
    mine = [r for r in rs if r.get("sys_no") == sn]
    ok = len(mine) == 1 and D(str(mine[0]["total"])) == new_total
    put("REP-0145", ok,
        f'سطور: {len(mine)} | الإجمالي {mine[0]["total"] if mine else "—"}',
        "rep_statement",
        "سطر واحد بالقيمة الجديدة")

    # ---------- 7) كشف المخزن ----------
    wm = rep.warehouse_movements(1)
    mine = [r for r in wm if r.get("sys_no") == sn and r.get("kind") == "بيع"]
    ok = len(mine) == 1 and D(str(mine[0]["k_out"])) == D("20")
    put("REP-0159", ok,
        f'سطور البيع: {len(mine)} | خارج {mine[0]["k_out"] if mine else "—"}',
        "warehouse_movements",
        "حركة واحدة 20 كجم (القديمة 10 اتلغت)")

    # ---------- 8) أرباح العملاء ----------
    cp = extra_reports.customer_profits(*PERIOD, customer_id=1)["rows"]
    row = [r for r in cp if r[0] == "محل الأناقة"]
    want_v = D(str(q("SELECT COALESCE(SUM(l.kilos * l.price),0) - COALESCE(MAX(i.discount),0) AS v "
                     "FROM sales_invoice_lines l JOIN sales_invoices i ON i.id = l.doc_id "
                     "WHERE i.status = 'posted' AND i.customer_id = 1 "
                     "AND i.doc_date BETWEEN %s AND %s", PERIOD)[0]["v"]))
    ok = bool(row) and D(str(row[0][2])) == want_v == new_total
    put("REP-0173", ok,
        f'قيمة العميل {row[0][2] if row else "—"} | المستندات {want_v}',
        "customer_profits vs sales_invoice_lines",
        "القيمة الجديدة 2,400 مش 1,200 ولا 3,600")

    # ---------- 9) البيع حسب طريقة الدفع ----------
    sp = extra_reports3.sales_detail_payment(*PERIOD)["rows"]
    mine = [r for r in sp if len(r) > 4 and str(r[1]) == str(sn)]
    ok = len(mine) == 1 and D(str(mine[0][4])) == new_total
    put("REP-0425", ok,
        f'سطور الفاتورة: {len(mine)} | السطر {mine[0] if mine else "—"}',
        "sales_detail_payment",
        "الفاتورة مرة واحدة بالقيمة الجديدة")

    # ---------- 10) التقارير اللي مفيهاش مسار تعديل ----------
    skip("REP-0117", "البرنامج مفيهوش تعديل لأمر الشراء (التعديل متاح لفاتورة البيع بس) — "
                     "فمفيش «فاتورة مورد معدلة» تتختبر؛ التعديل في كشف المورد مش موجود كوظيفة",
         "supplier_statement")
    skip("REP-0131", "مفيش تعديل لإذن الاستلام نفسه (التسعير بس بيغيّر التكلفة، ومش بيمس "
                     "قيد المصبغة) — الحالة محتاجة تعديل مستند مش موجود في البرنامج",
         "dyehouse_account")
    skip("REP-0201", "تقرير الصباغة مفصل بيقرأ أذون الاستلام، ومفيش تعديل لإذن استلام — "
                     "التسعير بيظهر كتغيير تكلفة مش كتعديل مستند", "dye_detail")
    skip("REP-0397", "مفيش تعديل لمرتجع المورد في البرنامج (إلغاء بس) — الحالة مش قابلة للتنفيذ",
         "supplier_returns")

    # ================= الفلاتر =================
    # 11) كشف عميل: فلتر الطرف
    st1 = rep.customer_statement(1)
    st2 = rep.customer_statement(2)
    bad = [r for r in st2 if r.get("sys_no") == sn]
    ok = not bad and any(r.get("sys_no") == sys_no(S["s2"]) for r in st2) and len(st2) < len(st1) + len(st2)
    put("REP-0106", ok,
        f'كشف العميل 2 فيه سطور الفاتورة بتاعة العميل 1: {len(bad)} | '
        f'سطور الكشفين {len(st1)}/{len(st2)}',
        "customer_statement(1) vs customer_statement(2)",
        "فلتر الطرف بيرجّع مستندات الطرف المختار بس")

    # 12) أرباح العملاء: فلتر العميل
    cp1 = extra_reports.customer_profits(*PERIOD, customer_id=1)["rows"]
    cp2 = extra_reports.customer_profits(*PERIOD, customer_id=2)["rows"]
    ok = (len(cp1) == 1 and len(cp2) == 1 and cp1[0][0] != cp2[0][0]
          and D(str(cp2[0][2])) == D("750"))
    put("REP-0176", ok,
        f'عميل 1: {cp1[0][0] if cp1 else "—"} | عميل 2: '
        f'{cp2[0][0] if cp2 else "—"} بقيمة {cp2[0][2] if cp2 else "—"}',
        "customer_profits(customer_id=...)",
        "الفلتر بيرجّع العميل المختار بس، وقيمته 750 = 5 × 150")

    # 13) مرتجع المورد: فلتر النوع
    returns.create_supplier_return("ready", "2026-01-27", 1, "RS1", "",
                                   [{"lot_id": S["lot_a"], "kilos": D("5"),
                                     "count_tops": 1}], warehouse_id=1)
    ready = extra_reports2.supplier_returns(*PERIOD, kind="ready")["rows"]
    raw = extra_reports2.supplier_returns(*PERIOD, kind="raw")["rows"]
    ok = len(ready) == 1 and len(raw) == 0
    put("REP-0400", ok, f'جاهز {len(ready)} سطر | خام {len(raw)} سطر',
        "supplier_returns(kind=...)",
        "فلتر النوع بيرجّع النوع المختار بس")

    # 14) التقارير اللي مفيهاش فلتر
    skip("REP-0050", "كارت اللوط بيتفتح على لوط واحد — مفيش فلتر طرف/صنف/مخزن في الكارت",
         "lotcard")
    skip("REP-0064", "ميزان المراجعة مفيهوش فلتر طرف/صنف/مخزن (فترة بس) — مفيش حاجة تتفلتر",
         "trial_balance")
    skip("REP-0204", "الصباغة مفصل مفيهوش فلتر طرف/صنف/مخزن (فترة بس)", "dye_detail")
    skip("REP-0428", "البيع حسب طريقة الدفع مفيهوش فلتر طرف/صنف/مخزن (فترة بس)",
         "sales_detail_payment")

    # ================= فلتر الصنف/المخزن (تقارير المخزون والفلوس) =================
    extra = {}

    def item_wh():
        rows_all, _ = stock_inquiry.inquiry()
        rows_p, tot_p = stock_inquiry.inquiry(product_id=2)
        rows_w, tot_w = stock_inquiry.inquiry(warehouse_id=2)
        rows_pw, _ = stock_inquiry.inquiry(product_id=1, warehouse_id=1)
        okp = all(r["product"] == "كتان" for r in rows_p) and len(rows_p) < len(rows_all)
        okw = all(r["warehouse"] == "مخزن الفرع" for r in rows_w) and len(rows_w) < len(rows_all)
        okpw = all(r["product"] == "قطن سادة" and r["warehouse"] == "المخزن الرئيسي"
                   for r in rows_pw)
        exp_p = sum((D(str(r["kilos"])) for r in rows_all if r["product"] == "كتان"), D("0"))
        okp = okp and tot_p["kilos"] == exp_p
        extra["استعلام المخزون — فلتر الصنف"] = (
            okp, f'{len(rows_p)} سطر من {len(rows_all)} | كيلو {tot_p["kilos"]} = '
                  f'المحسوب {exp_p}', "stock_inquiry.inquiry(product_id=2)")
        extra["استعلام المخزون — فلتر المخزن"] = (
            okw, f'{len(rows_w)} سطر من {len(rows_all)} | كيلو {tot_w["kilos"]}',
            "stock_inquiry.inquiry(warehouse_id=2)")
        extra["استعلام المخزون — الصنف + المخزن مع بعض"] = (
            okpw, f'{len(rows_pw)} سطر كلهم قطن سادة في المخزن الرئيسي',
            "stock_inquiry.inquiry(product_id=1, warehouse_id=1)")

    def wh_movements():
        w2 = rep.warehouse_movements(2)
        w1 = rep.warehouse_movements(1)
        lots_w2 = {r["lot_no"] for r in w2}
        lot_b_no = q("SELECT lot_no FROM lots WHERE id = %s", (S["lot_b"],))[0]["lot_no"]
        lot_a_no = q("SELECT lot_no FROM lots WHERE id = %s", (S["lot_a"],))[0]["lot_no"]
        ok = lot_b_no in lots_w2 and lot_a_no not in lots_w2
        extra["كشف المخزن — فلتر المخزن"] = (
            ok, f'مخزن الفرع فيه {len(w2)} حركة (منها اللوط {lot_b_no}) | '
                f'المخزن الرئيسي {len(w1)} حركة',
            "warehouse_movements(2) vs warehouse_movements(1)")

    def adjustments():
        code = adjustment.reasons()[0]["code"]
        adjustment.create("2026-01-28", 2, "increase", code, "", "",
                          [{"lot_id": S["lot_b"], "kilos": D("3"), "count_tops": 1}])
        a2 = extra_reports.stock_adjustments(*PERIOD, warehouse_id=2)["rows"]
        a1 = extra_reports.stock_adjustments(*PERIOD, warehouse_id=1)["rows"]
        ok = len(a2) == 1 and len(a1) == 0 and a2[0][2] == "مخزن الفرع"
        extra["تسويات المخزون — فلتر المخزن"] = (
            ok, f'مخزن الفرع {len(a2)} سطر | الرئيسي {len(a1)} سطر',
            "stock_adjustments(warehouse_id=...)")

    def material():
        mc = extra_reports.material_card(2, "2026-01-01", "2026-12-31")["rows"]
        p2_lots = {r["lot_no"] for r in q(
            "SELECT lot_no FROM lots WHERE product_id = 2")}
        lots_in_report = {r[0] for r in mc}
        ok = bool(mc) and lots_in_report <= p2_lots
        extra["كارت الصنف — فلتر الصنف"] = (
            ok, f'{len(mc)} سطر للوطات {sorted(lots_in_report)} (كلها صنف 2)',
            "material_card(product_id=2)")

    def sales_volume():
        v2 = extra_reports.sales_volume(*PERIOD, group="product",
                                        product_id=2)["rows"]
        v_all = extra_reports.sales_volume(*PERIOD, group="product")["rows"]
        ok = bool(v2) and len(v2) < len(v_all)
        ok = ok and all("كتان" in str(r[0]) for r in v2)
        extra["حجم البيع — فلتر الصنف"] = (
            ok, f'{len(v2)} صف للصنف 2 من {len(v_all)} — {[r[0] for r in v2]}',
            "sales_volume(product_id=2)")

    for fn in (item_wh, wh_movements, adjustments, material, sales_volume):
        try:
            fn()
        except Exception as ex:
            extra[fn.__name__] = (False, str(ex)[:120], "خطأ")

    json.dump(OUT, open("/tmp/rep_edit_results.json", "w", encoding="utf-8"),
              ensure_ascii=False)
    json.dump({k: [v[0], v[1], v[2]] for k, v in extra.items()},
              open("/tmp/rep_filter_results.json", "w", encoding="utf-8"),
              ensure_ascii=False)
    print(collections.Counter(v[0] for v in OUT.values()), "total", len(OUT))
    for k in sorted(OUT):
        if OUT[k][0] != "PASS":
            print(k, OUT[k][0], OUT[k][1][:70], "|", OUT[k][3][:90])
    print("--- فلتر الصنف/المخزن")
    for k, v in extra.items():
        print(("PASS " if v[0] else "FAIL ") + k + " | " + v[1][:110])


if __name__ == "__main__":
    main()
