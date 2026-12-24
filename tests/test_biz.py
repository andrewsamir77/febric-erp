import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
"""اختبار منطق المرتجعات ورصيد اللوط لكل مخزن على قاعدة بيانات حقيقية."""
import sys
from decimal import Decimal

from app import db, erp, returns
import os

db.init_schema()
if not db.query("SELECT 1 FROM suppliers LIMIT 1"):
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())

WH1, WH2, WH3 = 1, 2, 3          # الرئيسي / الفرع / الخام
SUP, CUS, DH = 1, 1, 1

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def stock(lot_id):
    rows = db.query("SELECT warehouse_id, kilos, count_tops FROM stock_balances "
                    "WHERE lot_id = %s ORDER BY warehouse_id", (lot_id,))
    return {r["warehouse_id"]: (Decimal(str(r["kilos"])), int(r["count_tops"]))
            for r in rows if Decimal(str(r["kilos"])) != 0 or int(r["count_tops"]) != 0}


def lot_total(lot_id):
    r = db.query("SELECT kilos_available, count_available FROM lots WHERE id = %s", (lot_id,))[0]
    return Decimal(str(r["kilos_available"])), int(r["count_available"])


def total_matches_rows(lot_id):
    s = stock(lot_id)
    tk = sum(v[0] for v in s.values()) if s else Decimal("0")
    tc = sum(v[1] for v in s.values()) if s else 0
    return (tk, tc) == lot_total(lot_id)


def err(fn, *a, **kw):
    try:
        fn(*a, **kw)
    except erp.BusinessError as ex:
        return str(ex)
    return None


# ---------- تجهيز: شراء جاهز يدخل المخزن الرئيسي ----------
p1 = erp.create_purchase("ready", "2026-12-10", SUP, WH1, "INV-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10, "price": 50,
     "sale_price": 70}])
lot_ready = db.query("SELECT id, lot_no FROM lots WHERE lot_no = 'P0001/1'")[0]
check("شراء جاهز بيعمل سطر رصيد في المخزن", stock(lot_ready["id"]) == {WH1: (Decimal("100.000"), 10)},
      stock(lot_ready["id"]))

# ---------- تجهيز: خام + استلام من المصبغة ----------
p2 = erp.create_purchase("raw", "2026-12-10", SUP, DH, "INV-2", "", [
    {"product_id": 2, "kilos": 100, "count_tops": 10, "price": 40}])
lot_raw = db.query("SELECT id, lot_no FROM lots WHERE lot_no = 'R0002/1'")[0]
check("الخام مالوش رصيد في أي مخزن", stock(lot_raw["id"]) == {}, stock(lot_raw["id"]))
erp.create_dye_receipt("2026-12-11", DH, WH1, "D-1", "", [
    {"lot_id": lot_raw["id"], "raw_kilos": 100, "finished_kilos": 90, "count_tops": 9,
     "dye_price": 10, "pack_price": 5}])
check("الاستلام من المصبغة بيعمل سطر رصيد في المخزن",
      stock(lot_raw["id"]) == {WH1: (Decimal("90.000"), 9)}, stock(lot_raw["id"]))

# ---------- بيع 30 كيلو من المخزن الرئيسي ----------
s1 = erp.create_sale("2026-12-12", CUS, 1, "cash", "S-1", "", [
    {"lot_id": lot_ready["id"], "kilos": 30, "count_tops": 3, "price": 70}], warehouse_id=WH1)
check("البيع بيخصم من رصيد المخزن", stock(lot_ready["id"]) == {WH1: (Decimal("70.000"), 7)},
      stock(lot_ready["id"]))

# ---------- قرار صاحب الشغل: بيع بعدد 0 مرفوض ----------
check("البيع بعدد 0 مرفوض (قرار صاحب الشغل)",
      err(erp.create_sale, "2026-12-12", CUS, 1, "cash", "S-0", "",
          [{"lot_id": lot_ready["id"], "kilos": 5, "count_tops": 0, "price": 70}],
          warehouse_id=WH1) is not None)

# ---------- اللوط مش في المخزن المختار: مرفوض ----------
check("البيع من مخزن تاني مرفوض",
      err(erp.create_sale, "2026-12-12", CUS, 1, "cash", "S-2", "",
          [{"lot_id": lot_ready["id"], "kilos": 5, "count_tops": 1, "price": 70}],
          warehouse_id=WH2) is not None)
