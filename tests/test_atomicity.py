"""المستند بيتحفظ كوحدة واحدة: أي خطأ في النص ما بيسيبش نص مستند مرحّل.

مراجعة 25 ديسمبر، بند 1: account() كانت بتستدعي db.query اللي بتعمل commit
وسط المعاملة، فلما حساب التكلفة 5100 يكون موقوف كانت الفاتورة وخصم المخزون
وقيد الإيراد بيتحفظوا، وقيد التكلفة بس هو اللي بيرجع.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import auth, db, demo_seed
from app.errors import BusinessError
from app.services import accounting, context, purchases, sales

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
CUS = db.query("SELECT id FROM customers ORDER BY id LIMIT 1")[0]["id"]

# ---------- 1) db.query جوه معاملة مفتوحة ما بتحفظش ----------
try:
    with db.transaction() as cur:
        cur.execute("INSERT INTO colors(name) VALUES ('لون-ذرّي-اختبار')")
        db.query("SELECT 1")
        raise RuntimeError("تراجع مقصود")
except RuntimeError:
    pass
left = db.query("SELECT count(*) AS n FROM colors WHERE name = 'لون-ذرّي-اختبار'")[0]["n"]
check("db.query جوه معاملة ما بتحفظش الشغل اللي قبلها", left == 0, left)

# ---------- 2) بيع بيفشل في نصه ما بيسيبش أثر ----------
p = purchases.create_purchase("ready", TODAY, 1, WH, "ATOM-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 50, "count_tops": 5,
     "price": 100, "sale_price": 150}])
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
               (p["doc_id"],))[0]["lot_id"]
before = str(db.query("SELECT kilos FROM stock_balances WHERE lot_id = %s",
                      (lot,))[0]["kilos"])

db.query("UPDATE accounts SET active = FALSE WHERE code = %s", (accounting.COGS,))
err = None
try:
    sales.create_sale(TODAY, CUS, None, "cash", "ATOM-S1", "", [
        {"lot_id": lot, "kilos": 5, "count_tops": 1}], warehouse_id=WH)
except BusinessError as ex:
    err = ex
db.query("UPDATE accounts SET active = TRUE WHERE code = %s", (accounting.COGS,))

check("البيع بيفشل لما حساب التكلفة موقوف", err is not None, err)
check("مفيش فاتورة اتحفظت",
      db.query("SELECT count(*) AS n FROM sales_invoices WHERE serial = 'ATOM-S1'")[0]["n"] == 0)
check("مفيش سطر فاتورة اتحفظ",
      db.query("SELECT count(*) AS n FROM sales_invoice_lines l JOIN sales_invoices i "
               "ON i.id = l.doc_id WHERE i.serial = 'ATOM-S1'")[0]["n"] == 0)
after = str(db.query("SELECT kilos FROM stock_balances WHERE lot_id = %s",
                     (lot,))[0]["kilos"])
check("المخزون زي ما هو", after == before, (before, after))
check("مفيش قيد إيراد ولا تكلفة اتحفظ",
      db.query("SELECT count(*) AS n FROM journal_entries WHERE description LIKE %s",
               ("%ATOM-S1%",))[0]["n"] == 0)

# ---------- 3) معاملة جوه معاملة: الحفظ على الخارجية بس ----------
try:
    with db.transaction() as cur:
        cur.execute("INSERT INTO colors(name) VALUES ('لون-متداخل-اختبار')")
        with db.transaction() as inner:
            inner.execute("INSERT INTO colors(name) VALUES ('لون-متداخل-2')")
        raise RuntimeError("تراجع مقصود")
except RuntimeError:
    pass
n = db.query("SELECT count(*) AS n FROM colors WHERE name LIKE 'لون-متداخل%'")[0]["n"]
check("المعاملة الداخلية ما بتحفظش لوحدها", n == 0, n)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات الحفظ كوحدة واحدة نجحت.")
