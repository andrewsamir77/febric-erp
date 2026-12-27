"""أقل تكرار: إعادة تسعير أمر شراء وفيه إذن استلام غير مسعّر.

الخطوات:
 1) شراء خام 100 كجم × 50.
 2) إذن استلام غير مسعّر (خام 100، جاهز 90).
 3) إعادة تسعير الشراء إلى 60.
 4) إلغاء الإذن — أو تسعير الإذن.

التشغيل:  python3 qa/rep_reprice_purchase_unpriced_receipt.py
"""
import os
import sys
from decimal import Decimal

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import auth, db                                          # noqa: E402
from app.services import (accounting, context, documents, dye,    # noqa: E402
                          purchases, stock_value)

D = Decimal


def fresh():
    db.reset()
    db.query("DROP SCHEMA public CASCADE")
    db.query("CREATE SCHEMA public")
    db.init_schema()
    with open(os.path.join(REPO, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())
    context.set_user(auth.login("admin", "admin"))


def state(tag):
    acc = D(str(accounting.account_balance("1310")))
    raw = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="raw"))))
    ready = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="ready"))))
    print("%-28s 1310=%-9s raw=%-9s ready=%-9s diff=%s"
          % (tag, acc, raw, ready, acc - raw))


def buy_raw():
    p = purchases.create_purchase("raw", "2026-12-01", 1, 1, "R1", "",
                                  [{"product_id": 1, "kilos": 100, "count_tops": 10}])
    purchases.set_prices(p["doc_id"], {r["id"]: "50"
                                       for r in purchases.lines_with_ids(p["doc_id"])})
    lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                   (p["doc_id"],))[0]["lot_id"]
    return p["doc_id"], lot


def unpriced_receipt(lot):
    rec = dye.create_dye_receipt("2026-12-03", 1, 1, "D1", "",
                                 [{"lot_id": lot, "raw_kilos": D("100"),
                                   "finished_kilos": D("90"), "count_tops": 9,
                                   "color_id": 1}])
    return rec["doc_id"]


def main():
    print("=== أ) إعادة تسعير الشراء ثم إلغاء الإذن ===")
    fresh()
    doc, lot = buy_raw()
    rid = unpriced_receipt(lot)
    state("بعد الشراء والإذن")
    purchases.set_prices(doc, {purchases.lines_with_ids(doc)[0]["id"]: "60"})
    state("بعد إعادة التسعير 60")
    documents.cancel_document("dye_receipts", rid, "اختبار")
    state("بعد إلغاء الإذن")

    print()
    print("=== ب) إعادة تسعير الشراء ثم تسعير الإذن ===")
    fresh()
    doc, lot = buy_raw()
    rid = unpriced_receipt(lot)
    purchases.set_prices(doc, {purchases.lines_with_ids(doc)[0]["id"]: "60"})
    state("بعد إعادة التسعير 60")
    line = dye.lines_with_ids(rid)[0]
    dye.set_dye_prices(rid, {line["id"]: {"dye_price": "10", "pack_price": "1"}})
    state("بعد تسعير الإذن")
    return 0


if __name__ == "__main__":
    sys.exit(main())
