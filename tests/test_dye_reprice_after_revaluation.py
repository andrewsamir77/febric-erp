"""إعادة تسعير إذن استلام مصبغة بعد إعادة تقييم لوطه: مرفوضة، و1300 يفضل مطابق.

إعادة التقييم بتغيّر تكلفة اللوط من غير حركة مخزن، فحارس الحركة ما بيشوفهاش.
قبل الإصلاح: `dye.set_dye_prices` على إذن مسعّر كان بيتقبل بعد إعادة التقييم،
بيكتب التكلفة الجديدة على اللوط (وبيمسح فرق التقييم من التكلفة) و1300 بيفضل
فيه الفرق (2,200 في حالة العميل، و+400 لما إعادة التقييم تكون على جزء محوّل
لمخزن تاني).

المتوقع بعد الإصلاح: الرفض برسالة بتسمّي مستند إعادة التقييم، ولما إعادة
التقييم تتلغي التسعير يرجع مقبول و1300 مطابق.
"""
import os
import sys
from decimal import Decimal

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import auth, db                                          # noqa: E402
from app.errors import BusinessError                              # noqa: E402
from app.services import (accounting, context, documents, dye,     # noqa: E402
                          purchases, revaluation, stock_value, transfers)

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


def diff():
    acc = D(str(accounting.account_balance("1300")))
    calc = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="ready"))))
    return acc, calc, acc - calc


def receipt():
    """شراء خام 100×50 ثم استلام مصبغة مسعّر (جاهز 90، صباغة 10، تعبئة 1)."""
    p = purchases.create_purchase("raw", "2026-12-01", 1, 1, "R1", "",
                                  [{"product_id": 1, "kilos": 100, "count_tops": 10}])
    purchases.set_prices(p["doc_id"], {r["id"]: "50"
                                       for r in purchases.lines_with_ids(p["doc_id"])})
    lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                   (p["doc_id"],))[0]["lot_id"]
    rec = dye.create_dye_receipt("2026-12-03", 1, 1, "D1", "",
                                 [{"lot_id": lot, "raw_kilos": D("100"),
                                   "finished_kilos": D("90"), "count_tops": 9,
                                   "color_id": 1, "dye_price": "10",
                                   "pack_price": "1"}])
    doc_id = rec["doc_id"] if isinstance(rec, dict) else rec
    return doc_id, dye.lines_with_ids(doc_id)[0]


def reprice(doc_id, line_id, dye_p="20"):
    try:
        dye.set_dye_prices(doc_id, {line_id: {"dye_price": dye_p, "pack_price": "1"}})
        return True, ""
    except BusinessError as ex:
        return False, str(ex)


def main():
    # 0) الأساس: التسعير على إذن مسعّر من غير إعادة تقييم — مقبول و1300 مطابق
    fresh()
    doc_id, line = receipt()
    ok, msg = reprice(doc_id, line["id"])
    acc, calc, d = diff()
    check("0) إعادة التسعير من غير إعادة تقييم مقبولة", ok, msg)
    check("0) 1300 مطابق", d == 0, (acc, calc))
    check("0) التكلفة بقت 6,809", calc == D("6809.00"), calc)

    # 1) إعادة تقييم على لوط الإذن ثم إعادة تسعير: مرفوضة و1300 مطابق
    fresh()
    doc_id, line = receipt()
    revaluation.create("2026-12-05", 1, "", [{"lot_id": line["lot_id"],
                                              "new_cost": "100"}])
    acc, calc, d = diff()
    check("1) 1300 مطابق بعد إعادة التقييم", d == 0, (acc, calc))
    ok, msg = reprice(doc_id, line["id"])
    check("1) إعادة التسعير بعد إعادة التقييم مرفوضة", not ok, msg)
    check("1) الرسالة بتسمّي إعادة التقييم", "إعادة تقييم" in msg, msg)
    acc2, calc2, d2 = diff()
    check("1) 1300 مطابق بعد الرفض", d2 == 0, (acc2, calc2))
    check("1) التكلفة فضلت 100", calc2 == calc, (calc, calc2))

    # 2) إعادة تقييم على جزء محوّل لمخزن تاني: مرفوضة برضه
    fresh()
    doc_id, line = receipt()
    transfers.create_warehouse_transfer("2026-12-04", 1, 2, "T1", "",
                                        [{"lot_id": line["lot_id"],
                                          "kilos": D("40"), "count_tops": 4}])
    child = db.query(
        "SELECT id FROM lots WHERE parent_lot_id = %s AND warehouse_id = 2 "
        "AND kilos > 0 ORDER BY id LIMIT 1", (line["lot_id"],))
    check("2) التحويل عمل لوط فرعي", bool(child))
    if child:
        revaluation.create("2026-12-05", 2, "", [{"lot_id": child[0]["id"],
                                                  "new_cost": "150"}])
        acc, calc, d = diff()
        check("2) 1300 مطابق بعد إعادة تقييم الفرعي", d == 0, (acc, calc))
        ok, msg = reprice(doc_id, line["id"])
        check("2) التسعير مرفوض لما إعادة التقييم على الفرعي", not ok, msg)
        acc2, calc2, d2 = diff()
        check("2) 1300 مطابق بعد الرفض", d2 == 0, (acc2, calc2))

    # 3) بعد إلغاء إعادة التقييم: التسعير يرجع مقبول و1300 مطابق
    fresh()
    doc_id, line = receipt()
    rev = revaluation.create("2026-12-05", 1, "", [{"lot_id": line["lot_id"],
                                                   "new_cost": "100"}])
    rev_id = rev["doc_id"] if isinstance(rev, dict) else rev
    documents.cancel_document("revaluations", rev_id, "اختبار")
    ok, msg = reprice(doc_id, line["id"])
    check("3) بعد إلغاء إعادة التقييم التسعير اتقبل", ok, msg)
    acc, calc, d = diff()
    check("3) 1300 مطابق", d == 0, (acc, calc))
    check("3) التكلفة بقت 6,809", calc == D("6809.00"), calc)

    print()
    print("%d checks, %d failed" % (checks, len(fails)))
    if fails:
        for f in fails:
            print("FAILED:", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
