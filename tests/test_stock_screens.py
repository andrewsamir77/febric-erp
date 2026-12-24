"""اختبار شاشات المخزن الستة (§15): رصيد باللوط / مجمّع / قيمة × جاهز وخام.

• رصيد الجاهز مايوريش الخام، والخام بيورّي اللي في المخزن واللي عند المصبغة.
• التجميع بيدمج اللوطات اللي بنفس الصنف واللون.
• القيمة = كيلو × تكلفة الكيلو، وحركة التكلفة بتجيب سطر الشراء.
• صلاحيات «استعلام المخزون» بتتنسخ للست شاشات في الترقية 027.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import context, stock_inquiry, stock_value
from app.screens import BY_KEY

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

admin = auth.login("admin", "admin")
context.set_user(admin)

WH = db.query("SELECT id FROM warehouses ORDER BY id LIMIT 1")[0]["id"]
DH = db.query("SELECT id FROM dyehouses ORDER BY id LIMIT 1")[0]["id"]
P = db.query("SELECT id FROM products ORDER BY id LIMIT 1")[0]["id"]
C = db.query("SELECT id FROM colors ORDER BY id LIMIT 1")[0]["id"]

# ---------- بيانات اختبار ----------
db.query("DELETE FROM stock_balances WHERE lot_id IN "
         "(SELECT id FROM lots WHERE lot_no LIKE 'TS-%')")
db.query("DELETE FROM lots WHERE lot_no LIKE 'TS-%'")


def lot(no, stage, cost, kilos, tops, warehouse=WH, received=True, dyehouse=None):
    lid = db.query(
        "INSERT INTO lots (lot_no, product_id, color_id, stage, kilos, count_tops, "
        "cost_per_kg, received, dyehouse_id, status) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'active') RETURNING id",
        (no, P, None if stage == "raw" else C, stage, kilos, tops, cost, received,
         dyehouse))[0]["id"]
    if warehouse:
        db.query("INSERT INTO stock_balances (lot_id, warehouse_id, kilos, count_tops) "
                 "VALUES (%s,%s,%s,%s)", (lid, warehouse, kilos, tops))
    return lid


L1 = lot("TS-1", "ready", 200, 100, 5)
L2 = lot("TS-2", "ready", 210, 50, 2)
L3 = lot("TS-3", "raw", 80, 30, 3)
L4 = lot("TS-4", "raw", 80, 250, 25, warehouse=None, received=False, dyehouse=DH)

# ---------- 1) رصيد الجاهز باللوط ----------
ready = stock_inquiry.rows_for("ready")
nos = {r["lot_no"] for r in ready}
check("الجاهز بيورّي لوطاته بس", nos == {"TS-1", "TS-2"}, nos)
t = stock_inquiry.totals(ready)
check("كيلو الجاهز صح", t["kilos"] == Decimal("150"), t["kilos"])
check("عدد الجاهز صح", t["count_tops"] == 7, t["count_tops"])
check("قيمة الجاهز صح", t["value"] == Decimal("30500"), t["value"])

# ---------- 2) رصيد الخام: المخزن + المصبغة ----------
raw = stock_inquiry.rows_for("raw")
raw_nos = {r["lot_no"] for r in raw}
check("الخام بيشمل اللي في المخزن واللي عند المصبغة",
      raw_nos == {"TS-3", "TS-4"}, raw_nos)
dye = [r for r in raw if r["lot_no"] == "TS-4"][0]
check("اللي عند المصبغة مكتوب عليه اسم المصبغة",
      str(dye["warehouse"]).startswith("مصبغة"), dye["warehouse"])
tr = stock_inquiry.totals(raw)
check("كيلو الخام = المخزن + المصبغة", tr["kilos"] == Decimal("280"), tr["kilos"])

# ---------- 3) الرصيد المجمّع ----------
groups = stock_inquiry.grouped(ready)
check("التجميع دمج اللوطين في سطر واحد", len(groups) == 1, len(groups))
check("المجمّع جمع الكيلو", groups[0]["kilos"] == Decimal("150"), groups[0]["kilos"])
check("المجمّع عدّ اللوطات", groups[0]["lots"] == 2, groups[0]["lots"])

# ---------- 4) قيمة المخزن ----------
val_ready = stock_value.lots_with_cost(None, "ready")
check("قيمة الجاهز: لوطين", len(val_ready) == 2, len(val_ready))
check("إجمالي قيمة الجاهز",
      stock_value.total_value(val_ready) == Decimal("30500"),
      stock_value.total_value(val_ready))
val_raw = stock_value.lots_with_cost(None, "raw")
check("قيمة الخام بتشمل اللي عند المصبغة", len(val_raw) == 2, len(val_raw))
check("إجمالي قيمة الخام",
      stock_value.total_value(val_raw) == Decimal("22400"),
      stock_value.total_value(val_raw))
row = [r for r in val_ready if r["lot_no"] == "TS-1"][0]
check("قيمة اللوط = كيلو × تكلفة", row["value"] == Decimal("20000"), row["value"])

# ---------- 5) حركة التكلفة ----------
db.query("INSERT INTO purchases (sys_no, serial, doc_date, kind, supplier_id, "
         "warehouse_id, status) "
         "VALUES (9901, 'A', CURRENT_DATE, 'ready', 1, %s, 'posted')", (WH,))
doc = db.query("SELECT id FROM purchases WHERE sys_no = 9901")[0]["id"]
db.query("INSERT INTO purchase_lines (doc_id, product_id, color_id, lot_id, kilos, "
         "count_tops, price) VALUES (%s,%s,%s,%s,%s,%s,%s)",
         (doc, P, C, L1, 100, 5, 200))
moves = stock_value.cost_movements(L1)
check("حركة التكلفة فيها سطر الشراء",
      any(m["source"] == "شراء" for m in moves), [m["source"] for m in moves])
check("سعر الكيلو في الحركة 200",
      [m["cost"] for m in moves if m["source"] == "شراء"][0] == Decimal("200"))

# ---------- 6) الشاشات مسجلة ----------
for key in ("stock_lot_ready", "stock_total_ready", "stock_value_ready",
            "stock_lot_raw", "stock_total_raw", "stock_value_raw"):
    check(f"الشاشة {key} مسجلة", key in BY_KEY)
check("«استعلام المخزون» القديمة مخفية", BY_KEY["stock_inquiry"].hidden)

# ---------- 7) الترقية 027 بتنسخ الصلاحيات ----------
role = db.query("INSERT INTO roles (name, is_admin, see_prices) "
                "VALUES ('دور اختبار المخزن', FALSE, TRUE) RETURNING id")[0]["id"]
db.query("INSERT INTO role_permissions (role_id, screen_key, can_view, can_inquire) "
         "VALUES (%s, 'stock_inquiry', TRUE, TRUE)", (role,))
with open(os.path.join(root, "app", "migrations", "027_stock_screens.sql"),
          encoding="utf-8") as f:
    db.query(f.read())
got = {r["screen_key"] for r in db.query(
    "SELECT screen_key FROM role_permissions WHERE role_id = %s AND can_inquire",
    (role,))}
check("الترقية نسخت الصلاحية للست شاشات",
      {"stock_lot_ready", "stock_total_ready", "stock_value_ready",
       "stock_lot_raw", "stock_total_raw", "stock_value_raw"} <= got, got)
db.query("DELETE FROM roles WHERE id = %s", (role,))

# ---------- تنظيف ----------
db.query("DELETE FROM purchase_lines WHERE doc_id = %s", (doc,))
db.query("DELETE FROM purchases WHERE id = %s", (doc,))
db.query("DELETE FROM stock_balances WHERE lot_id IN (%s,%s,%s,%s)",
         (L1, L2, L3, L4))
db.query("DELETE FROM lots WHERE id IN (%s,%s,%s,%s)", (L1, L2, L3, L4))

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات شاشات المخزن نجحت.")
