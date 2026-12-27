"""إذن الاستلام الساري بيحجز الكيلو: تسعير متأخر + منع الحركات على نفس الكيلو.

القاعدة (قرار المالك 27 ديسمبر 2026): الكيلو اللي على إذن استلام ساري — مسعّر
أو لسه — محسوب مستهلك. أي مرتجع مورد، تحويل مصابغ، أو استلام تاني على نفس
الكيلو يترفض برسالة بتقول رقم الإذن.

وبالتالي التسعير المتأخر لازم يخصم من 1310 قيمة الكيلو اللي استهلكه الإذن بس،
والحساب يفضل مطابق لقيمة الخام في التقارير.
"""
import os
import sys
from decimal import Decimal

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import auth, db                                          # noqa: E402
from app.errors import BusinessError                              # noqa: E402
from app.services import (accounting, context, dye, purchases,    # noqa: E402
                          returns, stock_value, transfers)

fails = []
checks = 0
D = Decimal


def check(name, cond, extra=""):
    global checks
    checks += 1
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def setup():
    db.init_schema()
    with open(os.path.join(REPO, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())
    context.set_user(auth.login("admin", "admin"))


def raw_1310():
    calc = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="raw"))))
    acc = D(str(accounting.account_balance("1310")))
    return acc, calc


def buy_raw(kilos=50, price="52", dh=1, serial="P"):
    p = purchases.create_purchase("raw", "2026-12-01", 1, dh, serial, "",
                                  [{"product_id": 1, "kilos": kilos, "count_tops": 10}])
    purchases.set_prices(p["doc_id"], {r["id"]: price
                                       for r in purchases.lines_with_ids(p["doc_id"])})
    return db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                    (p["doc_id"],))[0]["lot_id"]


def receipt(lot, raw=50, finished=25, serial="D", dh=1, price=False):
    line = {"lot_id": lot, "raw_kilos": D(str(raw)),
            "finished_kilos": D(str(finished)), "count_tops": 2, "color_id": 1}
    if price:
        line["dye_price"] = "10"
        line["pack_price"] = "1"
    return dye.create_dye_receipt("2026-12-02", dh, 1, serial, "", [line])


def price_receipt(rec):
    lines = dye.lines_with_ids(rec["doc_id"])
    dye.set_dye_prices(rec["doc_id"], {lines[0]["id"]: {"dye_price": "10",
                                                        "pack_price": "1"}})


def refused(fn, must_contain=()):
    """بيرجع (اترفضت؟، نص الرسالة)."""
    try:
        fn()
    except BusinessError as ex:
        msg = str(ex)
        return all(part in msg for part in must_contain), msg
    return False, "اتقبلت"


