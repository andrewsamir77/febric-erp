"""اختبار أساس استلام المصبغة (على الخام / على الجاهز) وتحويل الخام لاستكمال التجهيز (34)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import codes, context, dye, purchases, transfers

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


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

# خام 100 كيلو × 60
raw = purchases.create_purchase("raw", "2026-12-10", 1, 1, "R-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10}])
purchases.set_prices(raw["doc_id"],
                     {r["id"]: "60" for r in purchases.lines_with_ids(raw["doc_id"])})
lot = db.query("SELECT id FROM lots WHERE lot_no = %s",
               ("R%04d/1" % raw["sys_no"],))[0]

# ---------- 1) استلام على الخام: مفيش هالك والتكلفة على الخام ----------
rec = dye.create_dye_receipt("2026-12-12", 1, 1, "N-RAW", "", [
    {"lot_id": lot["id"], "raw_kilos": 100, "finished_kilos": 80, "count_tops": 10,
     "dye_price": "5", "pack_price": "1"}], basis="raw")
line = dye.lines_with_ids(rec["doc_id"])[0]
check("الاستلام على الخام اتحفظ", rec["doc_id"] is not None)
check("الكيلو النهائي هو اللي اتكتب (80) — المقام دايمًا الجاهز",
      Decimal(str(line["finished_kilos"])) == Decimal("80.000"), line["finished_kilos"])
check("التكلفة: (6,510 ÷ 80) = 81.3750 — الأجرة على 100 خام",
      Decimal(str(line["cost_per_kg"])) == Decimal("81.3750"), line["cost_per_kg"])
check("إجمالي التكلفة 6,510",
      Decimal(str(line["total_cost"])) == Decimal("6510.00"), line["total_cost"])
check("دخل المخزن 80 كيلو (الجاهز بعد الهالك)", wh(lot["id"]) == Decimal("80.000"), wh(lot["id"]))
basis = db.query("SELECT receipt_basis FROM dye_receipts WHERE id = %s",
                 (rec["doc_id"],))[0]["receipt_basis"]
check("أساس الاستلام محفوظ على الإذن", basis == "raw", basis)

# ---------- 2) استلام على الجاهز (الافتراضي) ----------
raw2 = purchases.create_purchase("raw", "2026-12-11", 1, 1, "R-2", "", [
    {"product_id": 1, "color_id": 2, "kilos": 100, "count_tops": 10}])
purchases.set_prices(raw2["doc_id"],
                     {r["id"]: "60" for r in purchases.lines_with_ids(raw2["doc_id"])})
lot2 = db.query("SELECT id FROM lots WHERE lot_no = %s",
                ("R%04d/1" % raw2["sys_no"],))[0]
rec2 = dye.create_dye_receipt("2026-12-12", 1, 1, "N-READY", "", [
    {"lot_id": lot2["id"], "raw_kilos": 100, "finished_kilos": 90, "count_tops": 10,
     "dye_price": "5", "pack_price": "1"}])
line2 = dye.lines_with_ids(rec2["doc_id"])[0]
check("على الجاهز: النهائي 90 زي ما اتكتب",
      Decimal(str(line2["finished_kilos"])) == Decimal("90.000"), line2["finished_kilos"])
check("على الجاهز: التكلفة 71.7778 على 90 كيلو",
      Decimal(str(line2["cost_per_kg"])) == Decimal("71.7778"), line2["cost_per_kg"])
check("الافتراضي على الجاهز",
      db.query("SELECT receipt_basis FROM dye_receipts WHERE id = %s",
               (rec2["doc_id"],))[0]["receipt_basis"] == "ready")

# ---------- 3) أساس غلط بيترفض ----------
try:
    dye.create_dye_receipt("2026-12-12", 1, 1, "", "", [
        {"lot_id": lot2["id"], "raw_kilos": 1, "finished_kilos": 1, "count_tops": 0}],
        basis="whatever")
    check("أساس استلام غلط بيترفض", False)
except Exception as ex:
    check("أساس استلام غلط بيترفض", "أساس الاستلام" in str(ex), str(ex)[:50])

# ---------- 4) تحويل الخام لاستكمال التجهيز (شاشة 34) ----------
dh2 = codes.save("dyehouses", None, {"name": "مجهّز النصر", "address": "المحلة"})
raw3 = purchases.create_purchase("raw", "2026-12-12", 1, 1, "R-3", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10}])
lot3 = db.query("SELECT id FROM lots WHERE lot_no = %s",
                ("R%04d/1" % raw3["sys_no"],))[0]
entries_before = db.query("SELECT count(*) AS n FROM journal_entries")[0]["n"]
transfers.create_dye_transfer("2026-12-13", 1, dh2, "T-1", "",
                              [{"lot_id": lot3["id"], "kilos": Decimal("40"),
                                "count_tops": 4}])
sub = db.query("SELECT id, dyehouse_id FROM lots WHERE parent_lot_id = %s", (lot3["id"],))
check("التحويل الجزئي عمل لوط فرعي", len(sub) == 1, len(sub))
check("اللوط الفرعي عند الجهة الجديدة", sub[0]["dyehouse_id"] == dh2, sub)
check("التحويل ما كتبش قيد",
      db.query("SELECT count(*) AS n FROM journal_entries")[0]["n"] == entries_before)
check("اللوط الأصلي فضل عنده 60 كيلو",
      Decimal(str(db.query("SELECT kilos FROM lots WHERE id = %s",
                           (lot3["id"],))[0]["kilos"])) == Decimal("60.000"),
      db.query("SELECT kilos FROM lots WHERE id = %s", (lot3["id"],))[0]["kilos"])

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
