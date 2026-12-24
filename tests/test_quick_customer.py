"""اختبار تسجيل عميل جديد من داخل فاتورة البيع (تعديل العميل رقم 7-ج).

• بياخد الاسم والتليفون بس، وباقي البيانات تتعدل بعدين من شاشة العملاء.
• الاسم مطلوب، والتليفون اختياري.
• اسم موجود قبل كده بيترفض برسالة، مش بيتكرر.
• الفاتورة بتحفظ للعميل الجديد عادي، وكود العميل لسه موجود في الشاشة.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app import auth, db, demo_seed
from app.errors import BusinessError, ValidationError
from app.services import codes, context, purchases, sales
from app.ui.sales_screen import SalesScreen

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
demo_seed.seed()
admin = auth.login("admin", "admin")
context.set_user(admin)

# ---------- 1) إنشاء سريع ----------
cid = codes.quick_customer("عميل الفاتورة", "01000000000")
row = db.query("SELECT * FROM customers WHERE id = %s", (cid,))[0]
check("العميل اتسجل بالاسم", row["name"] == "عميل الفاتورة", row["name"])
check("والتليفون اتسجل", row["phone"] == "01000000000", row["phone"])
check("وحد الائتمان فاضي", row["credit_limit"] is None, row["credit_limit"])
check("وباين في قايمة العملاء",
      any(r["id"] == cid for r in codes.active("customers")))
check("ومعاه كود", row["id"] == cid)

# ---------- 2) التليفون اختياري ----------
cid2 = codes.quick_customer("عميل بلا تليفون")
check("التليفون اختياري", db.query("SELECT phone FROM customers WHERE id = %s",
                                  (cid2,))[0]["phone"] == "")

# ---------- 3) الاسم مطلوب ومش مكرر ----------
try:
    codes.quick_customer("   ")
    check("الاسم الفاضي بيترفض", False)
except ValidationError as ex:
    check("الاسم الفاضي بيترفض", "اسم العميل" in str(ex), str(ex)[:40])
try:
    codes.quick_customer("عميل الفاتورة", "011")
    check("الاسم المكرر بيترفض", False)
except BusinessError as ex:
    check("الاسم المكرر بيترفض", "موجود قبل كده" in str(ex), str(ex)[:50])

# ---------- 4) البيع للعميل الجديد ----------
purchases.create_purchase("ready", "2026-12-23", 1, 1, "P-QC", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10}])
doc = db.query("SELECT id FROM purchases ORDER BY id DESC LIMIT 1")[0]["id"]
lns = purchases.lines_with_ids(doc)
purchases.set_prices(doc, {r["id"]: "80" for r in lns})
lot = db.query("SELECT id FROM lots WHERE lot_no LIKE 'P%' AND stage='ready' "
               "ORDER BY id DESC LIMIT 1")[0]["id"]
res = sales.create_sale("2026-12-23", cid, None, "cash", "S-QC", "", [
    {"lot_id": lot, "kilos": 5, "count_tops": 1, "price": "150"}], warehouse_id=1)
check("الفاتورة اتحفظت للعميل الجديد", res["total"] == 750, res["total"])

# ---------- 5) الشاشة ----------
app = QApplication.instance() or QApplication(sys.argv)
scr = SalesScreen(admin)
check("الشاشة فيها زر عميل جديد", hasattr(scr, "btn_new_customer"))
check("وكود العميل لسه موجود", hasattr(scr, "customer_code"))
idx = scr.customer.findData(cid)
check("العميل الجديد باين في اختيار العملاء في الفاتورة", idx >= 0)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات العميل الجديد من الفاتورة نجحت.")
