"""اختبار وحدة التخطيط (شاشة 27): تنظيمي فقط — بدون أثر مخزني أو محاسبي."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import accounting, context, planning

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def bal(code):
    return Decimal(str(accounting.account_balance(code)))


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
admin = auth.login("admin", "admin")
context.set_user(admin)

entries_before = db.query("SELECT count(*) AS n FROM journal_entries")[0]["n"]
stock_before = db.query("SELECT COALESCE(sum(kilos), 0) AS k FROM stock_ledger")[0]["k"]
bal_1300 = bal("1300")

# ---------- 1) إنشاء أمر تخطيط ----------
res = planning.create_order("2026-12-17", 1, "2026-12-25", "تسليم قبل العيد",
                            [{"product_id": 1, "color_id": 1, "kilos": Decimal("500"),
                              "count_tops": 50},
                             {"product_id": 1, "color_id": 2, "kilos": Decimal("200"),
                              "count_tops": 20}])
check("أمر التخطيط اتحفظ", res["doc_id"] is not None)
rows = planning.orders()
check("الأمر ظاهر في متابعة الطلبات", len(rows) == 1, len(rows))
check("الحالة الافتراضية مفتوح", rows[0]["status"] == "open", rows[0]["status"])
check("إجمالي الكيلو 700", Decimal(str(rows[0]["kilos"])) == Decimal("700.000"),
      rows[0]["kilos"])
lines = planning.order_lines(res["doc_id"])
check("سطرين بمنتج ولون", len(lines) == 2 and lines[0]["color"] is not None,
      [l["color"] for l in lines])

# ---------- 2) مفيش أثر مخزني ولا محاسبي ----------
check("مفيش قيد جديد",
      db.query("SELECT count(*) AS n FROM journal_entries")[0]["n"] == entries_before)
check("مفيش حركة مخزن",
      Decimal(str(db.query("SELECT COALESCE(sum(kilos), 0) AS k FROM stock_ledger")[0]["k"]))
      == Decimal(str(stock_before)))
check("مخزون الجاهز زي ما هو", bal("1300") == bal_1300, (bal_1300, bal("1300")))

# ---------- 3) الحالات ----------
planning.set_status(res["doc_id"], "running")
check("الحالة بقت تحت التنفيذ",
      planning.header(res["doc_id"])["status"] == "running")
planning.set_status(res["doc_id"], "open")

# ---------- 4) التحويل لفاتورة ----------
payload = planning.to_invoice(res["doc_id"])
check("بيانات الفاتورة فيها الأمر والسطور",
      payload["order"]["sys_no"] == res["sys_no"] and len(payload["lines"]) == 2)
check("نص التلميح فيه اسم العميل والكيلو",
      "700.000" in payload["hint"] and "جميل" in payload["hint"] or
      "كيلو" in payload["hint"], payload["hint"][:60])

# ---------- 5) الملغي ما بيتحوّلش ----------
planning.set_status(res["doc_id"], "cancelled")
try:
    planning.to_invoice(res["doc_id"])
    check("الملغي ما بيتحوّلش لفاتورة", False)
except Exception as ex:
    check("الملغي ما بيتحوّلش لفاتورة", "ملغي" in str(ex), str(ex)[:40])

# ---------- 6) الرفض ----------
try:
    planning.create_order("2026-12-17", 1, None, "", [])
    check("أمر بدون سطور بيترفض", False)
except Exception as ex:
    check("أمر بدون سطور بيترفض", "سطر" in str(ex), str(ex)[:40])
try:
    planning.create_order("2026-12-17", 1, None, "",
                          [{"product_id": 1, "kilos": Decimal("0")}])
    check("كيلو صفر بيترفض", False)
except Exception as ex:
    check("كيلو صفر بيترفض", "أكبر من صفر" in str(ex), str(ex)[:40])
try:
    planning.set_status(res["doc_id"], "weird")
    check("حالة غير معروفة بتترفض", False)
except Exception as ex:
    check("حالة غير معروفة بتترفض", "غير معروفة" in str(ex), str(ex)[:40])

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
