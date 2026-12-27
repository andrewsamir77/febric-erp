#!/usr/bin/env python3
"""تشخيص مفصل للحالة (أ): تحويل ← إعادة تقييم ← إلغاء التحويل."""
import os
import sys
from decimal import Decimal as D

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import auth, db                                          # noqa: E402
from app.services import (accounting, context, documents,         # noqa: E402
                          purchases, revaluation, stock_value, transfers)


def state(tag):
    acc = D(str(accounting.account_balance("1300")))
    calc = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="ready"))))
    print(f"\n{tag}: 1300={acc} calc={calc} diff={acc - calc}")
    for r in db.query("SELECT id,lot_no,stage,kilos,cost_per_kg,warehouse_id,"
                      "parent_lot_id,status FROM lots ORDER BY id"):
        print("   lot:", dict(r))
    for r in db.query("SELECT lot_id,warehouse_id,kilos FROM stock_balances "
                      "ORDER BY lot_id, warehouse_id"):
        print("   bal:", dict(r))
    for r in db.query("SELECT e.id,e.description,e.source_type,e.source_id,"
                      "l.debit,l.credit FROM journal_lines l "
                      "JOIN accounts a ON a.id=l.account_id "
                      "JOIN journal_entries e ON e.id=l.entry_id "
                      "WHERE a.code='1300' ORDER BY e.id"):
        print("   1300:", dict(r))


def main():
    db.init_schema()
    with open(os.path.join(REPO, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())
    context.set_user(auth.login("admin", "admin"))
    p = purchases.create_purchase("ready", "2026-12-01", 1, 1, "P1", "",
                                  [{"product_id": 1, "color_id": 1, "kilos": 10,
                                    "count_tops": 2}])
    purchases.set_prices(p["doc_id"], {r["id"]: "50"
                                       for r in purchases.lines_with_ids(p["doc_id"])})
    lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                   (p["doc_id"],))[0]["lot_id"]
    state("1) شراء 10 × 50")
    tr = transfers.create_warehouse_transfer("2026-12-02", 1, 2, "T1", "",
                                             [{"lot_id": lot, "kilos": D("3"),
                                               "count_tops": 0}])
    state("2) تحويل 3 كجم للمخزن 2")
    revaluation.create("2026-12-03", 1, "", [{"lot_id": lot, "new_cost": "60"}])
    state("3) إعادة تقييم اللوط (المخزن 1) إلى 60")
    documents.cancel_document("transfers", tr["doc_id"], "اختبار")
    state("4) بعد إلغاء التحويل")


if __name__ == "__main__":
    main()
