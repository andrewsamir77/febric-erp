#!/usr/bin/env python3
"""تشخيص: إلغاء إذن استلام غير مسعّر — إيه اللي بيحصل لقيمة الخام؟"""
import os
import sys
from decimal import Decimal as D

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import auth, db                                          # noqa: E402
from app.services import (accounting, context, documents, dye,    # noqa: E402
                          purchases, stock_value)


def state(tag):
    acc = D(str(accounting.account_balance("1310")))
    calc = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="raw"))))
    print(f"\n{tag}: 1310={acc} calc={calc} diff={acc - calc}")
    for r in db.query("SELECT id,lot_no,stage,kilos,received,cost_per_kg,dyehouse_id,"
                      "parent_lot_id,status FROM lots ORDER BY id"):
        print("   ", dict(r))
    for r in db.query("SELECT id,lot_id,raw_kilos,finished_kilos,stock_posted,"
                      "remainder_lot_id,sent_kilos FROM dye_receipt_lines ORDER BY id"):
        print("    line:", dict(r))


def main():
    db.init_schema()
    with open(os.path.join(REPO, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())
    context.set_user(auth.login("admin", "admin"))

    p = purchases.create_purchase("raw", "2026-12-01", 1, 1, "P1", "",
                                  [{"product_id": 1, "kilos": 100, "count_tops": 10}])
    purchases.set_prices(p["doc_id"], {r["id"]: "70"
                                       for r in purchases.lines_with_ids(p["doc_id"])})
    lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                   (p["doc_id"],))[0]["lot_id"]
    state("1) شراء خام 100 × 70")

    rec = dye.create_dye_receipt("2026-12-02", 1, 1, "D1", "",
                                 [{"lot_id": lot, "raw_kilos": D("100"),
                                   "finished_kilos": D("80"), "count_tops": 8,
                                   "color_id": 1}])
    state("2) إذن استلام غير مسعّر (خام 100 / جاهز 80)")

    documents.cancel_document("dye_receipts", rec["doc_id"], "اختبار")
    state("3) بعد إلغاء الإذن")


if __name__ == "__main__":
    main()
