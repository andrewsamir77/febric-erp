"""المستند الملغي ما بيظهرش في كشوف الحساب.

مراجعة 25 ديسمبر، بند 26: شراء ملغي كان بيفضل ظاهر في كشف المورد ضمن الإجمالي.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db, demo_seed
from app.services import codes, context, documents, purchases, reports, sales

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
demo_seed.seed()
context.set_user(auth.login("admin", "admin"))
WH = db.query("SELECT id FROM warehouses ORDER BY id LIMIT 1")[0]["id"]
CUS = codes.save("customers", None, {"name": "عميل الكشف الملغي"})
SUP = codes.save("suppliers", None, {"name": "مورد الكشف الملغي"})

p = purchases.create_purchase("ready", "2026-12-20", SUP, WH, "SC-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 10, "count_tops": 1,
     "price": 80, "sale_price": 150}])
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
               (p["doc_id"],))[0]["lot_id"]
p2 = purchases.create_purchase("ready", "2026-12-20", SUP, WH, "SC-2", "", [
    {"product_id": 1, "color_id": 1, "kilos": 30, "count_tops": 3,
     "price": 80, "sale_price": 150}])
lot2 = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                (p2["doc_id"],))[0]["lot_id"]
inv = sales.create_sale("2026-12-21", CUS, None, "credit", "SC-S1", "", [
    {"lot_id": lot2, "kilos": 5, "count_tops": 1}], warehouse_id=WH)

rows = reports.supplier_statement(SUP)
check("كشف المورد فيه الشراءين قبل الإلغاء", len(rows) == 2, len(rows))
check("ورصيده 3,200",
      Decimal(str(rows[-1]["balance"])) == Decimal("3200.00"), rows[-1]["balance"])

documents.cancel_document("purchases", p["doc_id"], "اختبار الإلغاء")
rows2 = reports.supplier_statement(SUP)
check("بعد الإلغاء الشراء الملغي اختفى والباقي فضل", len(rows2) == 1, rows2)
check("والرصيد بقى 2,400",
      Decimal(str(rows2[-1]["balance"])) == Decimal("2400.00"), rows2[-1]["balance"])
srows = reports.customer_statement(CUS)
check("وكشف العميل فيه الفاتورة", any(r["kind"] == "فاتورة بيع" for r in srows),
      [r["kind"] for r in srows])

documents.cancel_document("sales_invoices", inv["doc_id"], "اختبار الإلغاء")
srows2 = reports.customer_statement(CUS)
check("وبعد إلغاء الفاتورة الكشف فاضي", srows2 == [], srows2)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات الكشف بعد الإلغاء نجحت.")
