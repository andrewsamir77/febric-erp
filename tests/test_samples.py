"""اختبار العينات (§5.2 و§13.2 و): العينة من لوط، خصم بالجرام، وقيد 5300."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import accounting, context, purchases, samples, stock

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())

WH, CUS = 1, 1
admin = auth.login("admin", "admin")
context.set_user(admin)

# ---------- 1) لوط جاهز في المخزن ----------
res = purchases.create_purchase("ready", "2026-12-17", 1, WH, "S-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10, "price": "80"}])
db.query("UPDATE lots SET cost_per_kg = 80, received = TRUE WHERE id = "
         "(SELECT lot_id FROM purchase_lines WHERE doc_id = %s LIMIT 1)", (res["doc_id"],))
lot_id = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s LIMIT 1",
                  (res["doc_id"],))[0]["lot_id"]
rows = db.query("SELECT kilos, count_tops FROM stock_balances WHERE lot_id = %s "
                "AND warehouse_id = %s", (lot_id, WH))
start_k, start_c = Decimal(str(rows[0]["kilos"])), int(rows[0]["count_tops"])
check("اللوط بدأ بـ 100 كيلو / 10 توب", (start_k, start_c) == (Decimal("100.000"), 10),
      (start_k, start_c))

# ---------- 2) عينة بدون لوط بتترفض ----------
try:
    samples.create_sample("2026-12-17", CUS, WH, "1", "", [{"kilos": 1}])
    check("عينة بدون لوط بتترفض", False)
except Exception as ex:
    check("عينة بدون لوط بتترفض", "لوط" in str(ex), str(ex)[:60])

# ---------- 3) عينة 1.350 كيلو وعدد 0 ----------
s1 = samples.create_sample("2026-12-17", CUS, WH, "S-10", "عينة عميل",
                           [{"lot_id": lot_id, "kilos": Decimal("1.350"), "count_tops": 0}])
check("العينة اتحفظت برقم آلي", s1["sys_no"] >= 1, s1["sys_no"])
rows = db.query("SELECT kilos, count_tops FROM stock_balances WHERE lot_id = %s "
                "AND warehouse_id = %s", (lot_id, WH))
after_k, after_c = Decimal(str(rows[0]["kilos"])), int(rows[0]["count_tops"])
check("العينة خصمت 1.350 كيلو بالجرام", after_k == start_k - Decimal("1.350"), after_k)
check("العدد ما اتغيرش (عينة عدد 0)", after_c == start_c, after_c)
check("تكلفة العينة = الكيلو × تكلفة اللوط",
      Decimal(str(s1["cost"])) == Decimal("108.000"), s1["cost"])

# ---------- 4) القيد: 5300 مدين / 1300 دائن ----------
bal = accounting.account_balance(accounting.SAMPLES)
check("حساب تكلفة العينات اتحرك", Decimal(str(bal)) == Decimal("108.000"), bal)
entry = db.query("SELECT id FROM journal_entries WHERE source_type = 'samples' "
                 "AND source_id = %s", (s1["doc_id"],))
check("قيد العينة اتسجل على المستند", len(entry) == 1, len(entry))
lines = db.query("SELECT l.debit, l.credit, a.code FROM journal_lines l "
                 "JOIN accounts a ON a.id = l.account_id WHERE l.entry_id = %s "
                 "ORDER BY a.code", (entry[0]["id"],))
check("قيد العينة 5300 مدين / 1300 دائن",
      [(r["code"], str(r["debit"]), str(r["credit"])) for r in lines]
      == [("1300", "0.00", "108.00"), ("5300", "108.00", "0.00")],
      [(r["code"], r["debit"], r["credit"]) for r in lines])

# ---------- 5) كمية أكبر من المتاح بتترفض ----------
try:
    samples.create_sample("2026-12-17", None, WH, "S-11", "",
                          [{"lot_id": lot_id, "kilos": Decimal("999"), "count_tops": 0}])
    check("عينة أكبر من المتاح بتترفض", False)
except Exception as ex:
    check("عينة أكبر من المتاح بتترفض", "أكبر من المتاح" in str(ex), str(ex)[:60])
rows = db.query("SELECT kilos FROM stock_balances WHERE lot_id = %s AND warehouse_id = %s",
                (lot_id, WH))
check("الرفض ما غيّرش الرصيد", Decimal(str(rows[0]["kilos"])) == after_k, rows[0]["kilos"])

# ---------- 6) عينة من غير عميل ----------
s2 = samples.create_sample("2026-12-17", None, WH, "S-12", "",
                           [{"lot_id": lot_id, "kilos": Decimal("2"), "count_tops": 0}])
check("عينة بدون عميل مسموحة", s2["doc_id"] is not None)
check("كشف العينات بيعرض «—» لما مفيش عميل",
      samples.sample_docs()[0]["party"] == "—", samples.sample_docs()[0]["party"])

# ---------- 7) الصلاحيات ----------
from app.services import users as users_svc

rid = db.query("SELECT id FROM roles WHERE name = 'مبيعات'")[0]["id"]
if not db.query("SELECT 1 FROM users WHERE username = 'sales_ui'"):
    users_svc.save_user(None, "sales_ui", "مبيعات تجريبية", rid, True, "123456")
context.set_user(auth.login("sales_ui", "123456"))
s3 = samples.create_sample("2026-12-17", CUS, WH, "S-13", "",
                           [{"lot_id": lot_id, "kilos": Decimal("0.500"), "count_tops": 0}])
check("المبيعات بتطلع عينة", s3["doc_id"] is not None)
context.set_user(admin)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
