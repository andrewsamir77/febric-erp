"""إعادة تسعير أمر شراء وفيه إذن استلام غير مسعّر: 1310 لازم يفضل مطابق.

السيناريو (أقل خطوات):
 1) شراء خام 100 كجم × 50 (مسعّر).
 2) إذن استلام غير مسعّر على نفس اللوط (خام 100، جاهز 90).
 3) إعادة تسعير أمر الشراء إلى 60.
 4) إما إلغاء الإذن، وإما تسعيره.

قبل الإصلاح: سطر الإذن كان بيحتفظ بسعر الخام القديم (50)، فإلغاء الإذن كان
بيرجّع اللوط بتكلفة 50 و1310 يفضل فيه 6,000 والخام قيمته 5,000؛ وتسعير الإذن
كان بيخصم 5,000 بس ويسيب 1,000 في 1310 من غير خام.

المتوقع: في الحالتين 1310 = قيمة الخام في التقارير.
والتسعير الأول لأمر الشراء والإذن لسه من غير سعر لازم يفضل شغال.
"""
import os
import sys
from decimal import Decimal

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import auth, db                                          # noqa: E402
from app.errors import BusinessError                              # noqa: E402
from app.services import (accounting, context, documents, dye,    # noqa: E402
                          purchases, stock_value)

fails = []
checks = 0
D = Decimal


def check(name, cond, extra=""):
    global checks
    checks += 1
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def fresh():
    db.reset()
    db.query("DROP SCHEMA public CASCADE")
    db.query("CREATE SCHEMA public")
    db.init_schema()
    with open(os.path.join(REPO, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())
    context.set_user(auth.login("admin", "admin"))


def state():
    acc = D(str(accounting.account_balance("1310")))
    raw = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="raw"))))
    ready = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="ready"))))
    return acc, raw, ready


def buy_raw(kilos=100, price="50"):
    p = purchases.create_purchase("raw", "2026-12-01", 1, 1, "R1", "",
                                  [{"product_id": 1, "kilos": kilos,
                                    "count_tops": 10}])
    purchases.set_prices(p["doc_id"], {r["id"]: price
                                       for r in purchases.lines_with_ids(p["doc_id"])})
    lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                   (p["doc_id"],))[0]["lot_id"]
    return p["doc_id"], lot


def unpriced_receipt(lot, raw="100", finished="90"):
    rec = dye.create_dye_receipt("2026-12-03", 1, 1, "D1", "",
                                 [{"lot_id": lot, "raw_kilos": D(raw),
                                   "finished_kilos": D(finished), "count_tops": 9,
                                   "color_id": 1}])
    return rec["doc_id"]


def main():
    # 1) إعادة تسعير الشراء ← إلغاء الإذن
    fresh()
    doc, lot = buy_raw()
    rid = unpriced_receipt(lot)
    purchases.set_prices(doc, {purchases.lines_with_ids(doc)[0]["id"]: "60"})
    acc, raw, ready = state()
    check("1) بعد إعادة التسعير: 1310 = 6,000", acc == D("6000.00"), acc)
    check("1) بعد إعادة التسعير: الخام = 6,000", raw == D("6000.00"), raw)
    documents.cancel_document("dye_receipts", rid, "اختبار")
    acc, raw, ready = state()
    check("1) بعد إلغاء الإذن: 1310 مطابق للخام", acc == raw, (acc, raw))
    check("1) بعد إلغاء الإذن: 1310 = 6,000", acc == D("6000.00"), acc)
    check("1) بعد إلغاء الإذن: الخام رجع 100 كجم بتكلفة 60", raw == D("6000.00"), raw)

    # 2) إعادة تسعير الشراء ← تسعير الإذن
    fresh()
    doc, lot = buy_raw()
    rid = unpriced_receipt(lot)
    purchases.set_prices(doc, {purchases.lines_with_ids(doc)[0]["id"]: "60"})
    line = dye.lines_with_ids(rid)[0]
    dye.set_dye_prices(rid, {line["id"]: {"dye_price": "10", "pack_price": "1"}})
    acc, raw, ready = state()
    check("2) بعد تسعير الإذن: 1310 = 0", acc == D("0.00"), acc)
    check("2) بعد تسعير الإذن: مفيش خام", raw == D("0"), raw)
    check("2) الجاهز = 100×60 + 90×10 + 9×1 = 6,909", ready == D("6909.00"), ready)

    # 3) التسعير الأول لأمر الشراء والإذن لسه من غير سعر — لازم يفضل شغال
    fresh()
    p = purchases.create_purchase("raw", "2026-12-01", 1, 1, "R2", "",
                                  [{"product_id": 1, "kilos": 100, "count_tops": 10}])
    lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                   (p["doc_id"],))[0]["lot_id"]
    rid = unpriced_receipt(lot)
    try:
        purchases.set_prices(p["doc_id"],
                             {purchases.lines_with_ids(p["doc_id"])[0]["id"]: "50"})
        ok = True
    except BusinessError as ex:
        ok = False
        print("   ", ex)
    check("3) التسعير الأول بيقبل والإذن لسه من غير سعر", ok)
    line = dye.lines_with_ids(rid)[0]
    dye.set_dye_prices(rid, {line["id"]: {"dye_price": "10", "pack_price": "1"}})
    acc, raw, ready = state()
    check("3) بعد تسعير الإذن: 1310 = 0", acc == D("0.00"), acc)
    check("3) الجاهز = 100×50 + 90×10 + 9×1 = 5,909", ready == D("5909.00"), ready)

    # 4) إذن اتسعّر بالفعل: إعادة تسعير الشراء لازم تفضل مرفوضة
    fresh()
    doc, lot = buy_raw()
    rid = unpriced_receipt(lot)
    line = dye.lines_with_ids(rid)[0]
    dye.set_dye_prices(rid, {line["id"]: {"dye_price": "10", "pack_price": "1"}})
    try:
        purchases.set_prices(doc, {purchases.lines_with_ids(doc)[0]["id"]: "70"})
        refused = False
    except BusinessError:
        refused = True
    check("4) إعادة تسعير شراء اتُصبغ خامه مرفوضة", refused)

    print()
    print("%d checks, %d failed" % (checks, len(fails)))
    if fails:
        for f in fails:
            print("FAILED:", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