listed = [r["id"] for r in erp.lots_for_sale(WH2)]
check("اللوط مش ظاهر في قايمة البيع بتاعة مخزن تاني", lot_ready["id"] not in listed, listed)

# ---------- الخام مايتباعش (قرار صاحب الشغل، 22 ديسمبر 2026) ----------
erp.create_purchase("raw", "2026-12-14", SUP, DH, "INV-RAW", "", [
    {"product_id": 2, "kilos": 50, "count_tops": 5, "price": 40}])
lot_raw_fresh = db.query("SELECT id, lot_no FROM lots WHERE stage = 'raw' "
                         "ORDER BY id DESC LIMIT 1")[0]
check("الخام لسه خام فعلًا",
      db.query("SELECT stage FROM lots WHERE id = %s", (lot_raw_fresh["id"],))[0]["stage"] == "raw")
check("الخام مش ظاهر في قايمة البيع في أي مخزن",
      all(lot_raw_fresh["id"] not in [r["id"] for r in erp.lots_for_sale(w)]
          for w in (WH1, WH2, WH3)),
      [r["lot_no"] for r in erp.lots_for_sale(WH1)])
check("بيع لوط خام مرفوض",
      err(erp.create_sale, "2026-12-14", CUS, 1, "cash", "S-RAW", "",
          [{"lot_id": lot_raw_fresh["id"], "kilos": 5, "count_tops": 1, "price": 70}],
          warehouse_id=WH1) is not None)
check("الجاهز اللي جاي من خام بيتباع عادي",
      lot_ready["id"] in [r["id"] for r in erp.lots_for_sale(WH1)])

# ---------- مرتجع من العميل في مخزن غير اللي اللوط خرج منه ----------
r1 = returns.create_customer_return("2026-12-13", CUS, 1, "RET-1", "", [
    {"lot_id": lot_ready["id"], "kilos": 10, "count_tops": 1, "price": 70}],
    warehouse_id=WH2)
check("مرتجع العميل بيعمل سطر رصيد في المخزن الجديد",
      stock(lot_ready["id"]) == {WH1: (Decimal("70.000"), 7), WH2: (Decimal("10.000"), 1)},
      stock(lot_ready["id"]))
check("إجمالي اللوط اتزود والهوية زي ما هي",
      lot_total(lot_ready["id"]) == (Decimal("80.000"), 8), lot_total(lot_ready["id"]))
check("مجموع سطور المخازن = إجمالي اللوط", total_matches_rows(lot_ready["id"]))
check("المخزن الأصلي ما اتغيرش", stock(lot_ready["id"])[WH1] == (Decimal("70.000"), 7))

# ---------- البيع من المخزن اللي رجع فيه ----------
erp.create_sale("2026-12-13", 2, 1, "cash", "S-3", "",
                [{"lot_id": lot_ready["id"], "kilos": 4, "count_tops": 1, "price": 70}],
                warehouse_id=WH2)
check("البيع من المخزن اللي فيه الرصيد شغال",
      stock(lot_ready["id"])[WH2] == (Decimal("6.000"), 0), stock(lot_ready["id"]))
check("المخزن التاني زي ما هو بعد البيع", stock(lot_ready["id"])[WH1] == (Decimal("70.000"), 7))

# ---------- مرتجع للمورد (جاهز) من المخزن اللي رجع فيه ----------
check("مرتجع مورد جاهز من مخزن مفيهوش اللوط مرفوض",
      err(returns.create_supplier_return, "ready", "2026-12-14", SUP, "RET-2", "", [
          {"lot_id": lot_ready["id"], "kilos": 1, "count_tops": 0}],
          warehouse_id=WH3) is not None)
check("قايمة مرتجع المورد الجاهز بتعرض اللوط في المخزن اللي فيه بس",
      [r["id"] for r in returns.lots_for_supplier_return("ready", SUP, WH2)] == [lot_ready["id"]]
      and returns.lots_for_supplier_return("ready", SUP, WH3) == [])
r2 = returns.create_supplier_return("ready", "2026-12-14", SUP, "RET-2", "", [
    {"lot_id": lot_ready["id"], "kilos": 5, "count_tops": 0}], warehouse_id=WH2)
