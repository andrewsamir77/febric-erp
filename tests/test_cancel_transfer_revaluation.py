"""إلغاء تحويل مخازن بعد إعادة تقييم الأصل: قيمة المخزون لازم تفضل مطابقة.

السيناريو (أقل خطوات):
 1) شراء جاهز 10 كجم × 50 في المخزن 1.
 2) تحويل 3 كجم للمخزن 2 (لوط فرعي بتكلفة 50).
 3) إعادة تقييم الأصل إلى 60 (الكيلو اللي في المخزن 1 بس).
 4) إلغاء التحويل — اللوط الفرعي بيرجع جوه الأصل، والكيلو الراجع بياخد تكلفة
    الأصل 60، فقيمة المخزون تزيد 30.

المتوقع: الحساب 1300 يفضل مطابق لقيمة المخزون في التقارير. قبل الإصلاح كان
الفرق 30 جنيه لكل كيلو راجع (و60 في حالة تقييمين).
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


def diff():
    acc = D(str(accounting.account_balance("1300")))
    calc = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="ready"))))
    return acc, calc, acc - calc


def fresh():
    db.reset()
    db.query("DROP SCHEMA public CASCADE")
    db.query("CREATE SCHEMA public")
    db.init_schema()
    with open(os.path.join(REPO, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())
    context.set_user(auth.login("admin", "admin"))


def buy_ready(kilos=10, price="50", wh=1):
    p = purchases.create_purchase("ready", "2026-12-01", 1, wh, "P1", "",
                                  [{"product_id": 1, "color_id": 1, "kilos": kilos,
                                    "count_tops": 2}])
    purchases.set_prices(p["doc_id"], {r["id"]: price
                                       for r in purchases.lines_with_ids(p["doc_id"])})
    return db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                    (p["doc_id"],))[0]["lot_id"]


def transfer(lot, kilos="3", src=1, dst=2, tops=0):
    return transfers.create_warehouse_transfer("2026-12-02", src, dst, "T1", "",
                                               [{"lot_id": lot, "kilos": D(kilos),
                                                 "count_tops": tops}])


def main():
    # 1) تحويل ← إعادة تقييم ← إلغاء التحويل: بقى مرفوض بالترتيب (شوف
    #    test_cancel_transfer_after_revaluation_order.py)، فالاختبار ده بيغطي
    #    الترتيب المسموح: إعادة التقييم ← التحويل ← الإلغاء.
    fresh()
    lot = buy_ready()
    revaluation.create("2026-12-03", 1, "", [{"lot_id": lot, "new_cost": "60"}])
    tr = transfer(lot)
    acc, calc, d = diff()
    check("1) بعد إعادة التقييم والتحويل: 1300 مطابق", d == 0, (acc, calc))
    documents.cancel_document("transfers", tr["doc_id"], "اختبار")
    acc, calc, d = diff()
    check("1) بعد إلغاء التحويل: 1300 مطابق", d == 0, (acc, calc))
    check("1) قيمة المخزون 600 (10 كجم × 60)", calc == D("600.00"), calc)

    # 2) تقييمين ثم تحويل ثم إلغاء
    fresh()
    lot = buy_ready()
    revaluation.create("2026-12-03", 1, "", [{"lot_id": lot, "new_cost": "60"}])
    revaluation.create("2026-12-03", 1, "", [{"lot_id": lot, "new_cost": "70"}])
    tr = transfer(lot)
    documents.cancel_document("transfers", tr["doc_id"], "اختبار")
    acc, calc, d = diff()
    check("2) تقييمين ثم تحويل وإلغاء: 1300 مطابق", d == 0, (acc, calc))

    # 3) إعادة تقييم قبل التحويل (المسار القديم) — ما اتغيرش
    fresh()
    lot = buy_ready()
    revaluation.create("2026-12-03", 1, "", [{"lot_id": lot, "new_cost": "60"}])
    tr = transfer(lot)
    documents.cancel_document("transfers", tr["doc_id"], "اختبار")
    acc, calc, d = diff()
    check("3) تقييم قبل التحويل ثم إلغاء: 1300 مطابق", d == 0, (acc, calc))

    # 4) تحويل عادي من غير تقييم — ما اتغيرش
    fresh()
    lot = buy_ready()
    tr = transfer(lot)
    documents.cancel_document("transfers", tr["doc_id"], "اختبار")
    acc, calc, d = diff()
    check("4) تحويل عادي وإلغاء: 1300 مطابق", d == 0, (acc, calc))
    check("4) قيمة المخزون رجعت 500", calc == D("500.00"), calc)

    # 5) الحماية لسه شغالة: البضاعة اللي اتباعت من اللوط الفرعي تمنع الإلغاء
    fresh()
    lot = buy_ready()
    tr = transfer(lot, tops=1)
    sub = db.query("SELECT new_lot_id FROM transfer_lines WHERE doc_id = %s",
                   (tr["doc_id"],))[0]["new_lot_id"]
    from app.services import codes, pricing, sales
    tre = codes.save("treasuries", None, {"name": "خزينة اختبار", "kind": "cash"})
    pricing.set_lot_sale_price(sub, "120")
    sales.create_sale("2026-12-04", 1, None, "cash", "S1", "",
                      [{"lot_id": sub, "kilos": D("1"), "count_tops": 1}],
                      warehouse_id=2, treasury_id=tre)
    try:
        documents.cancel_document("transfers", tr["doc_id"], "اختبار")
        refused = False
    except BusinessError:
        refused = True
    check("5) البضاعة اتحركت: إلغاء التحويل لسه بيترفض", refused)

    print(f"checks={checks} fails={len(fails)}")
    if fails:
        print("FAILED: " + ", ".join(fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
