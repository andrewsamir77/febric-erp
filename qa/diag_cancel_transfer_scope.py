#!/usr/bin/env python3
"""تحديد نطاق عيب إلغاء التحويل: إعادة التقييم قبل أو بعد التحويل."""
import os
import sys
from decimal import Decimal as D

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import auth, db                                          # noqa: E402
from app.services import (accounting, context, documents,         # noqa: E402
                          purchases, revaluation, stock_value, transfers)


def diff():
    acc = D(str(accounting.account_balance("1300")))
    calc = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="ready"))))
    return acc, calc, acc - calc


def fresh():
    db.reset()
    db.query("DROP SCHEMA public CASCADE")
    db.query("CREATE SCHEMA public")
    db.init_schema()
    with open(os.path.join(REPO, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())
    context.set_user(auth.login("admin", "admin"))


def buy_ready(kilos=10, price="50", wh=1):
    p = purchases.create_purchase("ready", "2026-12-01", 1, wh, "P1", "",
                                  [{"product_id": 1, "color_id": 1, "kilos": kilos,
                                    "count_tops": 2}])
    purchases.set_prices(p["doc_id"], {r["id"]: price
                                       for r in purchases.lines_with_ids(p["doc_id"])})
    return db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                    (p["doc_id"],))[0]["lot_id"]


def transfer(lot, kilos="3", src=1, dst=2):
    return transfers.create_warehouse_transfer("2026-12-02", src, dst, "T1", "",
                                               [{"lot_id": lot, "kilos": D(kilos),
                                                 "count_tops": 0}])


def case(name, steps):
    fresh()
    lot = buy_ready()
    try:
        tr = steps(lot)
    except Exception as ex:                            # noqa: BLE001
        print(f"{name}: استثناء {type(ex).__name__}: {ex}")
        return
    a, c, d = diff()
    print(f"{name}: 1300={a} calc={c} diff={d} ==> {'FAIL' if d else 'PASS'}")


def a_transfer_then_reval(lot):
    tr = transfer(lot)
    revaluation.create("2026-12-03", 1, "", [{"lot_id": lot, "new_cost": "60"}])
    documents.cancel_document("transfers", tr["doc_id"], "اختبار")
    return tr


def b_reval_then_transfer(lot):
    revaluation.create("2026-12-03", 1, "", [{"lot_id": lot, "new_cost": "60"}])
    tr = transfer(lot)
    documents.cancel_document("transfers", tr["doc_id"], "اختبار")
    return tr


def c_whole_transfer_then_reval(lot):
    tr = transfer(lot, kilos="10")
    revaluation.create("2026-12-03", 1, "", [{"lot_id": lot, "new_cost": "60"}])
    documents.cancel_document("transfers", tr["doc_id"], "اختبار")
    return tr


def d_reval_after_cancel(lot):
    tr = transfer(lot)
    revaluation.create("2026-12-03", 1, "", [{"lot_id": lot, "new_cost": "60"}])
    revaluation.create("2026-12-03", 1, "", [{"lot_id": lot, "new_cost": "70"}])
    documents.cancel_document("transfers", tr["doc_id"], "اختبار")
    return tr


if __name__ == "__main__":
    case("أ) تحويل ← إعادة تقييم ← إلغاء التحويل", a_transfer_then_reval)
    case("ب) إعادة تقييم ← تحويل ← إلغاء التحويل", b_reval_then_transfer)
    case("ج) تحويل اللوط كله ← إعادة تقييم ← إلغاء", c_whole_transfer_then_reval)
    case("د) تحويل ← تقييمين ← إلغاء", d_reval_after_cancel)
