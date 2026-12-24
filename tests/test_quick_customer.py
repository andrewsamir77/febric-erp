"""اختبار العميل المكتوب في الفاتورة/المرتجع (تعديل العميل رقم 8).

• تكتب الاسم في خانة العميل، ولو مش متسجل بيتسجل وقت الحفظ بالكود اللي تكتبه
  أو بكود جديد لو سبت الخانة فاضية.
• الاسم المتسجل بيتاخد كوده، مش بيتعمل عميل تاني بنفس الاسم.
• الكود المستخدم قبل كده لعميل تاني بيترفض برسالة واضحة.
• شاشة الفاتورة وشاشة مرتجع العميل: خانة العميل بتقبل اسم جديد (مش بترجّعه)،
  ومفيش نافذة ولا زر «عميل جديد».
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLineEdit

from app import auth, db, demo_seed, erp
from app.errors import BusinessError, ValidationError
from app.services import codes, context, purchases, returns, sales
from app.ui.returns_screens import CustomerReturnScreen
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


def cust(cid):
    rows = db.query("SELECT * FROM customers WHERE id = %s", (cid,))
    return rows[0] if rows else None


# ---------- 1) عميل جديد بكود مكتوب ----------
cid = codes.quick_customer("عميل الفاتورة", code="500")
check("العميل اتسجل بالكود اللي اتكتب", cid == 500, cid)
check("والاسم زي ما اتكتب", cust(500)["name"] == "عميل الفاتورة", cust(500))
check("والتليفون فاضي (يتعدل بعدين)", cust(500)["phone"] == "")

auto = codes.quick_customer("عميل بكود جديد")
check("الكود الجديد بعد كود مكتوب 500 مايتصادمش", auto > 500, auto)

# ---------- 2) اسم متسجل = نفس العميل ----------
again = codes.quick_customer("عميل الفاتورة", code="777")
check("الاسم المتسجل بيرجع كوده الأصلي", again == 500, again)
check("وما اتعملش عميل تاني بنفس الاسم",
      db.query("SELECT count(*) AS n FROM customers WHERE name = 'عميل الفاتورة'")[0]["n"] == 1)

# ---------- 3) كود مستخدم لعميل تاني ----------
try:
    codes.quick_customer("عميل بكود متعارض", code="500")
    check("الكود المستخدم بيترفض", False)
except BusinessError as ex:
    check("الكود المستخدم بيترفض", "مستخدم قبل كده" in str(ex), str(ex)[:60])

# ---------- 4) كود غلط واسم فاضي ----------
try:
    codes.quick_customer("عميل بكود نص", code="ABC")
    check("الكود اللي مش رقم بيترفض", False)
except ValidationError as ex:
    check("الكود اللي مش رقم بيترفض", "رقم" in str(ex), str(ex)[:40])
try:
    codes.quick_customer("   ")
    check("الاسم الفاضي بيترفض", False)
except ValidationError as ex:
    check("الاسم الفاضي بيترفض", "اسم العميل" in str(ex), str(ex)[:40])

# ---------- 5) حل العميل من الفاتورة ----------
new_id = sales.resolve_customer(None, "عميل جديد من الفاتورة", "600")
check("الفاتورة بتسجل عميل جديد بكوده", new_id == 600, new_id)
check("ومرجع لاسم متسجل بياخد نفس الكود",
      sales.resolve_customer(None, "عميل جديد من الفاتورة", "") == 600)
check("والمختار من القايمة زي ما هو", sales.resolve_customer(500, "أي كلام", "") == 500)
check("ومرجع العميل بيحل نفس الحكاية",
      returns.resolve_return_customer(None, "عميل المرتجع", "700") == 700)
try:
    sales.resolve_customer(None, "", "")
    check("فاتورة بلا عميل بتترفض", False)
except BusinessError as ex:
    check("فاتورة بلا عميل بتترفض", "اختار العميل" in str(ex), str(ex)[:40])

# ---------- 6) بيع فعلي للعميل الجديد ----------
purchases.create_purchase("ready", "2026-12-23", 1, 1, "P-QC2", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10}])
doc = db.query("SELECT id FROM purchases ORDER BY id DESC LIMIT 1")[0]["id"]
lns = purchases.lines_with_ids(doc)
purchases.set_prices(doc, {r["id"]: "80" for r in lns},
                     sale_prices={r["id"]: "120" for r in lns})
lot = db.query("SELECT id FROM lots WHERE lot_no LIKE 'P%' AND stage='ready' "
               "ORDER BY id DESC LIMIT 1")[0]["id"]
res = sales.create_sale("2026-12-23", new_id, None, "cash", "S-QC2", "", [
    {"lot_id": lot, "kilos": 5, "count_tops": 1, "price": "150"}], warehouse_id=1)
check("الفاتورة اتحفظت على العميل الجديد", res["total"] == 750, res["total"])

# ---------- 7) الشاشات ----------
app = QApplication.instance() or QApplication(sys.argv)
sc = SalesScreen(admin)
check("فاتورة البيع: مفيش زر عميل جديد", not hasattr(sc, "btn_new_customer"))
check("فاتورة البيع: خانة العميل بتقبل اسم جديد", sc.customer.allow_new)
sc.customer.lineEdit().setText("اسم مش متسجل خالص")
sc.customer._commit()
check("والاسم بيفضل مكتوب بعد الخروج من الخانة",
      sc.customer.currentText() == "اسم مش متسجل خالص", sc.customer.currentText())
check("وكود العميل خانة كتابة", isinstance(sc.customer_code, QLineEdit)
      and not sc.customer_code.isReadOnly())

cr = CustomerReturnScreen(admin)
check("مرتجع العميل: خانة العميل بتقبل اسم جديد", cr.customer.allow_new)
cr.customer.lineEdit().setText("اسم في المرتجع")
cr.customer._commit()
check("والاسم بيفضل مكتوب", cr.customer.currentText() == "اسم في المرتجع",
      cr.customer.currentText())

# ---------- 8) الشاشة بتحل العميل عند الحفظ ----------
sc.customer.lineEdit().setText("عميل من الشاشة")
sc.customer._commit()
sc.customer_code.setText("800")
cid_screen = sc.resolve_customer()
check("الشاشة بتسجل العميل بكوده عند الحفظ", cid_screen == 800, cid_screen)
check("وبتختاره في القايمة بعد كده", sc.customer.currentData() == 800,
      sc.customer.currentData())

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات العميل من جوه المستند نجحت.")
