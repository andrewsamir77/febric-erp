"""اختبار «يشوف الأسعار»: بيتطبق في الخدمات نفسها، مش بإخفاء عمود في الواجهة."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.services import context, lotcard, purchases, reports, sales, users

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not db.query("SELECT 1 FROM suppliers LIMIT 1"):
    with open(os.path.join(root, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())

WH, SUP, CUS, REP = 1, 1, 1, 1
admin = auth.login("admin", "admin")
context.set_user(admin)

purchases.create_purchase("ready", "2026-12-12", SUP, WH, "P-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10, "price": 80,
     "sale_price": 120}])
lot_id = db.query("SELECT id FROM lots ORDER BY id DESC LIMIT 1")[0]["id"]
sales.create_sale("2026-12-12", CUS, REP, "cash", "S-1", "", [
    {"lot_id": lot_id, "kilos": 10, "count_tops": 1, "price": 120}], warehouse_id=WH)
sale_id = db.query("SELECT id FROM sales_invoices ORDER BY id DESC LIMIT 1")[0]["id"]
purchase_id = db.query("SELECT id FROM purchases ORDER BY id DESC LIMIT 1")[0]["id"]

# ---------- المدير بيشوف كل حاجة ----------
st = reports.supplier_statement(SUP)
check("كشف المورد فيه مبالغ للمدير", any(r["amount"] is not None for r in st),
      [r["amount"] for r in st][:3])
facts = lotcard.lot_facts(lot_id)
check("كارت اللوط فيه تكلفة الكيلو للمدير", facts["cost_per_kg"] is not None,
      facts["cost_per_kg"])
pl = purchases.purchase_lines(purchase_id)
check("سطور الشراء فيها سعر للمدير", pl[0]["price"] is not None, pl[0]["price"])
sl = sales.sale_lines(sale_id)
check("سطور البيع فيها سعر للمدير", sl[0]["price"] is not None, sl[0]["price"])
check("آخر سعر بيع ظاهر للمدير", sales.last_price(CUS, lot_id) is not None)

# ---------- مستخدم من غير صلاحية الأسعار ----------
rid = users.create_role("أمين مخزن بلا أسعار")
users.save_role_full(rid, "أمين مخزن بلا أسعار", False,
                     [("po_ready", True, True, False, False),
                      ("sales_invoice", True, False, False, False),
                      ("lot_card", True, False, False, False),
                      ("reports", True, False, False, False)])
users.save_user(None, "keeper", "أمين مخزن", rid, True, "123456")
keeper = auth.login("keeper", "123456")
check("المستخدم دخل", keeper is not None)
check("ما عندوش صلاحية الأسعار", keeper.see_prices is False)
context.set_user(keeper)

st = reports.supplier_statement(SUP)
check("كشف المورد بلا مبالغ", all(r["amount"] is None for r in st),
      [r["amount"] for r in st][:3])
facts = lotcard.lot_facts(lot_id)
check("كارت اللوط بلا تكلفة كيلو", facts["cost_per_kg"] is None, facts["cost_per_kg"])
check("كارت اللوط لسه فيه الكميات", facts["kilos_available"] is not None,
      facts["kilos_available"])
pl = purchases.purchase_lines(purchase_id)
check("سطور الشراء بلا سعر", pl[0]["price"] is None, pl[0]["price"])
check("سطور الشراء لسه فيها الكيلو", pl[0]["kilos"] is not None, pl[0]["kilos"])
sl = sales.sale_lines(sale_id)
check("سطور البيع بلا سعر", sl[0]["price"] is None, sl[0]["price"])
check("آخر سعر بيع مخفي", sales.last_price(CUS, lot_id) is None)
docs = sales.sale_docs()
check("قايمة فواتير البيع بلا إجماليات", all(d.get("total") is None for d in docs),
      [d.get("total") for d in docs][:3])
cust = reports.customer_statement(CUS)
check("كشف العميل بلا مبالغ", all(r["total"] is None for r in cust),
      [r["total"] for r in cust][:3])

# ---------- صلاحية الأسعار لوحدها بتكفي ----------
users.save_role_full(rid, "أمين مخزن بلا أسعار", True,
                     [("po_ready", True, True, False, False)])
keeper2 = auth.login("keeper", "123456")
check("بعد ما نديله الصلاحية يشوف", keeper2.see_prices is True)
context.set_user(keeper2)
check("سطور الشراء رجعت فيها السعر",
      purchases.purchase_lines(purchase_id)[0]["price"] is not None)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
