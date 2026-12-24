"""اختبار الصلاحيات الأربعة: إضافة/تعديل/استفسار/إلغاء — بتتطبق في الخدمات نفسها."""
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.errors import NotAllowed
from app.services import (codes, context, documents, purchases, sales,
                          settings, users)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def refused(name, fn, *a, **k):
    try:
        fn(*a, **k)
    except NotAllowed as ex:
        check(name, True, str(ex)[:60])
        return
    except Exception as ex:
        check(name, False, f"خطأ تاني: {ex}")
        return
    check(name, False, "اتنفذت وهي المفروض تترفض")


def allowed(name, fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception as ex:
        check(name, False, ex)
        return None


db.init_schema()
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not db.query("SELECT 1 FROM suppliers LIMIT 1"):
    with open(os.path.join(root, "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())

WH, SUP, CUS, REP = 1, 1, 1, 1
admin = auth.login("admin", "admin")
check("الدخول اشتغل", admin is not None)
context.set_user(admin)
check("المدير له كل الصلاحيات", admin.can("sales_invoice", "add")
      and admin.can("po_ready", "cancel") and admin.can("warehouses", "edit"))

# ---------- دور استفسار بس ----------
rid = users.create_role("دور استفسار بس")
users.save_role_full(rid, "دور استفسار بس", False,
                     [("sales_invoice", True, False, False, False)])
uid = users.save_user(None, "limited", "مستخدم محدود", rid, True, "123456")
lim = auth.login("limited", "123456")
check("المستخدم المحدود دخل", lim is not None)
context.set_user(lim)
check("عنده استفسار على فاتورة البيع", lim.can("sales_invoice", "inquire"))
check("ما عندوش إضافة على فاتورة البيع", not lim.can("sales_invoice", "add"))
check("ما عندوش أي صلاحية على المخازن", not lim.can("warehouses", "inquire"))

refused("البيع بيترفض من غير صلاحية إضافة", sales.create_sale,
        "2026-12-10", CUS, REP, "cash", "S-X", "", [
            {"lot_id": 1, "kilos": 1, "count_tops": 1, "price": 100}],
        warehouse_id=WH)
refused("الشراء بيترفض من غير صلاحية", purchases.create_purchase,
        "ready", "2026-12-10", SUP, WH, "P-X", "", [
            {"product_id": 1, "color_id": 1, "kilos": 10, "count_tops": 1, "price": 80}])
refused("حفظ كود بيترفض من غير صلاحية", codes.save, "suppliers", None, {"name": "مورد جديد"})

# ---------- صلاحية إلغاء بس ----------
rid2 = users.create_role("دور إلغاء بس")
users.save_role_full(rid2, "دور إلغاء بس", False,
                     [("sales_invoice", True, False, False, True)])
users.save_user(None, "canceller", "ملغي", rid2, True, "123456")
can = auth.login("canceller", "123456")
check("عنده إلغاء بس", can.can("sales_invoice", "cancel")
      and not can.can("sales_invoice", "add") and not can.can("sales_invoice", "edit"))

# ---------- من غير مستخدم: الخدمات بتشتغل (سكربتات واختبارات) ----------
context.set_user(None)
lot = allowed("شراء من غير مستخدم اشتغل", purchases.create_purchase,
              "ready", "2026-12-10", SUP, WH, "P-1", "", [
                  {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10,
                   "price": 80, "sale_price": 120}])
lot_id = db.query("SELECT id FROM lots ORDER BY id DESC LIMIT 1")[0]["id"]
sale = allowed("بيع من غير مستخدم اشتغل", sales.create_sale,
               "2026-12-11", CUS, REP, "cash", "S-1", "", [
                   {"lot_id": lot_id, "kilos": 10, "count_tops": 1, "price": 120}],
               warehouse_id=WH)
sale_id = db.query("SELECT id FROM sales_invoices ORDER BY id DESC LIMIT 1")[0]["id"]

# ---------- الإلغاء بالصلاحية ----------
context.set_user(can)
allowed("صاحب صلاحية الإلغاء بيلغي", documents.cancel_document,
        "sales_invoices", sale_id, "اختبار صلاحية")
check("الفاتورة بقت ملغية", db.query(
    "SELECT status, cancel_reason FROM sales_invoices WHERE id = %s", (sale_id,)
)[0]["status"] == "cancelled")
context.set_user(lim)
refused("اللي معاه استفسار بس ما يلغيش", documents.cancel_document,
        "sales_invoices", sale_id, "محاولة تانية")

# ---------- المدير ----------
context.set_user(admin)
check("المدير يقدر يلغي", admin.can("sales_invoice", "cancel"))
settings.set("company_name", "شركة اختبار")
check("الإعداد اتغير", settings.get("company_name") == "شركة اختبار")
try:
    settings.set("weight_decimals", "2")
    check("خانات الوزن مقفولة على 3", False)
except Exception as ex:
    check("خانات الوزن مقفولة على 3", "3" in str(ex), str(ex)[:50])

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
