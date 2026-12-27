#!/usr/bin/env python3
"""تحديد نطاق عيب 1310: إمتى بالظبط بيتكسر؟

بيجرب 4 حالات على قاعدة نضيفة كل مرة:
  A) إذن استلام غير مسعّر ← تحويل جزء من الخام ← تسعير الإذن
  B) تحويل جزء من الخام ← إذن استلام ← تسعير الإذن
  C) إذن استلام غير مسعّر ← مرتجع خام لمورد ← تسعير الإذن
  D) إذنين استلام غير مسعّرين على نفس اللوط ← تسعير الاتنين

كل حالة بتطبع فرق 1310 بعد كل خطوة.
"""
import os
import sys
from decimal import Decimal as D

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import auth, db                                          # noqa: E402
from app.services import (accounting, context, dye, purchases,    # noqa: E402
                          returns, stock_value, transfers)


def show(tag):
    calc = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="raw"))))
    acc = D(str(accounting.account_balance("1310")))
    print(f"   {tag:46s} 1310={acc:>10} calc={calc:>10} diff={acc - calc}")
    return acc - calc


def fresh():
    db.reset()
    for row in db.query("SELECT tablename FROM pg_tables WHERE schemaname='public'"):
        pass
    db.query("DROP SCHEMA public CASCADE")
    db.query("CREATE SCHEMA public")
    db.init_schema()
    with open(os.path.join(REPO, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())
    context.set_user(auth.login("admin", "admin"))


def buy_raw(kilos=50, price="52"):
    p = purchases.create_purchase("raw", "2026-12-01", 1, 1, "R1", "",
                                  [{"product_id": 1, "kilos": kilos, "count_tops": 10}])
    purchases.set_prices(p["doc_id"], {r["id"]: price
                                       for r in purchases.lines_with_ids(p["doc_id"])})
    return db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                    (p["doc_id"],))[0]["lot_id"]


def receipt(lot, raw=50, finished=25, serial="D1"):
    return dye.create_dye_receipt("2026-12-02", 1, 1, serial, "",
                                  [{"lot_id": lot, "raw_kilos": D(str(raw)),
                                    "finished_kilos": D(str(finished)),
                                    "count_tops": 2, "color_id": 1}])


def price(rec):
    lines = dye.lines_with_ids(rec["doc_id"])
    dye.set_dye_prices(rec["doc_id"], {lines[0]["id"]: {"dye_price": "10",
                                                        "pack_price": "1"}})


def case_a():
    lot = buy_raw()
    rec = receipt(lot)
    transfers.create_dye_transfer("2026-12-03", 1, 2, "T1", "",
                                  [{"lot_id": lot, "kilos": D("1"), "count_tops": 0}])
    show("بعد التحويل (قبل التسعير)")
    price(rec)
    return show("بعد تسعير الإذن")


def case_b():
    lot = buy_raw()
    transfers.create_dye_transfer("2026-12-03", 1, 2, "T1", "",
                                  [{"lot_id": lot, "kilos": D("1"), "count_tops": 0}])
    rec = receipt(lot, raw=49, finished=25)
    price(rec)
    return show("بعد التسعير")


def case_c():
    lot = buy_raw()
    rec = receipt(lot)
    returns.create_supplier_return("raw", "2026-12-03", 1, "SR1", "",
                                   [{"lot_id": lot, "kilos": D("1"), "count_tops": 0}],
                                   dyehouse_id=1)
    show("بعد مرتجع خام 1 كجم (قبل التسعير)")
    price(rec)
    return show("بعد تسعير الإذن")


def case_d():
    lot = buy_raw(50)
    r1 = receipt(lot, raw=25, finished=12, serial="D1")
    r2 = receipt(lot, raw=25, finished=12, serial="D2")
    price(r1)
    price(r2)
    return show("بعد تسعير إذنين")


def main():
    for name, fn in (("A: إذن غير مسعّر ← تحويل ← تسعير", case_a),
                     ("B: تحويل ← إذن ← تسعير", case_b),
                     ("C: إذن غير مسعّر ← مرتجع خام ← تسعير", case_c),
                     ("D: إذنين على نفس اللوط", case_d)):
        fresh()
        print(name)
        try:
            diff = fn()
        except Exception as ex:                        # noqa: BLE001
            print("   استثناء:", type(ex).__name__, ex)
            continue
        print("   ==>", "FAIL" if diff else "PASS")


if __name__ == "__main__":
    main()
