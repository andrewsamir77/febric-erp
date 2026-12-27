"""إلغاء إذن استلام غير مسعّر ما يمسحش تكلفة الخام.

السيناريو (أقل خطوات):
 1) أمر شراء خام من غير تسعير.
 2) إذن استلام غير مسعّر على اللوط (سطر الإذن بيتسجل بـraw_price = NULL).
 3) تسعير أمر الشراء بعد كده.
 4) إلغاء إذن الاستلام.

المتوقع: اللوط يرجع خام عند المصبغة بنفس التكلفة (70)، والحساب 1310 يفضل
مطابق لقيمة الخام في التقارير. قبل الإصلاح كان اللوط بيرجع بتكلفة NULL،
قيمته تختفي من التقارير، و1310 يفضل فيه 7,000 جنيه.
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

fails = []
checks = 0
D = Decimal


def check(name, cond, extra=""):
    global checks
    checks += 1
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def raw_values():
    calc = D(str(stock_value.total_value(stock_value.lots_with_cost(stage="raw"))))
    acc = D(str(accounting.account_balance("1310")))
    return acc, calc


def main():
    db.init_schema()
    with open(os.path.join(REPO, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())
    context.set_user(auth.login("admin", "admin"))

    # 1) شراء خام من غير تسعير
    p = purchases.create_purchase("raw", "2026-12-01", 1, 1, "P1", "",
                                  [{"product_id": 1, "kilos": 100, "count_tops": 10}])
    lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                   (p["doc_id"],))[0]["lot_id"]

    # 2) إذن استلام غير مسعّر (raw_price على السطر = NULL)
    rec = dye.create_dye_receipt("2026-12-02", 1, 1, "D1", "",
                                 [{"lot_id": lot, "raw_kilos": D("100"),
                                   "finished_kilos": D("80"), "count_tops": 8,
                                   "color_id": 1}])
    line = db.query("SELECT raw_price FROM dye_receipt_lines WHERE doc_id = %s",
                    (rec["doc_id"],))[0]
    check("إذن غير مسعّر: raw_price على السطر فاضي", line["raw_price"] is None,
          line["raw_price"])

    # 3) تسعير أمر الشراء بعد إنشاء الإذن
    purchases.set_prices(p["doc_id"], {r["id"]: "70"
                                       for r in purchases.lines_with_ids(p["doc_id"])})
    acc, calc = raw_values()
    check("بعد التسعير: 1310 مطابق لقيمة الخام", acc == calc, (acc, calc))

    # 4) إلغاء إذن الاستلام
    documents.cancel_document("dye_receipts", rec["doc_id"], "اختبار")
    lot_row = db.query("SELECT stage, kilos, cost_per_kg, received FROM lots "
                       "WHERE id = %s", (lot,))[0]
    check("بعد الإلغاء: اللوط رجع خام", lot_row["stage"] == "raw", dict(lot_row))
    check("بعد الإلغاء: كيلو اللوط رجع 100", D(str(lot_row["kilos"])) == D("100"),
          lot_row["kilos"])
    check("بعد الإلغاء: تكلفة اللوط لسه 70 (مش NULL)",
          lot_row["cost_per_kg"] is not None
          and D(str(lot_row["cost_per_kg"])) == D("70"), lot_row["cost_per_kg"])
    acc, calc = raw_values()
    check("بعد الإلغاء: 1310 مطابق لقيمة الخام", acc == calc, (acc, calc))
    check("بعد الإلغاء: قيمة الخام 7,000", calc == D("7000.00"), calc)

    print(f"checks={checks} fails={len(fails)}")
    if fails:
        print("FAILED: " + ", ".join(fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
