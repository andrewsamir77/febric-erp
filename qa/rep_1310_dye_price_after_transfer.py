#!/usr/bin/env python3
"""أقل تكرار لعيب 1310: تسعير إذن استلام بعد تحويل جزء من الخام لمصبغة تانية.

الخطوات (على قاعدة نضيفة بعد init_schema + sample_data):
 1) شراء خام 50 كجم بسعر 52 للمصبغة 1 (وتسعيره فورًا).
 2) إنشاء إذن استلام من المصبغة (غير مسعّر): خام 50، جاهز 25.
 3) تحويل 1 كجم من نفس اللوط إلى مصبغة 2.
 4) تسعير إذن الاستلام.
 5) مقارنة حساب 1310 بقيمة الخام في التقارير.

المتوقع: 1310 = قيمة الخام المتبقي (1 كجم × 52 = 52) مطابقة للتقارير.
"""
import os
import sys
from decimal import Decimal as D

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import auth, db                                          # noqa: E402
from app.services import (accounting, context, dye, purchases,    # noqa: E402
                          stock_value, transfers)


def show(tag):
    calc = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="raw"))))
    acc = D(str(accounting.account_balance("1310")))
    print(f"{tag:50s} 1310={acc} calc={calc} diff={acc - calc}")
    return acc - calc


def main():
    db.init_schema()
    with open(os.path.join(REPO, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())
    context.set_user(auth.login("admin", "admin"))

    p = purchases.create_purchase("raw", "2026-12-01", 1, 1, "R1", "",
                                  [{"product_id": 1, "kilos": 50, "count_tops": 10}])
    purchases.set_prices(p["doc_id"], {r["id"]: "52"
                                       for r in purchases.lines_with_ids(p["doc_id"])})
    lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                   (p["doc_id"],))[0]["lot_id"]
    show("1) شراء خام 50 كجم × 52")

    rec = dye.create_dye_receipt("2026-12-02", 1, 1, "D1", "",
                                 [{"lot_id": lot, "raw_kilos": D("50"),
                                   "finished_kilos": D("25"), "count_tops": 2,
                                   "color_id": 1}])
    show("2) إذن استلام غير مسعّر (خام 50 / جاهز 25)")

    transfers.create_dye_transfer("2026-12-03", 1, 2, "T1", "",
                                  [{"lot_id": lot, "kilos": D("1"), "count_tops": 0}])
    show("3) تحويل 1 كجم إلى مصبغة 2")

    lines = dye.lines_with_ids(rec["doc_id"])
    dye.set_dye_prices(rec["doc_id"], {lines[0]["id"]: {"dye_price": "10",
                                                        "pack_price": "1"}})
    diff = show("4) تسعير الإذن بعد التحويل")

    print("سطور الإذن:", [{k: l[k] for k in ("raw_kilos", "finished_kilos",
                                             "total_cost", "cost_per_kg")}
                          for l in dye.lines_with_ids(rec["doc_id"])])
    print("اللوطات:", [dict(r) for r in db.query(
        "SELECT id,lot_no,stage,kilos,received,cost_per_kg,dyehouse_id,parent_lot_id,"
        "status FROM lots ORDER BY id")])
    print("قيود 1310:", [dict(r) for r in db.query(
        "SELECT e.description,l.debit,l.credit FROM journal_lines l "
        "JOIN accounts a ON a.id = l.account_id JOIN journal_entries e ON e.id = l.entry_id "
        "WHERE a.code = '1310' ORDER BY e.id")])
    print("النتيجة:", "FAIL — فرق 1310 = " + str(diff) if diff else "PASS")


if __name__ == "__main__":
    main()
