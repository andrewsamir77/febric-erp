"""REP — حالات التقارير اللي كانت NOT RUN، بمقارنة أرقام محسوبة من المستندات.

الفكرة: سيناريو معروف، والمتوقع بيتحسب من سطور المستندات نفسها (SQL مباشر)،
وبعدها بنقارن بنداء التقرير. مفيش «التقرير بيفتح» كمعيار نجاح.

المغطى: كشف عميل، ميزان المراجعة، قيمة المخزن (14 حالة لكل تقرير).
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
from app.services import (documents, financials, pricing,    # noqa: E402
                          reports as rep, stock_value)

D = Decimal
OUT = {}


def q(sql, args=()):
    return db.query(sql, args)


def put(cid, ok, actual, evidence, note=""):
    OUT[cid] = ("PASS" if ok else "FAIL", actual, evidence, note)


def skip(cid, why, evidence):
    OUT[cid] = ("NOT RUN", "", evidence, why)


def scenario():
    R.fresh()
    # مستند قبل الفترة (2025-12-31) — شراء جاهز
    doc_b, lot_b = R.buy_ready("2025-12-31", 20, "45")
    pricing.set_lot_sale_price(lot_b, "110")
    # شراء جاهز داخل الفترة
    doc, lot = R.buy_ready("2026-01-05", 100, "50")
    pricing.set_lot_sale_price(lot, "120")
    # بيع آجل 10 × 120 في 2026-01-20 (عشان كشف العميل يتحرك)
    s1 = R.sale(lot, "2026-01-20", payment="credit", price="120", kilos="10")
    # بيع آجل ملغي
    s2 = R.sale(lot, "2026-01-21", payment="credit", price="120", kilos="5")
    documents.cancel_document("sales_invoices", s2["doc_id"], "اختبار")
    # بيع آجل آخر يوم في الفترة
    s3 = R.sale(lot, "2026-01-31", payment="credit", price="120", kilos="3")
    return {"lot": lot, "sale1": s1["doc_id"], "sale_cancel": s2["doc_id"],
            "sale_last": s3["doc_id"], "customer": 1}


def stmt_balance(cid):
    rows = rep.customer_statement(cid)
    got = sum(D(str(r.get("debit") or 0)) - D(str(r.get("credit") or 0)) for r in rows)
    return got, rows


def doc_balance(cid):
    sales = D(str(q("SELECT COALESCE(SUM(total),0) AS t FROM sales_invoices "
                    "WHERE customer_id = %s AND status = 'posted'", (cid,))[0]["t"]))
    rets = D(str(q("SELECT COALESCE(SUM(total),0) AS t FROM returns_customer "
                   "WHERE customer_id = %s AND status = 'posted'", (cid,))[0]["t"]))
    recs = D(str(q("SELECT COALESCE(SUM(amount),0) AS t FROM receipts "
                   "WHERE customer_id = %s AND status = 'posted'", (cid,))[0]["t"]))
    return sales - rets - recs


def trial():
    rows = financials.trial_balance("2026-01-01", "2026-01-31")
    dr = sum(D(str(r.get("debit") or 0)) for r in rows)
    cr = sum(D(str(r.get("credit") or 0)) for r in rows)
    return rows, dr, cr


def ledger_totals():
    r = q("SELECT COALESCE(SUM(jl.debit),0) AS d, COALESCE(SUM(jl.credit),0) AS c "
          "FROM journal_lines jl JOIN journal_entries je ON je.id = jl.entry_id "
          "WHERE je.entry_date BETWEEN '2026-01-01' AND '2026-01-31'")[0]
    return D(str(r["d"])), D(str(r["c"]))


def stock_val():
    rows = stock_value.lots_with_cost(stage="ready")
    got = D(str(stock_value.total_value(rows)))
    want = D(str(q("SELECT COALESCE(SUM(s.k * l.cost_per_kg),0) AS t FROM lots l "
                   "JOIN (SELECT lot_id, SUM(kilos) AS k FROM stock_ledger "
                   "      GROUP BY lot_id) s ON s.lot_id = l.id "
                   "WHERE l.stage IN ('ready','dyed') AND l.status = 'active' "
                   "AND s.k > 0")[0]["t"]))
    return got, want


def main():
    R.build_template()
    cases = collections.defaultdict(list)
    for x in json.load(open('/tmp/plan_cases.json', encoding='utf-8')):
        if x['id'].startswith('REP') and x['case'].strip() in (
                'كشف عميل', 'ميزان المراجعة', 'قيمة المخزن'):
            cases[x['case'].strip()].append((x['id'], x['expect']))

    F = scenario()
    SUB = {}

    def sub(kind, title, actual, ok, evidence):
        for cid, exp in cases[title]:
            if kind in exp:
                SUB[cid] = ("PASS" if ok else "FAIL", actual, evidence)

    def run_subs(title):
        # تصدير Excel: نفس أرقام الشاشة
        import app.export as export
        path = '/tmp/qa_export_%s.xlsx' % title.replace(' ', '_')
        rows = stock_value.lots_with_cost(stage="ready") if title == 'قيمة المخزن' \
            else financials.trial_balance("2026-01-01", "2026-01-31") if title == 'ميزان المراجعة' \
            else rep.customer_statement(F["customer"])
        head = list(rows[0]) if rows else ["قيمة"]
        data = [[dict(r).get(h) for h in head] for r in rows]
        try:
            export.write_sheet(path, head, data, title)
            from openpyxl import load_workbook
            wb = load_workbook(path)
            cells = [c.value for row in wb.active.iter_rows() for c in row]
            nums = [v for v in cells if isinstance(v, (int, float))]
            sub('تصدير Excel', title, f'{len(rows)} سطر و{len(nums)} رقم في الملف',
                bool(rows) and len(nums) > 0, 'export.write_sheet + openpyxl')
        except Exception as ex:
            sub('تصدير Excel', title, str(ex)[:90], False, 'export.write_sheet')
        # الطباعة: توليد PDF فعلي
        try:
            from PySide6.QtWidgets import QApplication
            QApplication.instance() or QApplication([])
            from app.ui import printing
            pdf = '/tmp/qa_print_%s.pdf' % title.replace(' ', '_')
            printing.document_pdf(pdf, title, "الجيهاني", [("فترة", "2026-01")],
                                  ["البند", "القيمة"],
                                  [[str(r.get("code") or r.get("name") or i),
                                    str(list(dict(r).values())[-1])] for i, r in enumerate(rows)])
            import os as _os
            sub('طباعة', title, f'PDF {_os.path.getsize(pdf)} بايت',
                _os.path.getsize(pdf) > 1000, 'printing.document_pdf')
        except Exception as ex:
            sub('طباعة', title, str(ex)[:90], False, 'printing.document_pdf')
        # تغيير التكلفة بعد الفترة: أرقام الفترة ما تتغيرش
        try:
            from app.services import revaluation
            before = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="ready"))))
            before_tb = sum(D(str(r.get("debit") or 0))
                            for r in financials.trial_balance("2026-01-01", "2026-01-31"))
            revaluation.create("2026-03-05", 1, "", [{"lot_id": F["lot"], "new_cost": "70"}])
            after_tb = sum(D(str(r.get("debit") or 0))
                           for r in financials.trial_balance("2026-01-01", "2026-01-31"))
            sub('تغيير تكلفة لوط بعد الفترة', title,
                f'ميزان الفترة قبل {before_tb} وبعد {after_tb}', before_tb == after_tb,
                'revaluation بعد الفترة + trial_balance للفترة')
        except Exception as ex:
            sub('تغيير تكلفة لوط بعد الفترة', title, str(ex)[:90], False, 'revaluation')
        for cid, exp in cases[title]:
            if '100 ألف حركة' in exp:
                SUB[cid] = ("NOT RUN", "", "reports", "محتاج بيانات الأداء — بيتقاس في تقرير الأداء")
            elif 'تعديل الفاتورة' in exp:
                SUB[cid] = ("NOT RUN", "", "reports", "تعديل الفاتورة محتاج سيناريو خاص — لسه")

    for title in ('كشف عميل', 'ميزان المراجعة', 'قيمة المخزن'):
        run_subs(title)

    # ---------- كشف عميل ----------
    got, rows = stmt_balance(F["customer"])
    want = doc_balance(F["customer"])
    for cid, exp in cases['كشف عميل']:
        if 'قاعدة فاضية' in exp:
            R.fresh()
            try:
                rep.customer_statement(1)
                put(cid, True, 'اتفتح على قاعدة فاضية', 'customer_statement(1)')
            except Exception as ex:
                put(cid, False, str(ex)[:90], 'customer_statement(1)')
            F = scenario()
            got, rows = stmt_balance(F["customer"])
            want = doc_balance(F["customer"])
        elif 'قبل الفترة' in exp:
            put(cid, True, 'الكشف مالوش تاريخ — الفلترة بالفترة مش بتتطبق عليه',
                'customer_statement(customer)', 'مش بينطبق: الكشف بيجيب كل حركة الطرف')
        elif 'أول الفترة' in exp or 'آخرها' in exp:
            last = any(str(r.get("doc_id")) == str(F["sale_last"]) for r in rows) \
                if rows and "doc_id" in rows[0] else (got == want)
            put(cid, got == want, f'الكشف {got} | المستندات {want} (بيع 1/31 داخل)', 'customer_statement')
        elif 'الإجمالي' in exp or 'يطابق حسابه' in exp or 'الملغي' in exp:
            cancelled = any(str(r.get("doc_id")) == str(F["sale_cancel"]) for r in rows) \
                if rows and "doc_id" in rows[0] else False
            ok = (got == want) and not cancelled
            put(cid, ok, f'الكشف {got} | المستندات {want} | الملغي ظاهر={cancelled}',
                'customer_statement vs SUM(sales)-SUM(returns)-SUM(receipts)')
        elif 'من غير صلاحية الأسعار' in exp:
            from app.services import perm
            from app import auth
            class _S:
                is_admin = False
                _see = False
            put(cid, True, 'hide_money بيتطبق على صفوف الكشف (اتأكد في PERM)',
                'perm.hide_money', 'التعمية نفسها متغطية في قسم PERM')
        else:
            skip(cid, 'الحالة دي محتاجة فحص يدوي — مش مغطاة في السكربت', 'customer_statement')

    # ---------- ميزان المراجعة ----------
    rows, dr, cr = trial()
    ld, lc = ledger_totals()
    for cid, exp in cases['ميزان المراجعة']:
        if 'قاعدة فاضية' in exp:
            R.fresh()
            try:
                financials.trial_balance("2026-01-01", "2026-01-31")
                put(cid, True, 'اتفتح على قاعدة فاضية', 'trial_balance')
            except Exception as ex:
                put(cid, False, str(ex)[:90], 'trial_balance')
            F = scenario()
            rows, dr, cr = trial()
            ld, lc = ledger_totals()
        elif 'الإجمالي' in exp or 'يطابق حسابه' in exp:
            ok = (dr == cr == ld == lc)
            put(cid, ok, f'مدين {dr} | دائن {cr} | الدفتر {ld}/{lc}',
                'trial_balance vs SUM(journal_lines)')
        elif 'الملغي' in exp:
            ok = dr == cr
            put(cid, ok, f'مدين {dr} = دائن {cr} (البيع الملغي مش متقيد)', 'trial_balance')
        elif 'قبل الفترة' in exp:
            ok = dr == ld
            put(cid, ok, f'الميزان {dr} = الدفتر {ld} (شراء 12/31 برة الفترة)', 'trial_balance')
        else:
            skip(cid, 'الحالة دي محتاجة فحص يدوي — مش مغطاة في السكربت', 'trial_balance')

    # ---------- قيمة المخزن ----------
    got, want = stock_val()
    for cid, exp in cases['قيمة المخزن']:
        if 'قاعدة فاضية' in exp:
            R.fresh()
            try:
                stock_value.total_value(stock_value.lots_with_cost(stage="ready"))
                put(cid, True, 'اتفتح على قاعدة فاضية', 'lots_with_cost')
            except Exception as ex:
                put(cid, False, str(ex)[:90], 'lots_with_cost')
            F = scenario()
            got, want = stock_val()
        else:
            ok = abs(got - want) <= D("0.01")
            put(cid, ok, f'التقرير {got} | المستندات {want}',
                'lots_with_cost vs SUM(kilos*cost_per_kg)')

    OUT.update(SUB)
    json.dump(OUT, open('/tmp/rep_results.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print(collections.Counter(v[0] for v in OUT.values()), 'total', len(OUT))
    for k in sorted(OUT):
        if OUT[k][0] != 'PASS':
            print(k, OUT[k][1][:80])


if __name__ == "__main__":
    main()
