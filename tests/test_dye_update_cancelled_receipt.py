"""تحديث إضافات على إذن استلام ملغي (مراجعة 26 ديسمبر، عيب حرج).

الخطوات اللي كشفها المراجع: شراء خام 100×50 → استلام من المصبغة → إلغاء الاستلام
→ تحديث إضافات 900 على نفس الإذن. لازم التحديث يترفض، و1310 يفضل 5,000،
وحساب المصبغة ما يتحملش أي مبلغ.
"""
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.errors import BusinessError
from app.repos import reports
from app.services import (accounting, context, documents, dye, extra_reports,
                          pricing, purchases, small_ops)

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
context.set_user(auth.login("admin", "admin"))

p = purchases.create_purchase("raw", "2026-12-01", 1, 1, "DC-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10}])
purchases.set_prices(p["doc_id"],
                     {r["id"]: "50" for r in purchases.lines_with_ids(p["doc_id"])})
lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
               (p["doc_id"],))[0]["lot_id"]
check("بعد الشراء: 1310 = 5,000", bal("1310") == Decimal("5000"), bal("1310"))

rec = dye.create_dye_receipt("2026-12-02", 1, 1, "DC-2", "", [
    {"lot_id": lot, "raw_kilos": 100, "finished_kilos": 90, "count_tops": 9,
     "color_id": 1}])
dl = dye.lines_with_ids(rec["doc_id"])[0]
dye.set_dye_prices(rec["doc_id"], {dl["id"]: {"dye_price": "10", "pack_price": "2"}})
pricing.set_lot_sale_price(lot, "150")
check("بعد الاستلام: 1310 صفر", bal("1310") == 0, bal("1310"))
documents.cancel_document("dye_receipts", rec["doc_id"], "استلام بالغلط")
check("بعد الإلغاء: 1310 رجع 5,000", bal("1310") == Decimal("5000"), bal("1310"))
check("بعد الإلغاء: 1300 صفر", bal("1300") == 0, bal("1300"))

# محاولة إضافة تكلفة على إذن ملغي
try:
    small_ops.add_costs("2026-12-03", rec["doc_id"], "إضافات",
                        [{"kind": "additions", "amount": Decimal("900")}],
                        party_type="dyehouse", party_id=1)
    msg = None
except BusinessError as ex:
    msg = str(ex)
check("تحديث على إذن ملغي بيترفض", msg is not None, msg)
check("الرسالة بتقول الإذن ملغي", msg is not None and "ملغي" in msg, msg)
check("1310 فضل 5,000 بعد الرفض", bal("1310") == Decimal("5000"), bal("1310"))
check("1300 فضل صفر", bal("1300") == 0, bal("1300"))
check("حساب المصبغة ما اتحملش أي مبلغ", bal("2200") == 0, bal("2200"))
n = db.query("SELECT count(*) AS n FROM dye_updates")[0]["n"]
check("مفيش تحديث اتسجل", n == 0, n)

# الشاشات والتقارير ما تعرضش الأذون الملغية
listed = [r["id"] for r in small_ops.priced_receipts()]
check("قايمة أذون التسعير ما فيهاش الإذن الملغي", rec["doc_id"] not in listed, listed)
unp = [r["id"] for r in dye.unpriced_docs()]
check("قايمة الأذون بدون أجور ما فيهاش الملغي", rec["doc_id"] not in unp, unp)
stmt = reports.dyehouse_statement(1)
recv = stmt.get("received") if isinstance(stmt, dict) else stmt[1]
check("كشف المصبغة ما بيعرضش الاستلام الملغي",
      not recv or all(r.get("status") != "cancelled" for r in recv),
      (len(recv) if recv else 0))
mfg = extra_reports.dyehouse_manufacturing("2026-12-01", "2026-12-31")
check("تقرير تصنيع المصابغ ما بيحسبش الإذن الملغي",
      all(r.get("docs") in (0, None) for r in mfg.get("rows", [])),
      mfg.get("totals"))

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
