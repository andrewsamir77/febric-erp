"""التعديل والإلغاء المتكرر بيعكسوا الصافي بس، مش كل حركة قديمة.

مراجعة 25 ديسمبر، بند 7: reverse_for كانت بتعكس القيد اللي اتعكس قبل كده تاني،
و documents._reverse كانت بتعكس كل حركات المستند القديمة — فبيع واحد اتعدل
3 مرات كان بيخلي المخزون 160 بدل 70 ورصيد العميل 4,800 بدل 2,400.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db, demo_seed
from app.services import accounting, codes, context, documents, purchases, sales

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
demo_seed.seed()
context.set_user(auth.login("admin", "admin"))
TODAY = "2026-12-23"
WH = db.query("SELECT id FROM warehouses ORDER BY id LIMIT 1")[0]["id"]
CUS = codes.save("customers", None, {"name": "عميل العكس"})

p = purchases.create_purchase("ready", TODAY, 1, WH, "REV-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10,
     "price": 80, "sale_price": 150}])
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
               (p["doc_id"],))[0]["lot_id"]

line = [{"lot_id": lot, "kilos": 30, "count_tops": 3}]
sale = sales.create_sale(TODAY, CUS, None, "credit", "REV-S1", "", line, warehouse_id=WH)
for _ in range(3):
    documents.edit_sales_invoice(sale["doc_id"], TODAY, CUS, None, "credit", "REV-S1",
                                 "", line, warehouse_id=WH)

kilos = Decimal(str(db.query("SELECT kilos FROM stock_balances WHERE lot_id = %s",
                             (lot,))[0]["kilos"]))
check("بعد 3 تعديلات المخزون 70 كيلو (مش 160 ولا 40)", kilos == Decimal("70.000"), kilos)

total = Decimal(str(db.query("SELECT total FROM sales_invoices WHERE id = %s",
                            (sale["doc_id"],))[0]["total"]))
cust = accounting.account_balance(f"{accounting.CUSTOMERS}-{CUS}")
check("رصيد العميل = إجمالي الفاتورة مرة واحدة", cust == total, (cust, total))

rows = db.query(
    "SELECT count(*) AS n FROM journal_entries e WHERE e.source_type = 'sales_invoices' "
    "AND e.source_id = %s AND e.status = 'posted' AND e.reverses_id IS NULL "
    "AND NOT EXISTS (SELECT 1 FROM journal_entries r WHERE r.reverses_id = e.id)",
    (sale["doc_id"],))[0]["n"]
check("قيدين ساريين بس (إيراد + تكلفة)", rows == 2, rows)

# إلغاء بعد كل التعديلات: كل حاجة ترجع صفر
documents.cancel_document("sales_invoices", sale["doc_id"], "اختبار إلغاء")
kilos2 = Decimal(str(db.query("SELECT kilos FROM stock_balances WHERE lot_id = %s",
                              (lot,))[0]["kilos"]))
check("بعد الإلغاء المخزون رجع 100 كيلو", kilos2 == Decimal("100.000"), kilos2)
check("وبعد الإلغاء رصيد العميل صفر",
      accounting.account_balance(f"{accounting.CUSTOMERS}-{CUS}") == Decimal("0.00"))

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات العكس المتكرر نجحت.")