def main():
    setup()

    # 1) استلام غير مسعّر ثم تسعير متأخر — 1310 لازم يفضل مطابق
    lot = buy_raw(serial="P1")
    rec = receipt(lot, serial="D1")
    acc, calc = raw_1310()
    check("1) قبل التسعير: 1310 مطابق لقيمة الخام", acc == calc, (acc, calc))
    price_receipt(rec)
    acc, calc = raw_1310()
    check("1) بعد التسعير المتأخر: 1310 مطابق لقيمة الخام", acc == calc, (acc, calc))
    stage = db.query("SELECT stage, received FROM lots WHERE id = %s", (lot,))[0]
    check("1) اللوط بقى مستلم وجاهز بعد التسعير",
          stage["stage"] in ("dyed", "ready") and stage["received"] is True, dict(stage))

    # 2) تحويل مصابغ على الكيلو المحجوز — يترفض ويسمّي الإذن
    lot = buy_raw(serial="P2")
    rec = receipt(lot, serial="D2")
    ok, msg = refused(lambda: transfers.create_dye_transfer(
        "2026-12-03", 1, 2, "T1", "",
        [{"lot_id": lot, "kilos": D("1"), "count_tops": 0}]),
        must_contain=(f"{rec['sys_no']}/D2",))
    check("2) تحويل مصابغ على كيلو محجوز يترفض ويسمّي الإذن", ok, msg)

    # 3) مرتجع مورد خام على الكيلو المحجوز — يترفض ويسمّي الإذن
    ok, msg = refused(lambda: returns.create_supplier_return(
        "raw", "2026-12-03", 1, "SR1", "",
        [{"lot_id": lot, "kilos": D("1"), "count_tops": 0}], dyehouse_id=1),
        must_contain=(f"{rec['sys_no']}/D2",))
    check("3) مرتجع مورد خام على كيلو محجوز يترفض ويسمّي الإذن", ok, msg)

    # 4) استلام تاني على نفس الكيلو — يترفض ويسمّي الإذن
    ok, msg = refused(lambda: receipt(lot, raw=1, finished=1, serial="D2b"),
                      must_contain=(f"{rec['sys_no']}/D2",))
    check("4) استلام تاني على نفس الكيلو يترفض ويسمّي الإذن", ok, msg)

    # 5) بعد إلغاء الإذن، التحويل يمشي تاني
    from app.services import documents
    documents.cancel_document("dye_receipts", rec["doc_id"], "اختبار")
    try:
        transfers.create_dye_transfer("2026-12-04", 1, 2, "T2", "",
                                      [{"lot_id": lot, "kilos": D("1"),
                                        "count_tops": 0}])
        ok2, msg2 = True, ""
    except BusinessError as ex:
        ok2, msg2 = False, str(ex)
    check("5) بعد إلغاء الإذن: التحويل يمشي", ok2, msg2)
    acc, calc = raw_1310()
    check("5) بعد إلغاء الإذن والتحويل: 1310 مطابق", acc == calc, (acc, calc))

    # 6) استلام جزئي: الباقي (لوط فرعي) يتحول عادي، والمحجوز ما يتحولش
    lot = buy_raw(serial="P3")
    rec = receipt(lot, raw=30, finished=15, serial="D3")
    rem = db.query("SELECT remainder_lot_id FROM dye_receipt_lines WHERE doc_id = %s",
                   (rec["doc_id"],))[0]["remainder_lot_id"]
    check("6) الاستلام الجزئي عمل لوط فرعي للباقي", rem is not None, rem)
    try:
        transfers.create_dye_transfer("2026-12-03", 1, 2, "T3", "",
                                      [{"lot_id": rem, "kilos": D("5"),
                                        "count_tops": 0}])
        ok3, msg3 = True, ""
    except BusinessError as ex:
        ok3, msg3 = False, str(ex)
    check("6) تحويل الباقي (مش المحجوز) يمشي", ok3, msg3)
    ok, msg = refused(lambda: transfers.create_dye_transfer(
        "2026-12-03", 1, 2, "T4", "",
        [{"lot_id": lot, "kilos": D("1"), "count_tops": 0}]),
        must_contain=(f"{rec['sys_no']}/D3",))
    check("6) تحويل الجزء المحجوز من نفس اللوط يترفض", ok, msg)

    # 7) استلام مسعّر من الأول: مفيش حجز، واللوط يبقى جاهز
    lot = buy_raw(serial="P4", dh=2)
    rec = receipt(lot, serial="D4", dh=2, price=True)
    acc, calc = raw_1310()
    check("7) استلام مسعّر من الأول: 1310 مطابق", acc == calc, (acc, calc))
    hold = db.query("SELECT count(*) AS n FROM dye_receipt_lines l "
                    "JOIN dye_receipts r ON r.id = l.doc_id "
                    "WHERE l.lot_id = %s AND r.status = 'posted' "
                    "AND l.stock_posted = FALSE", (lot,))[0]["n"]
    check("7) مفيش حجز متبقي على لوط اتسعّر", hold == 0, hold)

    print(f"checks={checks} fails={len(fails)}")
    if fails:
        print("FAILED: " + ", ".join(fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
