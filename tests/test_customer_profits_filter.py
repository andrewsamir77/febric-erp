"""فلتر العميل في تقرير «أرباح العملاء»: يرجّع العميل المختار بس.

قبل الإصلاح: شرط الفلتر كان ملزوق على الجزء التاني من OR من غير قوسين
(`WHERE (s.k <> 0 OR s.v <> 0 AND c.id = %s)`)، فالفلتر كان بيعدّي كل عميل
ليه كيلو أو قيمة، ويطلع أرقام عملاء تانيين تحت اسم عميل واحد.

المتوقع بعد الإصلاح: الفلتر يرجّع صف واحد بالعميل المختار وأرقامه هو،
والإجمالي = صف العميل ده.
"""
import os
import sys
from decimal import Decimal

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import auth, db                                          # noqa: E402
from app.services import context, extra_reports, purchases, sales, pricing  # noqa: E402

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


def buy_ready(kilos, price):
    p = purchases.create_purchase("ready", "2026-01-02", 1, 1, "P", "",
                                  [{"product_id": 1, "color_id": 1, "kilos": D(str(kilos)),
                                    "count_tops": 2}])
    purchases.set_prices(p["doc_id"], {r["id"]: price
                                       for r in purchases.lines_with_ids(p["doc_id"])})
    lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                   (p["doc_id"],))[0]["lot_id"]
    pricing.set_lot_sale_price(lot, "150")
    return lot


def sell(lot, date, customer, kilos, price):
    return sales.create_sale(date, customer, 1, "credit", "S", "",
                             [{"lot_id": lot, "kilos": D(str(kilos)), "count_tops": 1,
                               "price": D(str(price))}],
                             warehouse_id=1)


def main():
    fresh()
    lot = buy_ready(100, "50")
    sell(lot, "2026-01-10", 1, 20, 120)     # محل الأناقة: 2,400
    sell(lot, "2026-01-12", 2, 5, 150)      # توكيل الحرير: 750

    all_rows = extra_reports.customer_profits("2026-01-01", "2026-01-31")["rows"]
    check("التقرير من غير فلتر فيه العميلين", len(all_rows) == 2, all_rows)

    c1 = extra_reports.customer_profits("2026-01-01", "2026-01-31", customer_id=1)
    c2 = extra_reports.customer_profits("2026-01-01", "2026-01-31", customer_id=2)
    check("فلتر العميل 1: صف واحد", len(c1["rows"]) == 1, c1["rows"])
    check("فلتر العميل 1: العميل الصح", c1["rows"] and c1["rows"][0][0] == "محل الأناقة",
          c1["rows"])
    check("فلتر العميل 1: القيمة 2,400", c1["rows"] and D(str(c1["rows"][0][2])) == D("2400"),
          c1["rows"][0][2] if c1["rows"] else None)
    check("فلتر العميل 2: صف واحد بالعميل التاني",
          len(c2["rows"]) == 1 and c2["rows"][0][0] == "توكيل الحرير", c2["rows"])
    check("فلتر العميل 2: القيمة 750", c2["rows"] and D(str(c2["rows"][0][2])) == D("750"),
          c2["rows"][0][2] if c2["rows"] else None)
    check("إجمالي المفلتر = صف العميل", c2["totals"] and D(str(c2["totals"][2])) == D("750"),
          c2["totals"])
    check("الكيلو في المفلتر 5", c2["rows"] and D(str(c2["rows"][0][1])) == D("5"),
          c2["rows"][0][1] if c2["rows"] else None)

    # عميل ليه مرتجع بس من غير بيع في الفترة: لسه بيظهر لو الفلتر بتاعه
    c4 = extra_reports.customer_profits("2026-01-01", "2026-01-31", customer_id=4)
    check("عميل من غير حركة: مفيش صفوف", c4["rows"] == [], c4["rows"])

    print()
    print("%d checks, %d failed" % (checks, len(fails)))
    if fails:
        for f in fails:
            print("FAILED:", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
