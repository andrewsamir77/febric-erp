"""أقل تكرار: إعادة تسعير إذن استلام مسعّر بعد إعادة تقييم لوطه.

الخطوات:
 1) شراء خام 100 كجم × 50 (10 توب).
 2) استلام مصبغة مسعّر (خام 100، جاهز 90، صباغة 10، تعبئة 1).
 3) إعادة تقييم اللوط الجاهز إلى سعر أعلى.
 4) إعادة تسعير إذن الاستلام (صباغة 20).

المتوقع: إعادة التسعير تترفض (زي أمر الشراء)، وإلا 1300 يختلف عن قيمة المخزون.
"""
import os
import sys
from decimal import Decimal

REPO = "/workspace/feb"
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import qa.p2p3_run as R
from app.services import accounting as A, documents, dye, revaluation, stock_value

D = Decimal


def state(tag):
    acc = D(str(A.account_balance("1300")))
    calc = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="ready"))))
    print("%-34s 1300=%-10s المخزون=%-10s فرق=%s" % (tag, acc, calc, acc - calc))
    return acc, calc


def main():
    R.build_template()
    R.fresh()
    doc, lot = R.buy_raw("2026-12-01", 100, "50")
    rec = R.dye_receipt(lot, "2026-12-03", priced=True, raw="100", finished="90",
                        serial="D1")
    rid = rec["doc_id"]
    state("بعد الاستلام المسعّر")
    # إعادة تقييم اللوط الجاهز
    lot_row = R.db.query("SELECT id, kilos, cost_per_kg FROM lots WHERE id = %s", (lot,))[0]
    print("اللوط:", dict(lot_row))
    rev = revaluation.create("2026-12-05", 1, "", [{"lot_id": lot, "new_cost": "100"}])
    state("بعد إعادة التقييم")
    line = dye.lines_with_ids(rid)[0]
    try:
        dye.set_dye_prices(rid, {line["id"]: {"dye_price": "20", "pack_price": "1"}})
        print("إعادة تسعير الإذن: اتقبلت")
    except Exception as ex:
        print("إعادة تسعير الإذن: اترفضت —", ex)
    state("بعد إعادة التسعير")


if __name__ == "__main__":
    main()
