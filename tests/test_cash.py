"""اختبار السندات والخزينة والمصروفات وسحب الشركاء والشيكات (§5، §5.1، §8.3)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import accounting, cash, codes, context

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

CUS, SUP = 1, 1
cash_t = codes.save("treasuries", None, {"name": "خزينة الكاش", "kind": "cash"})
bank_t = codes.save("treasuries", None, {"name": "البنك الأهلي", "kind": "bank"})
et = codes.save("expense_types", None, {"name": "إيجار المحل"})
pid = codes.save("partners", None, {"name": "شريك تجريبي"})

# ---------- 1) سند قبض نقدي ----------
r1 = cash.create_receipt("2026-12-17", CUS, "5000", "cash", cash_t, None, "تحصيل")
check("سند القبض اتحفظ", r1["sys_no"] >= 1, r1["sys_no"])
check("الخزينة زادت 5000", bal(f"1100-{cash_t}") == Decimal("5000.00"), bal(f"1100-{cash_t}"))
check("مديونية العميل نزلت 5000", bal(f"1200-{CUS}") == Decimal("-5000.00"),
      bal(f"1200-{CUS}"))

# ---------- 2) سند قبض بشيك ----------
r2 = cash.create_receipt("2026-12-17", CUS, "3000", "cheque", cash_t, None, "",
                         {"cheque_no": "778899", "bank": "الأهلي",
                          "received_on": "2026-12-17", "due_on": "2027-01-17",
                          "amount": "3000"})
check("الشيك اتسجل مع سند القبض", r2["cheque_id"] is not None)
check("الشيكات تحت التحصيل 3000", bal(accounting.CHEQUES) == Decimal("3000.00"),
      bal(accounting.CHEQUES))
check("مديونية العميل بقت -8000", bal(f"1200-{CUS}") == Decimal("-8000.00"),
      bal(f"1200-{CUS}"))
row = db.query("SELECT status, due_on FROM cheques WHERE id = %s", (r2["cheque_id"],))[0]
check("حالة الشيك «في الخزينة»", row["status"] == "in_treasury", row["status"])

# ---------- 3) تحصيل الشيك ----------
cash.collect_cheque(r2["cheque_id"], bank_t, "2027-01-17")
check("الشيكات تحت التحصيل بقت صفر", bal(accounting.CHEQUES) == Decimal("0.00"),
      bal(accounting.CHEQUES))
check("البنك زاد 3000", bal(f"1110-{bank_t}") == Decimal("3000.00"), bal(f"1110-{bank_t}"))
try:
    cash.collect_cheque(r2["cheque_id"], bank_t, "2027-01-18")
    check("تحصيل شيك متحصّل بيترفض", False)
except Exception as ex:
    check("تحصيل شيك متحصّل بيترفض", "قبل كده" in str(ex), str(ex)[:50])

# ---------- 4) تظهير شيك لمورد ثم ارتداده ----------
r3 = cash.create_receipt("2026-12-17", CUS, "2000", "cheque", None, None, "",
                         {"cheque_no": "445566", "bank": "مصر",
                          "received_on": "2026-12-17", "due_on": "2027-02-01",
                          "amount": "2000"})
cash.endorse_cheque(r3["cheque_id"], SUP, "2026-12-20")
check("الشيك اتظهّر للمورد",
      db.query("SELECT status FROM cheques WHERE id = %s", (r3["cheque_id"],))[0]["status"]
      == "endorsed")
check("رصيد المورد بقى مدين 2000", bal(f"2100-{SUP}") == Decimal("2000.00"),
      bal(f"2100-{SUP}"))
before_cus = bal(f"1200-{CUS}")
cash.bounce_cheque(r3["cheque_id"], "2027-02-01")
check("الشيك بقى مرتد",
      db.query("SELECT status FROM cheques WHERE id = %s", (r3["cheque_id"],))[0]["status"]
      == "bounced")
check("أثر الدفعة للمورد اتلغى", bal(f"2100-{SUP}") == Decimal("0.00"), bal(f"2100-{SUP}"))
check("المديونية رجعت على العميل",
      bal(f"1200-{CUS}") == before_cus + Decimal("2000.00"), bal(f"1200-{CUS}"))
check("الشيكات تحت التحصيل رجعت صفر", bal(accounting.CHEQUES) == Decimal("0.00"),
      bal(accounting.CHEQUES))

# ---------- 5) سند صرف نقدي وخصم مكتسب ----------
cash.create_payment("2026-12-18", "supplier", SUP, "1000", "cash", cash_t)
check("الخزينة نزلت 1000", bal(f"1100-{cash_t}") == Decimal("4000.00"),
      bal(f"1100-{cash_t}"))
check("رصيد المورد بقى مدين 1000", bal(f"2100-{SUP}") == Decimal("1000.00"),
      bal(f"2100-{SUP}"))
cash.create_payment("2026-12-18", "supplier", SUP, "250", "discount")
check("الخصم المكتسب 250 (حساب إيراد = سالب)",
      bal(accounting.DISCOUNT_EARNED) == Decimal("-250.00"), bal(accounting.DISCOUNT_EARNED))
check("الخصم نزّل مستحق المورد", bal(f"2100-{SUP}") == Decimal("1250.00"),
      bal(f"2100-{SUP}"))
check("الخصم ما لمسش الخزينة", bal(f"1100-{cash_t}") == Decimal("4000.00"),
      bal(f"1100-{cash_t}"))

# ---------- 6) مصروف ----------
cash.create_expense("2026-12-18", et, cash_t, "800", "إيجار ديسمبر")
check("حساب نوع المصروف اتعمل تحت 5400",
      bal(f"5400-{et}") == Decimal("800.00"), bal(f"5400-{et}"))
check("المصروف خرج من الخزينة", bal(f"1100-{cash_t}") == Decimal("3200.00"),
      bal(f"1100-{cash_t}"))
check("مجموع الأنواع تحت 5400 = 800",
      Decimal(str(accounting.children_total("5400"))) == Decimal("800.00"),
      accounting.children_total("5400"))

# ---------- 7) سحب شريك ----------
cash.create_partner_withdrawal("2026-12-18", pid, cash_t, "500", "سحب")
check("سحب الشريك على 3300", bal(f"3300-{pid}") == Decimal("500.00"), bal(f"3300-{pid}"))
check("الخزينة نزلت تاني", bal(f"1100-{cash_t}") == Decimal("2700.00"),
      bal(f"1100-{cash_t}"))

# ---------- 8) توازن كل القيود ----------
unbalanced = db.query(
    "SELECT e.id FROM journal_entries e JOIN journal_lines l ON l.entry_id = e.id "
    "GROUP BY e.id HAVING sum(l.debit) <> sum(l.credit)")
check("كل القيود متوازنة", not unbalanced, len(unbalanced))

# ---------- 9) الشيكات المستحقة للتنبيه ----------
due = cash.cheques_due(30)
check("شيكات الاستحقاق بتترجع للتنبيه", isinstance(due, list), len(due))

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