check("مرتجع المورد الجاهز بيخصم من المخزن اللي اخترته",
      stock(lot_ready["id"]) == {WH1: (Decimal("70.000"), 7), WH2: (Decimal("1.000"), 0)},
      stock(lot_ready["id"]))
check("إجمالي اللوط اتخصم", lot_total(lot_ready["id"]) == (Decimal("71.000"), 7),
      lot_total(lot_ready["id"]))
check("مجموع سطور المخازن = إجمالي اللوط بعد الخصم", total_matches_rows(lot_ready["id"]))

# ---------- كشوف المخازن: الحركة في المخزن اللي حصلت فيه ----------
mv2 = erp.warehouse_movements(WH2)
kinds2 = [r["kind"] for r in mv2]
check("كشف المخزن التاني فيه مرتجع عميل داخل وبيع ومرتجع مورد",
      "مرتجع عميل" in kinds2 and "بيع" in kinds2 and "مرتجع مورد" in kinds2, kinds2)
st2 = {r["lot_no"]: Decimal(str(r["kilos_available"])) for r in erp.warehouse_stock(WH2)}
st1 = {r["lot_no"]: Decimal(str(r["kilos_available"])) for r in erp.warehouse_stock(WH1)}
check("أرصدة المخزن التاني بعد الحركة", st2.get("P0001/1") == Decimal("1.000"), st2)
check("أرصدة المخزن الرئيسي ما اتلمستش", st1.get("P0001/1") == Decimal("70.000"), st1)

# ---------- رصيد المخزن = مجموع الحركة ----------
for wh in (WH1, WH2):
    mv = erp.warehouse_movements(wh)
    net_k = sum(Decimal(str(r["k_in"] or 0)) - Decimal(str(r["k_out"] or 0)) for r in mv)
    stock_k = sum(Decimal(str(r["kilos_available"])) for r in erp.warehouse_stock(wh))
    check(f"كشف حركة المخزن {wh} مطابق لرصيده", net_k == stock_k, (net_k, stock_k))

# ---------- تحويل بين المخازن: كامل وجزئي ----------
returns.create_warehouse_transfer("2026-12-14", WH1, WH3, "T-1", "", [
    {"lot_id": lot_raw["id"], "kilos": 90, "count_tops": 9}])
check("تحويل اللوط كله بينقل الرصيد بنفس اللوط",
      stock(lot_raw["id"]) == {WH3: (Decimal("90.000"), 9)}, stock(lot_raw["id"]))
check("مجموع سطور المخازن = إجمالي اللوط بعد التحويل", total_matches_rows(lot_raw["id"]))
returns.create_warehouse_transfer("2026-12-14", WH1, WH2, "T-2", "", [
    {"lot_id": lot_ready["id"], "kilos": 20, "count_tops": 2}])
sub = db.query("SELECT id, lot_no FROM lots WHERE parent_lot_id = %s", (lot_ready["id"],))
check("التحويل الجزئي بيعمل لوط فرعي بسطر رصيد في المخزن الجديد",
      bool(sub) and stock(sub[0]["id"]) == {WH2: (Decimal("20.000"), 2)},
      [dict(r) for r in sub])
check("اللوط الأصلي اتخصم منه الجزء المنقول",
      stock(lot_ready["id"])[WH1] == (Decimal("50.000"), 5), stock(lot_ready["id"]))

# ---------- مرتجع خام للمورد ما بيلمسش المخازن ----------
raw2 = db.query("SELECT id FROM lots WHERE lot_no = 'R0004/1'")
p3 = erp.create_purchase("raw", "2026-12-14", SUP, DH, "INV-3", "", [
    {"product_id": 3, "kilos": 60, "count_tops": 6, "price": 30}])
lot_raw2 = db.query("SELECT id FROM lots WHERE lot_no = 'R0003/1'")[0]
before = stock(lot_raw2["id"])
returns.create_supplier_return("raw", "2026-12-15", SUP, "RET-3", "", [
    {"lot_id": lot_raw2["id"], "kilos": 10, "count_tops": 1}], dyehouse_id=DH)
check("المرتجع الخام ما بيعملش أي رصيد في المخازن", stock(lot_raw2["id"]) == before == {},
      stock(lot_raw2["id"]))

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
