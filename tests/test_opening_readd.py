"""إعادة إدخال الرصيد الافتتاحي بعد الإلغاء + إضافة لوط منسي (مراجعة 26 ديسمبر)."""
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.errors import BusinessError
from app.services import accounting, context, documents, opening

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def refused(fn):
    try:
        fn()
    except BusinessError as ex:
        return str(ex)
    return None


def line(lot_no, kilos=10, cost="30", wh=1):
    return {"lot_no": lot_no, "product_id": 1, "color_id": 1, "kilos": kilos,
            "count_tops": 1, "cost_per_kg": cost, "warehouse_id": wh}


def inv():
    return Decimal(str(accounting.account_balance("1300")))


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
context.set_user(auth.login("admin", "admin"))

# ---------- رصيد أول ----------
o1 = opening.save_opening("ready_stock", "2026-12-10", [line("RE-1")], "أول رصيد")
check("الرصيد الأول اتسجل",
      db.query("SELECT count(*) AS n FROM lots WHERE lot_no = 'RE-1'")[0]["n"] == 1)
msg = refused(lambda: opening.save_opening("ready_stock", "2026-12-11",
                                           [line("RE-2")], "تاني"))
check("رصيد تاني والنوع ساري بيترفض", msg is not None, msg)
check("الرسالة بتوضح إن النوع مسجل وإن التصحيح بتسوية مخزون",
      msg is not None and "تسوية مخزون" in msg, msg)

# ---------- إلغاء ثم إعادة إدخال ----------
documents.cancel_document("opening", o1["doc_id"], "الرصيد غلط")
check("الرصيد الأول اتلغي",
      db.query("SELECT status FROM opening_docs WHERE id = %s",
               (o1["doc_id"],))[0]["status"] == "cancelled")
check("لوط الرصيد الملغي اتلغي",
      db.query("SELECT status FROM lots WHERE lot_no = 'RE-1'")[0]["status"] == "void")
before = inv()
o2 = opening.save_opening("ready_stock", "2026-12-12", [line("RE-2", kilos=20)],
                          "رصيد جديد بعد الإلغاء")
check("بعد الإلغاء ينفع يتسجل رصيد جديد", o2["doc_id"] != o1["doc_id"], o2)
check("الرصيد الجديد زوّد المخزون 20×30", inv() - before == Decimal("600"),
      inv() - before)
check("بقى فيه مستندين للنوع، واحد بس ساري",
      db.query("SELECT count(*) FILTER (WHERE status = 'posted') AS live, count(*) AS all "
               "FROM opening_docs WHERE kind = 'ready_stock'")[0]["live"] == 1)
check("والتاني محفوظ في السجل بحالة ملغي",
      db.query("SELECT count(*) AS n FROM opening_docs WHERE kind = 'ready_stock' "
               "AND status = 'cancelled'")[0]["n"] == 1)

# ---------- إضافة لوط منسي ----------
before = inv()
add = opening.add_forgotten_lots("ready_stock", "2026-12-13",
                                 [line("RE-3", kilos=5, cost="40")], "لوط منسي")
check("لوط منسي: المستند اتعمل كمستند إضافي",
      db.query("SELECT is_addition, status FROM opening_docs WHERE id = %s",
               (add["doc_id"],))[0]["is_addition"] is True)
check("لوط منسي: اللوط اتضاف",
      db.query("SELECT count(*) AS n FROM lots WHERE lot_no = 'RE-3'")[0]["n"] == 1)
check("لوط منسي: المخزون زاد 5×40", inv() - before == Decimal("200"), inv() - before)
check("لوط منسي: الرصيد الأساسي ما اتغيرش",
      opening.existing("ready_stock")["id"] == o2["doc_id"])
check("لوط منسي: الإضافة ظاهرة في سطور الشاشة",
      any(r["lot_no"] == "RE-3" for r in opening.opening_lines("ready_stock")))

# إضافة تانية مسموحة (أكتر من مستند إضافة)
add2 = opening.add_forgotten_lots("ready_stock", "2026-12-14",
                                  [line("RE-4", kilos=2, cost="40")], "منسي تاني")
check("إضافة تانية مسموحة", add2["doc_id"] != add["doc_id"])
check("مستندين إضافة ساريين",
      len(opening.additions("ready_stock")) == 2, opening.additions("ready_stock"))

# ---------- إلغاء الرصيد الأساسي ما بيلمسش الإضافات ----------
documents.cancel_document("opening", o2["doc_id"], "استبدال الرصيد")
check("الإضافات لسه سارية بعد إلغاء الأساسي",
      len(opening.additions("ready_stock")) == 2)
check("لوط الإضافة لسه في المخزن",
      db.query("SELECT count(*) AS n FROM stock_balances b JOIN lots l ON l.id = b.lot_id "
               "WHERE l.lot_no = 'RE-3' AND b.kilos > 0")[0]["n"] == 1)

# ---------- إضافة لوط منسي لنوع مش مخزون ----------
msg = refused(lambda: opening.add_forgotten_lots("customers", "2026-12-15",
                                                 [{"ref_id": 1, "amount": 100}]))
check("إضافة لوط منسي لغير المخزون بترفض", msg is not None, msg)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
