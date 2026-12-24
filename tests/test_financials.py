"""اختبار القوائم المالية وتنبيهات الشاشة الرئيسية (§7.5 و§7.6)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import (alerts, cash, codes, context, financials, opening,
                          purchases, sales)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
admin = auth.login("admin", "admin")
context.set_user(admin)

# ---------- 1) حركة حقيقية: شراء + بيع + مصروف ----------
res = purchases.create_purchase("ready", "2026-12-10", 1, 1, "F-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10, "price": "80",
     "sale_price": "120"}])
lot_id = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s LIMIT 1",
                  (res["doc_id"],))[0]["lot_id"]
db.query("UPDATE lots SET cost_per_kg = 80, received = TRUE WHERE id = %s", (lot_id,))
t_id = codes.save("treasuries", None, {"name": "خزينة القوائم", "kind": "cash"})
sale = sales.create_sale("2026-12-11", 1, 1, "cash", "S-1", "",
                         [{"lot_id": lot_id, "kilos": 20, "count_tops": 2,
                           "price": 150}], warehouse_id=1)
sales.create_sale("2026-12-11", 1, 1, "credit", "S-2", "",
                  [{"lot_id": lot_id, "kilos": 10, "count_tops": 1, "price": 150}],
                  warehouse_id=1)
et = codes.save("expense_types", None, {"name": "كهرباء"})
cash.create_expense("2026-12-12", et, t_id, "500", "كهرباء ديسمبر")

# ---------- 2) ميزان المراجعة ----------
tb = financials.trial_balance("2026-12-01", "2026-12-31")
debit = sum(Decimal(str(r["debit"])) for r in tb)
credit = sum(Decimal(str(r["credit"])) for r in tb)
check("ميزان المراجعة متوازن", debit == credit, (debit, credit))
check("الميزان فيه سطور", len(tb) >= 5, len(tb))

# ---------- 3) قائمة الدخل ----------
inc = financials.income_statement("2026-12-01", "2026-12-31")
check("الإيرادات = 4500 (30 كيلو × 150)", Decimal(str(inc["revenue"])) == Decimal("4500.00"),
      inc["revenue"])
check("المصروفات = 2400 تكلفة + 500 كهرباء",
      Decimal(str(inc["expense"])) == Decimal("2900.00"), inc["expense"])
check("صافي الربح = 1600", Decimal(str(inc["profit"])) == Decimal("1600.00"), inc["profit"])

# ---------- 4) الميزانية العمومية ----------
bs = financials.balance_sheet("2026-12-31")
check("الميزانية متوازنة", bs["balanced"],
      (bs["assets"], bs["total_side"]))
check("الأصول = 9600 (خزينة 2500 + مخزون 5600 + عميل 1500)",
      Decimal(str(bs["assets"])) == Decimal("9600.00"), bs["assets"])
check("الخصوم 8000 (مستحق المورد) + ربح 1600 = الأصول",
      Decimal(str(bs["liabilities"])) == Decimal("8000.00"), bs["liabilities"])

# ---------- 5) التنبيهات ----------
db.query("UPDATE products SET min_kilos = 500 WHERE id = 1")
low = alerts.low_stock()
check("تنبيه الصنف اللي قرب يخلص", any(r["name"] for r in low), len(low))
db.query("UPDATE products SET min_kilos = 1 WHERE id = 1")
check("مفيش تنبيه لو الرصيد فوق الحد", not alerts.low_stock(), len(alerts.low_stock()))

cus = db.query("SELECT id FROM customers ORDER BY id LIMIT 1")[0]["id"]
db.query("UPDATE customers SET credit_limit = 100 WHERE id = %s", (cus,))
over = alerts.over_credit_limit()
check("تنبيه العميل اللي عدّى حد الائتمان", len(over) == 1, over)
db.query("UPDATE customers SET credit_limit = NULL WHERE id = %s", (cus,))
check("مفيش تنبيه لو الحد فاضي", not alerts.over_credit_limit())

cheque = cash.create_receipt("2026-12-12", cus, "1000", "cheque", None, None, "",
                             {"cheque_no": "999111", "bank": "مصر",
                              "received_on": "2026-12-12", "due_on": "2026-12-14",
                              "amount": "1000"})
due = alerts.cheques_due()
check("تنبيه الشيك المستحق", any(r["cheque_no"] == "999111" for r in due), due)

allx = alerts.all_alerts()
check("كل التنبيهات بترجع في قايمة واحدة", isinstance(allx, list), len(allx))

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
