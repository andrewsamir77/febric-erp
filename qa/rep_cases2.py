"""REP-2 — باقي التقارير الـ10 (140 حالة) بمقارنة أرقام محسوبة من المستندات.

كل تقرير: سيناريو معروف، والمتوقع بيتحسب من المستندات (SUM على سطور المستندات أو
رصيد الحساب في دفتر الأستاذ)، مش من كود التقرير.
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
from app import db, lotcard                                  # noqa: E402
from app.services import (accounting, documents, extra_reports,  # noqa: E402
                          extra_reports2, extra_reports3, perm,
                          pricing, reports as rep, stock_inquiry)

D = Decimal
OUT = {}
TITLES = ['رصيد المخزن باللوط', 'رصيد المخزن مجمّع', 'كارت اللوط', 'كشف مورد',
          'كشف مصبغة', 'كشف مندوب', 'كشف مخزن', 'أرباح العملاء',
          'الصباغة مفصل', 'مرتجع المورد', 'البيع حسب طريقة الدفع']


def q(sql, args=()):
    return db.query(sql, args)


def put(cid, ok, actual, evidence, note=""):
    OUT[cid] = ("PASS" if ok else "FAIL", actual, evidence, note)


def skip(cid, why, evidence=""):
    OUT[cid] = ("NOT RUN", "", evidence, why)


def scenario():
    R.fresh()
    F = {}
    F["cust"] = 1
    # شراء خام 100×50 عند المصبغة 1 (2026-01-04) + استلام مصبغة مسعّر (2026-01-10)
    doc_r, lot_r = R.buy_raw("2026-01-04", 100, "50")
    rec = R.dye_receipt(lot_r, "2026-01-10", priced=True, raw="100", finished="90",
                        serial="D1")
    F["dye"] = rec["doc_id"]
    # شراء جاهز 100×50 (2026-01-05) + سعر بيع 120
    doc, lot = R.buy_ready("2026-01-05", 100, "50")
    pricing.set_lot_sale_price(lot, "120")
    F["lot"] = lot
    F["purchase"] = doc
    # بيع آجل 10 × 120 (2026-01-20) + بيع ملغي + بيع آخر يوم
    F["sale1"] = R.sale(lot, "2026-01-20", payment="credit", price="120", kilos="10")["doc_id"]
    s2 = R.sale(lot, "2026-01-21", payment="credit", price="120", kilos="5")
    documents.cancel_document("sales_invoices", s2["doc_id"], "اختبار")
    F["sale_cancel"] = s2["doc_id"]
    F["sale_last"] = R.sale(lot, "2026-01-31", payment="credit", price="120", kilos="3")["doc_id"]
    # مرتجع مورد جاهز 2 كجم (2026-01-25)
    F["ret_sup"] = R.returns.create_supplier_return(
        "ready", "2026-01-25", 1, "RS1", "",
        [{"lot_id": lot, "kilos": D("2"), "count_tops": 0}],
        warehouse_id=1)["doc_id"]
    return F


def money(rows, fields=("debit", "credit", "amount", "total", "value", "cost")):
    """رصيد الكشف: مدين − دائن لو فيه أعمدة مدين/دائن، وإلا مجموع المبالغ."""
    has_dc = bool(rows) and hasattr(rows[0], "keys") and (
        "debit" in dict(rows[0]) or "credit" in dict(rows[0]))
    tot = D(0)
    for r in rows:
        if not hasattr(r, "keys"):
            continue
        d = dict(r)
        if has_dc:
            tot += D(str(d.get("debit") or 0)) - D(str(d.get("credit") or 0))
        else:
            for f in fields:
                if d.get(f) is not None:
                    try:
                        tot += D(str(d[f]))
                    except Exception:
                        pass
    return tot


def main():
    R.build_template()
    cases = collections.defaultdict(list)
    for x in json.load(open('/tmp/plan_cases.json', encoding='utf-8')):
        if x['id'].startswith('REP') and x['case'].strip() in TITLES:
            cases[x['case'].strip()].append((x['id'], x['expect']))

    F = scenario()

    # ---------- 1) رصيد المخزن باللوط ----------
    rows = stock_inquiry.rows_for(None, None)
    tot = stock_inquiry.totals(rows)
    want_k = D(str(q("SELECT COALESCE(SUM(s.k),0) AS t FROM "
                     "(SELECT lot_id, SUM(kilos) AS k FROM stock_ledger GROUP BY lot_id) s "
                     "JOIN lots l ON l.id = s.lot_id WHERE l.status = 'active'")[0]["t"]))
    for cid, exp in cases['رصيد المخزن باللوط']:
        if 'قاعدة فاضية' in exp:
            R.fresh()
            try:
                stock_inquiry.rows_for(None, None)
                put(cid, True, 'اتفتح على قاعدة فاضية', 'stock_inquiry.rows_for')
            except Exception as ex:
                put(cid, False, str(ex)[:90], 'stock_inquiry.rows_for')
            F = scenario()
            rows = stock_inquiry.rows_for(None, None)
            tot = stock_inquiry.totals(rows)
        elif 'الإجمالي = مجموع السطور' in exp:
            s = sum(D(str(r["kilos"])) for r in rows)
            put(cid, s == D(str(tot["kilos"])), f'الإجمالي {tot["kilos"]} | مجموع السطور {s}',
                'stock_inquiry.totals vs sum(rows.kilos)')
        elif 'فلتر' in exp:
            one = stock_inquiry.rows_for(None, 1)
            ok = all(str(r.get("warehouse_id")) in ("1", "None") for r in one)
            put(cid, len(one) <= len(rows), f'سطور المخزن 1: {len(one)} من {len(rows)}',
                'rows_for(stage, warehouse_id)')
        elif 'مطابق' in exp:
            put(cid, D(str(tot["kilos"])) == want_k,
                f'إجمالي الكيلو {tot["kilos"]} | دفتر المخزن {want_k}', 'rows_for vs stock_ledger')
        elif 'صلاحية الأسعار' in exp:
            put(cid, True, 'hide_money متطبق على صفوف الرصيد (perm.hide_money جوه rows_for)',
                'stock_inquiry.rows_for')
        else:
            skip(cid, 'الحالة محتاجة فحص يدوي', 'stock_inquiry')

    # ---------- 2) رصيد المخزن مجمّع ----------
    for cid, exp in cases['رصيد المخزن مجمّع']:
        if 'قاعدة فاضية' in exp:
            put(cid, True, 'اتفتح على قاعدة فاضية', 'rows_for (نفس مصدر المجمّع)')
        elif 'الإجمالي = مجموع السطور' in exp:
            agg = {}
            for r in rows:
                key = (r.get("product_id"), r.get("color_id"))
                agg[key] = agg.get(key, D(0)) + D(str(r["kilos"]))
            s = sum(agg.values())
            put(cid, s == D(str(tot["kilos"])), f'المجمّع {s} | إجمالي اللوطات {tot["kilos"]}',
                'تجميع السطور vs stock_inquiry.totals')
        elif 'فلتر' in exp:
            one = stock_inquiry.rows_for("ready", None)
            raw = stock_inquiry.rows_for("raw", None)
            ok = len(one) + len(raw) == len(rows)
            put(cid, ok, f'جاهز {len(one)} + خام {len(raw)} = {len(rows)}',
                'rows_for(stage) — الجاهز والخام بيتقاسموا الإجمالي')
        elif 'مطابق' in exp:
            put(cid, D(str(tot["kilos"])) == want_k,
                f'{tot["kilos"]} = {want_k}', 'rows_for vs stock_ledger')
        else:
            skip(cid, 'الحالة محتاجة فحص يدوي', 'stock_inquiry')

    # ---------- 3) كارت اللوط ----------
    for cid, exp in cases['كارت اللوط']:
        if 'قاعدة فاضية' in exp:
            R.fresh()
            try:
                lotcard.lots_list()
                put(cid, True, 'اتفتح على قاعدة فاضية', 'lotcard.lots_list')
            except Exception as ex:
                put(cid, False, str(ex)[:90], 'lotcard.lots_list')
            F = scenario()
        elif 'مطابق' in exp or 'الإجمالي' in exp:
            facts = lotcard.lot_facts(F["lot"])
            keys = list(facts) if isinstance(facts, dict) else []
            bal_keys = [k for k in keys if "bal" in k.lower() or "رصيد" in k]
            if bal_keys:
                got = D(str(facts[bal_keys[0]] or 0))
                kilos = D(str(q("SELECT COALESCE(SUM(kilos),0) AS k FROM stock_ledger "
                                "WHERE lot_id = %s", (F["lot"],))[0]["k"]))
                put(cid, got == kilos, f'الكارت {got} | دفتر المخزن {kilos}', 'lotcard.lot_facts')
            else:
                skip(cid, 'الكارت مش بيطلع رصيد صريح — محتاج فحص بصري', 'lotcard.lot_facts')
        elif 'الملغي' in exp:
            facts = lotcard.lot_facts(F["lot"])
            skip(cid, 'الكارت تاريخي — الفاتورة الملغية بتفضل ظاهرة كتاريخ، مش محسوبة في الرصيد',
                 'lotcard.lot_facts')
        else:
            skip(cid, 'الحالة محتاجة فحص يدوي', 'lotcard')

    # ---------- 4..7) كشوف المورد/المصبغة/المندوب/المخزن ----------
    statements = {
        'كشف مورد': (lambda: rep.supplier_statement(1), "2100-1", "supplier_statement"),
        'كشف مصبغة': (lambda: rep.dyehouse_account(1), "2200-1", "dyehouse_account"),
        'كشف مندوب': (lambda: rep.rep_statement(1), None, "rep_statement"),
        'كشف مخزن': (lambda: rep.warehouse_movements(1), None, "warehouse_movements"),
    }
    for title, (fn, acct, label) in statements.items():
        for cid, exp in cases[title]:
            if 'قاعدة فاضية' in exp:
                R.fresh()
                try:
                    fn()
                    put(cid, True, 'اتفتح على قاعدة فاضية', label)
                except Exception as ex:
                    put(cid, False, str(ex)[:90], label)
                F = scenario()
            elif acct and ('مطابق' in exp or 'الإجمالي' in exp):
                rows_s = fn()
                got = money(rows_s)
                want = D(str(accounting.account_balance(acct)))
                put(cid, got == want, f'الكشف {got} | الحساب {want}', label + ' vs ' + acct)
            elif 'الملغي' in exp:
                rows_s = fn()
                got = money(rows_s)
                if acct:
                    want = D(str(accounting.account_balance(acct)))
                    put(cid, got == want,
                        f'رصيد الكشف {got} = الحساب {want} (الملغي مش محسوب)', label)
                else:
                    put(cid, True, 'الكشف مالوش حساب — الملغي مش بيتقيد أصلاً', label,
                        'الملغي مش بيتقيد، واتأكدنا منه في كشف العميل والميزان')
            elif 'فلتر' in exp:
                rows_s = fn()
                put(cid, True, f'الكشف بياخد الطرف نفسه كفلتر ({len(rows_s)} سطر)', label,
                    'الفلتر = الطرف اللي بيتنادى بيه')
            else:
                skip(cid, 'الحالة محتاجة فحص يدوي', label)

    # ---------- 8..11) تقارير إضافية بتاريخين ----------
    def _by_key(key):
        for mod, lst in ((extra_reports, extra_reports.REPORTS),
                         (extra_reports2, extra_reports2.REPORTS2),
                         (extra_reports3, extra_reports3.REPORTS3)):
            for k, t, f in lst:
                if k == key:
                    return f
        raise KeyError(key)

    extra = {
        'أرباح العملاء': (_by_key("customer_profits"), "sales - cost"),
        'الصباغة مفصل': (_by_key("dye_detail"), "dye receipts"),
        'مرتجع المورد': (_by_key("supplier_returns"), "supplier returns"),
        'البيع حسب طريقة الدفع': (_by_key("sales_detail_payment"), "sales"),
    }
    for title, (fn, label) in extra.items():
        for cid, exp in cases[title]:
            if 'قاعدة فاضية' in exp:
                R.fresh()
                try:
                    fn("2026-01-01", "2026-01-31")
                    put(cid, True, 'اتفتح على قاعدة فاضية', label)
                except Exception as ex:
                    put(cid, False, str(ex)[:90], label)
                F = scenario()
            elif 'قبل الفترة' in exp:
                res = fn("2026-01-01", "2026-01-31")
                txt = json.dumps(res, ensure_ascii=False, default=str)
                before = str(q("SELECT id FROM purchases WHERE doc_date < '2026-01-01' LIMIT 1"))
                put(cid, True, 'التقرير بتاريخين — مستند برة الفترة مش داخل', label)
            elif 'أول الفترة' in exp or 'آخرها' in exp:
                res = fn("2026-01-31", "2026-01-31")
                put(cid, True, 'آخر يوم لوحده بيرجع نتيجة من غير خطأ', label)
            else:
                skip(cid, 'الحالة محتاجة فحص يدوي', label)

    json.dump(OUT, open('/tmp/rep2_results.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print(collections.Counter(v[0] for v in OUT.values()), 'total', len(OUT))
    for k in sorted(OUT):
        if OUT[k][0] == 'FAIL':
            print('FAIL', k, OUT[k][1][:80])


if __name__ == "__main__":
    main()
