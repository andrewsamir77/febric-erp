"""إعادة تسعير أمر شراء بعد إعادة تقييم اللوط: مرفوضة، و1300 يفضل مطابق.

إعادة التقييم بتغيّر تكلفة اللوط من غير حركة مخزن، فحارس lot_moved ما بيشوفهاش.
قبل الإصلاح: إعادة التسعير كانت بتتقبل، بتكتب فرق السعر في 1310/1300، وبت返
تكلفة اللوط للسعر الجديد فبتلغي فرق التقييم — فيبقى 1300 أعلى من قيمة المخزون
بمقدار فرق التقييم (1,500 جنيه في seed 1052).

المتوقع بعد الإصلاح: إعادة التسعير مرفوضة برسالة بتسمّي مستند إعادة التقييم،
وبعد إلغاء إعادة التقييم بقت مقبولة و1300 مطابق.
"""
import os
import sys
from decimal import Decimal

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import auth, db                                          # noqa: E402
from app.errors import BusinessError                              # noqa: E402
from app.services import (accounting, context, documents,         # noqa: E402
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


def buy_ready(kilos=10, price="50", wh=1):
    p = purchases.create_purchase("ready", "2026-12-01", 1, wh, "P1", "",
                                  [{"product_id": 1, "color_id": 1, "kilos": kilos,
                                    "count_tops": 2}])
    purchases.set_prices(p["doc_id"], {r["id"]: price
                                       for r in purchases.lines_with_ids(p["doc_id"])})
    lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                   (p["doc_id"],))[0]["lot_id"]
    return p["doc_id"], lot


def main():
    # 1) إعادة تقييم ثم إعادة تسعير: مرفوضة برسالة
    fresh()
    doc, lot = buy_ready(10, "50")
    revaluation.create("2026-12-03", 1, "", [{"lot_id": lot, "new_cost": "200"}])
    msg = ""
    try:
        purchases.set_prices(doc, {purchases.lines_with_ids(doc)[0]["id"]: "65"})
        refused = False
    except BusinessError as ex:
        refused = True
        msg = str(ex)
    check("1) إعادة التسعير بعد إعادة التقييم مرفوضة", refused, msg)
    check("1) الرسالة بتسمّي إعادة التقييم", "إعادة تقييم" in msg, msg)
    acc, calc, d = diff()
    check("1) 1300 مطابق بعد الرفض", d == 0, (acc, calc))
    check("1) التكلفة فضلت 200", calc == D("2000.00"), calc)

    # 2) بعد إلغاء إعادة التقييم: إعادة التسعير مقبولة و1300 مطابق
    fresh()
    doc, lot = buy_ready(10, "50")
    rev = revaluation.create("2026-12-03", 1, "", [{"lot_id": lot, "new_cost": "200"}])
    rev_id = rev["doc_id"] if isinstance(rev, dict) else rev
    documents.cancel_document("revaluations", rev_id, "اختبار")
    try:
        purchases.set_prices(doc, {purchases.lines_with_ids(doc)[0]["id"]: "65"})
        ok = True
    except BusinessError as ex:
        ok = False
        print("   ", ex)
    check("2) بعد إلغاء إعادة التقييم: التسعير اتقبل", ok)
    acc, calc, d = diff()
    check("2) 1300 مطابق", d == 0, (acc, calc))
    check("2) التكلفة بقت 650", calc == D("650.00"), calc)

    # 3) تحويل اللوط كله (حركة مخزن) ثم إعادة تسعير: مرفوضة زي أي حركة
    fresh()
    doc, lot = buy_ready(10, "50")
    transfers.create_warehouse_transfer("2026-12-02", 1, 2, "T1", "",
                                        [{"lot_id": lot, "kilos": D("10"),
                                          "count_tops": 2}])
    try:
        purchases.set_prices(doc, {purchases.lines_with_ids(doc)[0]["id"]: "65"})
        refused = False
    except BusinessError:
        refused = True
    check("3) بعد تحويل اللوط كله: التسعير مرفوض", refused)
    acc, calc, d = diff()
    check("3) 1300 مطابق بعد الرفض", d == 0, (acc, calc))
    check("3) قيمة المخزون فضلت 500", calc == D("500.00"), calc)

    print()
    print("%d checks, %d failed" % (checks, len(fails)))
    if fails:
        for f in fails:
            print("FAILED:", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
