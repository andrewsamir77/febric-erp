"""إلغاء بعكس للمصروف وسحب الشريك: قيد عكسي، المستند يفضل ملغي، والتدقيق يتسجل."""
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.errors import BusinessError
from app.services import accounting, cash, codes, context, documents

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
user = auth.login("admin", "admin")
context.set_user(user)

T = codes.save("treasuries", None, {"name": "خزينة إلغاء", "kind": "cash"})
ET = codes.save("expense_types", None, {"name": "كهربا إلغاء"})
PAR = codes.save("partners", None, {"name": "شريك إلغاء"})

# ---------- مصروف ----------
exp = cash.create_expense("2026-12-15", ET, T, Decimal("300"), "كهربا")
live = lambda: db.query(
    "SELECT count(*) AS n FROM journal_entries e WHERE e.source_type = 'expenses' "
    "AND e.source_id = %s AND e.reverses_id IS NULL AND NOT EXISTS "
    "(SELECT 1 FROM journal_entries r WHERE r.reverses_id = e.id)",
    (exp["doc_id"],))[0]["n"]
check("المصروف رحّل قيد", live() == 1, live())
documents.cancel_document("expenses", exp["doc_id"], "اتسجل بالغلط")
check("الإلغاء عكس القيد", live() == 0, live())
row = db.query("SELECT status, cancel_reason FROM expenses WHERE id = %s", (exp["doc_id"],))[0]
check("المستند حالته ملغي والسبب متسجل",
      row["status"] == "cancelled" and "بالغلط" in row["cancel_reason"], dict(row))
n = db.query("SELECT count(*) AS n FROM expenses WHERE id = %s", (exp["doc_id"],))[0]["n"]
check("المستند لسه في السجل (مفيش حذف)", n == 1, n)
rev = db.query("SELECT count(*) AS n FROM journal_entries WHERE source_type = 'expenses' "
               "AND source_id = %s AND reverses_id IS NOT NULL", (exp["doc_id"],))[0]["n"]
check("فيه قيد عكسي واحد", rev == 1, rev)
aud = db.query("SELECT count(*) AS n FROM audit_log WHERE entity = 'expenses' "
               "AND entity_id = %s AND action = 'cancel'", (exp["doc_id"],))[0]["n"]
check("الإلغاء اتسجل في التدقيق", aud >= 1, aud)
try:
    documents.cancel_document("expenses", exp["doc_id"], "تاني")
    check("إلغاء مستند ملغي بيترفض", False, "اتقبل")
except BusinessError as ex:
    check("إلغاء مستند ملغي بيترفض", True, str(ex)[:40])

# ---------- سحب شريك ----------
before = bal("3300") if True else Decimal("0")
wd = cash.create_partner_withdrawal("2026-12-14", PAR, T, Decimal("100"), "سحب")
after_open = db.query("SELECT count(*) AS n FROM journal_entries WHERE source_type = "
                      "'partner_withdrawals' AND source_id = %s", (wd["doc_id"],))[0]["n"]
check("السحب رحّل قيد", after_open == 1, after_open)
documents.cancel_document("partner_withdrawals", wd["doc_id"], "سحب مكرر")
live = db.query("SELECT count(*) AS n FROM journal_entries WHERE source_type = "
                "'partner_withdrawals' AND source_id = %s AND reverses_id IS NULL "
                "AND NOT EXISTS (SELECT 1 FROM journal_entries r WHERE r.reverses_id = "
                "journal_entries.id)", (wd["doc_id"],))[0]["n"]
check("قيد السحب بقى معكوس", live == 0, live)
row = db.query("SELECT status FROM partner_withdrawals WHERE id = %s", (wd["doc_id"],))[0]
check("سحب الشريك حالته ملغي", row["status"] == "cancelled", row)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
