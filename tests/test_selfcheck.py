"""اختبار الفحص الذاتي والقفل والتعديل والإلغاء (§8.4 و§12 بند 10)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import date
from decimal import Decimal

from app import auth, db
from app.services import (accounting, cash, codes, context, documents, lock,
                          purchases, sales, selfcheck)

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

# ---------- 1) فحص ذاتي على بيانات نظيفة ----------
ok, problems = selfcheck.run()
check("الفحص الذاتي سليم على قاعدة نظيفة", ok, problems[:2])

# ---------- 2) حركة كاملة والفحص يفضل سليم ----------
res = purchases.create_purchase("ready", "2026-12-10", 1, 1, "P-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10, "price": "80",
     "sale_price": "120"}])
lot_id = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s LIMIT 1",
                  (res["doc_id"],))[0]["lot_id"]
db.query("UPDATE lots SET cost_per_kg = 80, received = TRUE WHERE id = %s", (lot_id,))
t_id = codes.save("treasuries", None, {"name": "خزينة الفحص", "kind": "cash"})
sale = sales.create_sale("2026-12-11", 1, 1, "cash", "B-1", "",
                         [{"lot_id": lot_id, "kilos": 10, "count_tops": 1, "price": 150}],
                         warehouse_id=1)
ok, problems = selfcheck.run()
check("الفحص الذاتي سليم بعد الحركة", ok, problems[:3])

# ---------- 3) الفحص بيكشف قيد مش متوازن ----------
entry = db.query("SELECT id FROM journal_entries ORDER BY id LIMIT 1")[0]["id"]
db.query("ALTER TABLE journal_lines DISABLE TRIGGER ALL")
db.query("UPDATE journal_lines SET debit = debit + 1 WHERE entry_id = %s AND debit > 0",
         (entry,))
ok, problems = selfcheck.run()
check("الفحص بيكشف القيد غير المتوازن", not ok and any("غير متوازن" in p for p in problems),
      problems[:2])
db.query("UPDATE journal_lines SET debit = debit - 1 WHERE entry_id = %s AND debit > 0",
         (entry,))
db.query("ALTER TABLE journal_lines ENABLE TRIGGER ALL")
ok, _ = selfcheck.run()
check("الفحص رجع سليم بعد التصحيح", ok)

# ---------- 4) القفل ----------
lock.set_lock("2026-12-05")
try:
    sales.create_sale("2026-12-04", 1, 1, "cash", "B-2", "",
                      [{"lot_id": lot_id, "kilos": 1, "count_tops": 1, "price": 150}],
                      warehouse_id=1)
    check("مستند في تاريخ مقفول بيترفض", False)
except Exception as ex:
    check("مستند في تاريخ مقفول بيترفض", "مقفول" in str(ex), str(ex)[:60])
s2 = sales.create_sale("2026-12-06", 1, 1, "cash", "B-3", "",
                       [{"lot_id": lot_id, "kilos": 1, "count_tops": 1, "price": 150}],
                       warehouse_id=1)
check("مستند بعد تاريخ القفل مسموح", s2["doc_id"] is not None)
lock.set_lock("")
check("فتح القفل شغال", lock.lock_date() is None)

# ---------- 5) الإلغاء بيعكس المخزون والقيد ----------
before = Decimal(str(accounting.account_balance(accounting.INVENTORY)))
documents.cancel_document("sales_invoices", s2["doc_id"], "اختبار")
after = Decimal(str(accounting.account_balance(accounting.INVENTORY)))
check("الإلغاء رجّع المخزون", after > before, (before, after))
status = db.query("SELECT status FROM sales_invoices WHERE id = %s", (s2["doc_id"],))[0]
check("المستند بقى ملغي", status["status"] == "cancelled", status)
ok, problems = selfcheck.run()
check("الفحص سليم بعد الإلغاء", ok, problems[:3])

# ---------- 6) التعديل بيعمل نسخة ----------
s3 = sales.create_sale("2026-12-12", 1, 1, "cash", "B-4", "",
                       [{"lot_id": lot_id, "kilos": 2, "count_tops": 1, "price": 150}],
                       warehouse_id=1)
documents.edit_sales_invoice(s3["doc_id"], "2026-12-12", 1, 1, "cash", "B-4-معدل", "",
                             [{"lot_id": lot_id, "kilos": 3, "count_tops": 1,
                               "price": 150}])
vers = documents.versions("sales_invoices", s3["doc_id"])
check("التعديل سجّل نسخة قديمة", len(vers) >= 1, len(vers))
rows = db.query("SELECT serial FROM sales_invoices WHERE id = %s", (s3["doc_id"],))[0]
check("التعديل غيّر رقم الفاتورة", rows["serial"] == "B-4-معدل", rows["serial"])
ok, problems = selfcheck.run()
check("الفحص سليم بعد التعديل", ok, problems[:3])

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
