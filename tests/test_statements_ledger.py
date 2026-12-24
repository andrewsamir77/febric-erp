"""كشوف الحساب من القيود: التحصيل والسداد والافتتاحي بتبان، والرصيد يطابق
دليل الحسابات.

مراجعة 25 ديسمبر، بند 24: كشف العميل كان فواتير ومرتجعات بس، فعميل سدد
بالكامل كان بيظهر مدينًا.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db, demo_seed
from app.services import (accounting, cash, codes, context, opening, purchases,
                          reports, sales)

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
tre = db.query("SELECT id FROM treasuries ORDER BY id LIMIT 1")
if tre:
    TRE = tre[0]["id"]
else:
    TRE = codes.save("treasuries", None, {"name": "خزينة الكشف", "kind": "cash"})

CUS = codes.save("customers", None, {"name": "عميل الكشف"})
SUP = codes.save("suppliers", None, {"name": "مورد الكشف"})

p = purchases.create_purchase("ready", TODAY, SUP, WH, "ST-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10,
     "price": 80, "sale_price": 150}])
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
               (p["doc_id"],))[0]["lot_id"]

sales.create_sale(TODAY, CUS, None, "credit", "ST-S1", "", [
    {"lot_id": lot, "kilos": 10, "count_tops": 1}], warehouse_id=WH)
rows = reports.customer_statement(CUS)
check("كشف العميل فيه الفاتورة", any(r["kind"] == "فاتورة بيع" for r in rows),
      [r["kind"] for r in rows])
check("ورصيد آخر السطر = 1,500",
      Decimal(str(rows[-1]["balance"])) == Decimal("1500.00"), rows[-1]["balance"])

cash.create_receipt(TODAY, CUS, "1500", "cash", TRE)
rows = reports.customer_statement(CUS)
kinds = [r["kind"] for r in rows]
check("سند التحصيل ظاهر في الكشف", "سند قبض" in kinds, kinds)
check("ورصيد العميل بقى صفر بعد السداد",
      Decimal(str(rows[-1]["balance"])) == Decimal("0.00"), rows[-1]["balance"])
check("وكشف العميل = دليل الحسابات",
      Decimal(str(rows[-1]["balance"]))
      == accounting.account_balance(f"{accounting.CUSTOMERS}-{CUS}"),
      (rows[-1]["balance"],
       accounting.account_balance(f"{accounting.CUSTOMERS}-{CUS}")))

srows = reports.supplier_statement(SUP)
check("كشف المورد فيه الشراء", any(r["kind"] == "شراء" for r in srows),
      [r["kind"] for r in srows])
check("ورصيد المورد 8,000 قبل السداد",
      Decimal(str(srows[-1]["balance"])) == Decimal("8000.00"), srows[-1]["balance"])
cash.create_payment(TODAY, "supplier", SUP, "8000", "cash", TRE)
srows = reports.supplier_statement(SUP)
check("سند الصرف ظاهر في كشف المورد",
      "سند صرف" in [r["kind"] for r in srows], [r["kind"] for r in srows])
check("ورصيد المورد صفر بعد السداد",
      Decimal(str(srows[-1]["balance"])) == Decimal("0.00"), srows[-1]["balance"])
check("وكشف المورد = دليل الحسابات",
      Decimal(str(srows[-1]["balance"]))
      == accounting.account_balance(f"{accounting.SUPPLIERS}-{SUP}"),
      (srows[-1]["balance"],
       accounting.account_balance(f"{accounting.SUPPLIERS}-{SUP}")))

CUS2 = codes.save("customers", None, {"name": "عميل افتتاحي للكشف"})
opening.save_opening("customers", "2026-12-01", [{"ref_id": CUS2, "amount": "700"}])
orows = reports.customer_statement(CUS2)
check("الرصيد الافتتاحي ظاهر في الكشف",
      any(r["kind"] == "رصيد افتتاحي" for r in orows), [r["kind"] for r in orows])
check("ورصيده 700", Decimal(str(orows[-1]["balance"])) == Decimal("700.00"),
      orows[-1]["balance"])

DH = codes.save("dyehouses", None, {"name": "مصبغة الكشف"})
dye_rows = reports.dyehouse_account(DH)
check("كشف حساب المصبغة شغال", isinstance(dye_rows, list), type(dye_rows))

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات كشوف الحساب نجحت.")
