"""بند 14: البيع بأقل من التكلفة للمدير بس، بتحذير على الشاشة وسطر في التدقيق."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from decimal import Decimal

from app import auth, db
from app.services import codes, context, purchases, sales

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
SUP, DH, WH = 1, 1, 1

# ---------- بند 14: البيع بأقل من التكلفة ----------
p = purchases.create_purchase("ready", "2026-12-10", SUP, WH, "BC-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 20, "count_tops": 2,
     "price": 100, "sale_price": 80}])
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
               (p["doc_id"],))[0]["lot_id"]
cus = codes.save("customers", None, {"name": "عميل أقل من التكلفة"})
check("الشاشة بتطلع تحذير للسطر اللي تحت التكلفة",
      len(sales.below_cost_warning([{"lot_id": lot, "price": 80}])) == 1)
# المدير مسموح له، وبيسجل في التدقيق
r = sales.create_sale("2026-12-11", cus, None, "cash", "BC-S1", "", [
    {"lot_id": lot, "kilos": 5, "count_tops": 1, "price": 80}], warehouse_id=WH)
check("المدير يقدر يبيع بأقل من التكلفة", r["doc_id"] is not None)
audit_row = db.query("SELECT count(*) AS n FROM audit_log WHERE action = 'below_cost'")[0]
check("البيع بأقل من التكلفة اتسجل في التدقيق", audit_row["n"] >= 1, audit_row["n"])

# موظف مش مدير: بيترفض
from app.auth import hash_password
role = db.query("SELECT id FROM roles WHERE is_admin = FALSE ORDER BY id LIMIT 1")[0]["id"]
db.query("INSERT INTO users(username, full_name, password_hash, role_id) "
         "VALUES ('employee1', 'موظف', %s, %s)", (hash_password("1234"), role))
emp = auth.login("employee1", "1234")
if emp is not None:
    context.set_user(emp)
    try:
        sales.create_sale("2026-12-12", cus, None, "cash", "BC-S2", "", [
            {"lot_id": lot, "kilos": 2, "count_tops": 1, "price": 80}], warehouse_id=WH)
        check("غير المدير بيترفض", False)
    except Exception as ex:
        check("غير المدير بيترفض", "للمدير" in str(ex), str(ex)[:60])
    context.set_user(admin)
else:
    check("فيه مستخدم غير المدير للاختبار", False, "مفيش مستخدم تاني")

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات الخام والبيع بأقل من التكلفة نجحت.")
