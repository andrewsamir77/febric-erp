"""إلغاء تحويل بعد إعادة تقييم الأصل: الترتيب إجباري، والرسالة واضحة.

السيناريو:
 1) شراء جاهز 10 كجم × 50.
 2) تحويل 3 كجم لمخزن تاني.
 3) إعادة تقييم الأصل إلى 60.
 4) إلغاء التحويل — قبل كده كان بيتقبل، وبعدها إعادة التقييم ما بقتش تتلغي خالص
    (حارسها بيشوف حركة مخزن بعدها)، فالمستخدم بيتعلق.

المتوقع بعد الإصلاح: إلغاء التحويل بيترفض برسالة بتقول الغِ إعادة التقييم الأول.
وبعد إلغاء إعادة التقييم، إلغاء التحويل بيشتغل و1300 يفضل مطابق.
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
    return db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                    (p["doc_id"],))[0]["lot_id"]


def transfer(lot, kilos="3", src=1, dst=2):
    return transfers.create_warehouse_transfer("2026-12-02", src, dst, "T1", "",
                                               [{"lot_id": lot, "kilos": D(kilos),
                                                 "count_tops": 0}])


def main():
    # 1) تحويل ← إعادة تقييم ← إلغاء التحويل: مرفوض برسالة
    fresh()
    lot = buy_ready()
    tr = transfer(lot)
    revaluation.create("2026-12-03", 1, "", [{"lot_id": lot, "new_cost": "60"}])
    msg = ""
    try:
        documents.cancel_document("transfers", tr["doc_id"], "اختبار")
        refused = False
    except BusinessError as ex:
        refused = True
        msg = str(ex)
    check("1) إلغاء التحويل قبل إعادة التقييم مرفوض", refused, msg)
    check("1) الرسالة بتقول الغِ إعادة التقييم الأول",
          "إعادة التقييم" in msg and "الأول" in msg, msg)
    acc, calc, d = diff()
    check("1) مفيش تغيير في 1300 بعد الرفض", d == 0, (acc, calc))

    # 2) بعد إلغاء إعادة التقييم، إلغاء التحويل بيشتغل و1300 مطابق
    fresh()
    lot = buy_ready()
    tr = transfer(lot)
    rev = revaluation.create("2026-12-03", 1, "", [{"lot_id": lot, "new_cost": "60"}])
    rev_id = rev["doc_id"] if isinstance(rev, dict) else rev
    documents.cancel_document("revaluations", rev_id, "اختبار")
    try:
        documents.cancel_document("transfers", tr["doc_id"], "اختبار")
        ok = True
    except BusinessError as ex:
        ok = False
        print("   ", ex)
    check("2) بعد إلغاء إعادة التقييم: إلغاء التحويل اتقبل", ok)
    acc, calc, d = diff()
    check("2) 1300 مطابق لقيمة المخزون", d == 0, (acc, calc))
    check("2) قيمة المخزون 500 (10 كجم × 50)", calc == D("500.00"), calc)

    # 3) تحويل عادي من غير إعادة تقييم: الإلغاء زي ما هو
    fresh()
    lot = buy_ready()
    tr = transfer(lot)
    documents.cancel_document("transfers", tr["doc_id"], "اختبار")
    acc, calc, d = diff()
    check("3) تحويل عادي وإلغاء: 1300 مطابق", d == 0, (acc, calc))

    # 4) إعادة تقييم قبل التحويل: الإلغاء مسموح (ما اتغيرش)
    fresh()
    lot = buy_ready()
    revaluation.create("2026-12-03", 1, "", [{"lot_id": lot, "new_cost": "60"}])
    tr = transfer(lot)
    try:
        documents.cancel_document("transfers", tr["doc_id"], "اختبار")
        ok = True
    except BusinessError as ex:
        ok = False
        print("   ", ex)
    check("4) إعادة تقييم قبل التحويل: الإلغاء مسموح", ok)
    acc, calc, d = diff()
    check("4) 1300 مطابق", d == 0, (acc, calc))

    print()
    print("%d checks, %d failed" % (checks, len(fails)))
    if fails:
        for f in fails:
            print("FAILED:", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
