"""اختبار البيع بالعملات ومرتجعه (شاشتين 32 و33) وأسعار الصرف."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import date
from decimal import Decimal

from app import auth, db
from app.services import accounting, context, currency, purchases, selfcheck

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def bal(code):
    return Decimal(str(accounting.account_balance(code)))


def wh(lot_id, wh_id=1):
    rows = db.query("SELECT kilos FROM stock_balances WHERE lot_id = %s AND "
                    "warehouse_id = %s", (lot_id, wh_id))
    return Decimal(str(rows[0]["kilos"])) if rows else Decimal("0")


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
admin = auth.login("admin", "admin")
context.set_user(admin)

purchases.create_purchase("ready", "2026-12-10", 1, 1, "P-1", "",
                          [{"product_id": 1, "color_id": 1, "kilos": 300,
                            "count_tops": 30, "price": "80"}])
lot = db.query("SELECT id FROM lots WHERE lot_no = 'P0001/1'")[0]
usd = db.query("SELECT id FROM currencies WHERE code = 'USD'")[0]["id"]

# ---------- 1) أسعار الصرف ----------
currency.set_rate(date(2026, 12, 1), usd, Decimal("48.00"))
currency.set_rate(date(2026, 12, 15), usd, Decimal("48.50"))
check("سعر الصرف بيتجاب بتاريخ الفاتورة",
      currency.rate_on(usd, date(2026, 12, 16)) == Decimal("48.500000"),
      currency.rate_on(usd, date(2026, 12, 16)))
check("سعر الصرف قبل آخر سعر بيجيب اللي قبله",
      currency.rate_on(usd, date(2026, 12, 10)) == Decimal("48.000000"),
      currency.rate_on(usd, date(2026, 12, 10)))
try:
    currency.set_rate(date(2026, 12, 16), usd, Decimal("0"))
    check("سعر صرف صفر بيترفض", False)
except Exception as ex:
    check("سعر صرف صفر بيترفض", "أكبر من صفر" in str(ex), str(ex)[:50])

# ---------- 2) فاتورة بيع بالدولار ----------
base_cust = bal("1200-1")
base_rev = bal("4100")
res = currency.create_invoice("2026-12-16", 1, 1, 1, "credit", "C-1", "",
                              usd, Decimal("48.5"),
                              [{"lot_id": lot["id"], "kilos": Decimal("100"),
                                "count_tops": 10, "price": Decimal("5")}])
check("الفاتورة اتحفظت", res["doc_id"] is not None)
check("إجمالي العملة 500 دولار",
      Decimal(str(res["total_currency"])) == Decimal("500.00"), res["total_currency"])
check("الإجمالي بالجنيه 24,250",
      Decimal(str(res["total_egp"])) == Decimal("24250.00"), res["total_egp"])
check("العميل مدين 24,250", bal("1200-1") == base_cust + Decimal("24250.00"),
      (base_cust, bal("1200-1")))
check("الإيراد 24,250 (دائن)", bal("4100") == base_rev - Decimal("24250.00"),
      bal("4100"))
check("المخزون نقص 100 كيلو", wh(lot["id"]) == Decimal("200.000"), wh(lot["id"]))
line = currency.invoice_lines(res["doc_id"])[0]
check("السعر بالعملة 5 والجنيه 242.5",
      Decimal(str(line["price_currency"])) == Decimal("5.0000")
      and Decimal(str(line["price"])) == Decimal("242.5000"), dict(line))
inv = currency.invoices()[0]
check("الفاتورة في القايمة بالعملة وسعرها",
      inv["currency"] == "USD" and Decimal(str(inv["fx_rate"])) == Decimal("48.500000"),
      dict(inv))

# ---------- 3) الرفض ----------
try:
    currency.create_invoice("2026-12-16", 1, 1, 1, "credit", "", "", usd,
                            Decimal("0"),
                            [{"lot_id": lot["id"], "kilos": Decimal("1"),
                              "count_tops": 0, "price": Decimal("5")}])
    check("فاتورة بسعر صرف صفر بترفض", False)
except Exception as ex:
    check("فاتورة بسعر صرف صفر بترفض", "سعر الصرف" in str(ex), str(ex)[:50])
try:
    currency.create_invoice("2026-12-16", 1, 1, 1, "credit", "", "", None,
                            Decimal("48.5"),
                            [{"lot_id": lot["id"], "kilos": Decimal("1"),
                              "count_tops": 0, "price": Decimal("5")}])
    check("فاتورة من غير عملة بترفض", False)
except Exception as ex:
    check("فاتورة من غير عملة بترفض", "اختار العملة" in str(ex), str(ex)[:50])

# ---------- 4) المرتجع بسعر الفاتورة ----------
currency.set_rate(date(2026, 12, 18), usd, Decimal("52.00"))
base_cust = bal("1200-1")
ret = currency.create_return("2026-12-18", 1, res["doc_id"], 1, "R-1", "",
                             [{"lot_id": lot["id"], "kilos": Decimal("20"),
                               "count_tops": 2, "price": Decimal("5")}])
check("المرتجع اتحفظ", ret["doc_id"] is not None)
check("المرتجع بسعر صرف الفاتورة 48.5",
      Decimal(str(ret["rate"])) == Decimal("48.500000"), ret["rate"])
check("المرتجع 4,850 ج.م", Decimal(str(ret["total_egp"])) == Decimal("4850.00"),
      ret["total_egp"])
check("العميل اتخصم منه 4,850", bal("1200-1") == base_cust - Decimal("4850.00"),
      bal("1200-1"))
check("المخزون رجع 20 كيلو", wh(lot["id"]) == Decimal("220.000"), wh(lot["id"]))
try:
    currency.create_return("2026-12-18", 1, res["doc_id"], 1, "", "",
                           [{"lot_id": lot["id"], "kilos": Decimal("200"),
                             "count_tops": 20, "price": Decimal("5")}])
    check("مرتجع أكتر من المتبقي في الفاتورة بيترفض", False)
except Exception as ex:
    check("مرتجع أكتر من المتبقي في الفاتورة بيترفض", "الباقي للرجوع" in str(ex),
          str(ex)[:60])

# ---------- 5) مرتجع بلوط مش في الفاتورة ----------
purchases.create_purchase("ready", "2026-12-11", 1, 1, "P-2", "",
                          [{"product_id": 1, "color_id": 2, "kilos": 50,
                            "count_tops": 5, "price": "90"}])
other = db.query("SELECT id FROM lots WHERE lot_no = 'P0002/1'")[0]
try:
    currency.create_return("2026-12-18", 1, res["doc_id"], 1, "", "",
                           [{"lot_id": other["id"], "kilos": Decimal("1"),
                             "count_tops": 0, "price": Decimal("5")}])
    check("مرتجع بلوط مش في الفاتورة بيترفض", False)
except Exception as ex:
    check("مرتجع بلوط مش في الفاتورة بيترفض", "مش في الفاتورة" in str(ex),
          str(ex)[:60])

# ---------- 6) التوازن والفحص ----------
check("قايمة المرتجعات فيها المستند", len(currency.returns_list()) == 1,
      len(currency.returns_list()))
unbalanced = db.query(
    "SELECT e.id FROM journal_entries e JOIN journal_lines l ON l.entry_id = e.id "
    "GROUP BY e.id HAVING sum(l.debit) <> sum(l.credit)")
check("كل القيود متوازنة", not unbalanced, len(unbalanced))
ok, problems = selfcheck.run()
check("الفحص الذاتي سليم بعد البيع بالعملة", ok, problems[:3])

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
