"""اختبار اللون ما يتكتبش على اللوط إلا لما الإذن يتسجل (تعديل العميل رقم 3).

• الشراء الخام مالوش لون.
• استلام مصبغة من غير أجور: اللوط بيفضل خام عند المصبغة ومن غير لون،
  واللون محفوظ على سطر الاستلام.
• مرتجع المورد خام مايعرضش أي لوط عليه لون.
• التسعير بعدين بيسجّل اللوط مصبوغ باللون اللي على السطر.
• الاستلام الجزئي: الباقي عند المصبغة يفضل خام من غير لون.
• شاشة تعديل بيانات اللوط بترفض تحط لون على لوط خام.
• ترقية 028 بتنقل اللون القديم من اللوط لسطر الاستلام وتنضّف اللوط الخام.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db, demo_seed
from app.errors import BusinessError
from app.repos import returns
from app.services import codes, context, dye, purchases, small_ops

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
demo_seed.seed()
context.set_user(auth.login("admin", "admin"))
TODAY = "2026-12-20"


def lot_row(lot_id):
    return db.query("SELECT * FROM lots WHERE id = %s", (lot_id,))[0]


def new_raw(kilos=100, tops=10, price="50"):
    purchases.create_purchase("raw", TODAY, 1, 1, "R-ACC", "", [
        {"product_id": 1, "kilos": kilos, "count_tops": tops}])
    doc = db.query("SELECT id FROM purchases ORDER BY id DESC LIMIT 1")[0]["id"]
    if price:
        lns = purchases.lines_with_ids(doc)
        purchases.set_prices(doc, {r["id"]: price for r in lns})
    return db.query("SELECT id FROM lots WHERE lot_no LIKE 'R%' AND stage = 'raw' "
                    "ORDER BY id DESC LIMIT 1")[0]["id"]


# ---------- 1) الشراء الخام من غير لون ----------
L1 = new_raw()
check("الشراء الخام بيعمل لوط من غير لون", lot_row(L1)["color_id"] is None,
      lot_row(L1)["color_id"])

# ---------- 2) استلام بدون أجور ----------
rec = dye.create_dye_receipt(TODAY, 1, 1, "D-ACC", "", [
    {"lot_id": L1, "raw_kilos": 100, "finished_kilos": 60, "count_tops": 10,
     "color_id": 1}])
after = lot_row(L1)
check("الاستلام غير المسعّر بيسيب اللوط خام", after["stage"] == "raw", after["stage"])
check("وما بيكتبش اللون على اللوط", after["color_id"] is None, after["color_id"])
line = db.query("SELECT * FROM dye_receipt_lines WHERE doc_id = %s", (rec["doc_id"],))[0]
check("اللون محفوظ على سطر الاستلام", line["color_id"] == 1, line["color_id"])
shown = dye.dye_lines(rec["doc_id"])[0]
check("وسطر الاستلام بيعرض اللون", shown["color"] == "أبيض", shown["color"])

# ---------- 3) مرتجع المورد خام ----------
rows = returns.lots_for_supplier_return("raw", 1)
mine = [r for r in rows if r["id"] == L1]
check("اللوط لسه ظاهر في مرتجع المورد خام", len(mine) == 1, [r["lot_no"] for r in rows])
check("ومفيش أي لوط في المرتجع عليه لون",
      all(not r["color"] for r in rows), [(r["lot_no"], r["color"]) for r in rows])

# ---------- 4) التسعير بعدين ----------
dye.set_dye_prices(rec["doc_id"], {line["id"]: {"dye_price": "5", "pack_price": "1"}})
priced = lot_row(L1)
check("التسعير سجّل اللوط مصبوغ", priced["stage"] == "dyed", priced["stage"])
check("والتسعير كتب اللون على اللوط", priced["color_id"] == 1, priced["color_id"])
check("واللوط خرج من مرتجع الخام",
      not [r for r in returns.lots_for_supplier_return("raw", 1) if r["id"] == L1])

# ---------- 5) استلام جزئي مسعّر ----------
L2 = new_raw(200, 20)
rec2 = dye.create_dye_receipt(TODAY, 1, 1, "D-ACC2", "", [
    {"lot_id": L2, "raw_kilos": 200, "finished_kilos": 120, "count_tops": 12,
     "color_id": 2, "dye_price": "5", "pack_price": "1"}])
rem = db.query("SELECT id FROM lots WHERE parent_lot_id = %s", (L2,))
check("الاستلام الجزئي عمل لوط فرعي للباقي", len(rem) == 1, len(rem))
if rem:
    r = lot_row(rem[0]["id"])
    check("الباقي عند المصبغة خام", r["stage"] == "raw", r["stage"])
    check("والباقي من غير لون", r["color_id"] is None, r["color_id"])
main = lot_row(L2)
check("الجزء المستلم بقى مصبوغ", main["stage"] == "dyed", main["stage"])
check("والجزء المستلم واخد لونه", main["color_id"] == 2, main["color_id"])

# ---------- 6) تعديل بيانات اللوط ----------
L3 = new_raw(50, 5)
try:
    small_ops.update_lot(L3, 1, "", "")
    check("تعديل بيانات اللوط بيرفض لون على لوط خام", False)
except BusinessError as ex:
    check("تعديل بيانات اللوط بيرفض لون على لوط خام", "خام" in str(ex), str(ex)[:60])

# ---------- 7) ترقية 028 بتنضّف القديم ----------
db.query("ALTER TABLE lots DROP CONSTRAINT IF EXISTS lots_raw_no_color")
db.query("UPDATE lots SET color_id = 3 WHERE id = %s", (L3,))
d = dye.create_dye_receipt(TODAY, 1, 1, "D-ACC3", "", [
    {"lot_id": L3, "raw_kilos": 50, "finished_kilos": 30, "count_tops": 5,
     "color_id": 3}])
db.query("ALTER TABLE lots DROP CONSTRAINT IF EXISTS lots_raw_no_color")
db.query("UPDATE lots SET color_id = 3 WHERE id = %s", (L3,))   # زي البيانات القديمة
db.query("UPDATE dye_receipt_lines SET color_id = NULL WHERE doc_id = %s",
         (d["doc_id"],))
sql_text = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "app", "migrations", "028_dye_line_color.sql"),
                encoding="utf-8").read()
db.query(sql_text)
check("الترقية شالت اللون من اللوط الخام", lot_row(L3)["color_id"] is None,
      lot_row(L3)["color_id"])
back = db.query("SELECT color_id FROM dye_receipt_lines WHERE doc_id = %s",
                (d["doc_id"],))[0]
check("والترقية نقلت اللون لسطر الاستلام", back["color_id"] == 3, back["color_id"])
db.query(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "app", "migrations", "029_raw_lot_no_color.sql"),
              encoding="utf-8").read())
try:
    db.query("UPDATE lots SET color_id = 3 WHERE id = %s", (L3,))
    check("قاعدة البيانات بترفض لون على لوط خام", False)
except Exception as ex:
    check("قاعدة البيانات بترفض لون على لوط خام", "lots_raw_no_color" in str(ex),
          str(ex)[:60])

# ---------- تنظيف ----------
db.query("DELETE FROM dye_receipt_lines WHERE doc_id IN (%s,%s,%s)",
         (rec["doc_id"], rec2["doc_id"], d["doc_id"]))
db.query("DELETE FROM dye_receipts WHERE id IN (%s,%s,%s)",
         (rec["doc_id"], rec2["doc_id"], d["doc_id"]))

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات اللون والمرحلة نجحت.")
