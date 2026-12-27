"""COST — حالات حساب التكلفة الـ16 اللي كانت NOT RUN.

كل حالة: شراء خام 100 كجم × 50 (10 توب) ← استلام مصبغة بالكامل.
المتوقع بيتحسب من أرقام الخطة نفسها (مش من كود البرنامج):
  التكلفة = 100×50 + سعر الصباغة × (الكيلو الجاهز لو الأساس «جاهز»، أو الخام لو «خام»)
            + أجر التعبئة × عدد التوب
  للكيلو  = التكلفة ÷ الكيلو الجاهز
والكيلو الجاهز = 100 × (1 − نسبة الهالك).
"""
import csv
import json
import os
import re
import sys
from decimal import Decimal

REPO = "/workspace/feb"
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import qa.p2p3_run as R                                     # noqa: E402
from app.services import codes, dye, purchases              # noqa: E402

D = Decimal
PLAN = json.load(open('/tmp/plan_cases.json', encoding='utf-8'))


def parse(case):
    basis = 'ready' if 'أساس «جاهز»' in case else 'raw'
    waste = D(re.search(r'هالك (\d+)%', case).group(1))
    pack = D(re.search(r'تعبئة (\d+)/توب', case).group(1))
    return basis, waste, pack


def run_case(case):
    basis, waste, pack = parse(case)
    R.fresh()
    dh = codes.save("dyehouses", None, {"name": "مصبغة تكلفة", "dye_basis": basis})
    doc, lot = R.buy_raw("2026-12-01", 100, "50", dh=dh)
    finished = (D(100) * (D(1) - waste / D(100))).quantize(D("0.001"))
    rec = dye.create_dye_receipt("2026-12-03", dh, R.FIX["wh"][0], "COST", "",
                                 [{"lot_id": lot, "raw_kilos": D("100"),
                                   "finished_kilos": finished, "count_tops": 10,
                                   "color_id": 1, "dye_price": "20",
                                   "pack_price": str(pack)}])
    line = dye.lines_with_ids(rec["doc_id"])[0]
    labour_k = finished if basis == "ready" else D("100")
    want_total = D("5000") + D("20") * labour_k + pack * 10
    want_per_kg = (want_total / finished).quantize(D("0.0001"))
    got_total = D(str(line["total_cost"]))
    got_per_kg = D(str(line["cost_per_kg"]))
    ok = (got_total == want_total) and (abs(got_per_kg - want_per_kg) <= D("0.0001"))
    return ok, {
        "basis": basis, "waste": str(waste), "pack": str(pack),
        "finished": str(finished), "want_total": str(want_total),
        "got_total": str(got_total), "want_per_kg": str(want_per_kg),
        "got_per_kg": str(got_per_kg),
    }


def main():
    R.build_template()
    out = {}
    for x in PLAN:
        if not x['id'].startswith('COST') or x['prio'] not in ('P2', 'P3'):
            continue
        try:
            ok, info = run_case(x['case'])
            out[x['id']] = ("PASS" if ok else "FAIL",
                            "متوقع %s للكيلو %s | البرنامج %s للكيلو %s (جاهز %s)"
                            % (info['want_total'], info['want_per_kg'],
                               info['got_total'], info['got_per_kg'], info['finished']),
                            "create_dye_receipt(basis=%s, waste=%s%%, pack=%s)"
                            % (info['basis'], info['waste'], info['pack']))
        except Exception as ex:
            out[x['id']] = ("FAIL", "%s: %s" % (type(ex).__name__, str(ex)[:110]), "exception")
        print(x['id'], out[x['id']][0], out[x['id']][1])
    json.dump(out, open('/tmp/cost_results.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print('done', len(out), sum(1 for v in out.values() if v[0] == 'PASS'), 'pass')


if __name__ == "__main__":
    main()
