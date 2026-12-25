import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
"""اختبارات القواعد المعمارية: الدفتر، الأرصدة، التدقيق، الإلغاء، التعديل، الأرقام."""
import os
import re
import sys
from decimal import Decimal

from app import db, erp, returns
from app.errors import BusinessError, DocumentLocked, ValidationError
from app.money import D, fmt_money, fmt_qty, money, parse_weight
from app.services import context, documents, purchases as purchases_svc, sales as sales_svc
from app.services import stock as stock_svc

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
if not db.query("SELECT 1 FROM suppliers LIMIT 1"):
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sample_data.sql"), encoding="utf-8") as f:
        db.query(f.read())

WH1, WH2, WH3 = 1, 2, 3
SUP, CUS, REP, DH = 1, 1, 1, 1

# ============ 1) Decimal: أرقام هندية وفواصل ورفض الزيادة ============
check("وزن بأرقام هندية", parse_weight("١.٣٥٠") == Decimal("1.350"), parse_weight("١.٣٥٠"))
check("وزن بفاصلة عربية", parse_weight("1٫350") == Decimal("1.350"), parse_weight("1٫350"))
check("وزن بالإنجليزية", parse_weight("1350.300") == Decimal("1350.300"))
check("وزن بفواصل آلاف", parse_weight("1,350.300") == Decimal("1350.300"))
try:
    parse_weight("1.3505")
    check("رفض 4 خانات عشرية", False)
except ValidationError as ex:
    check("رفض 4 خانات عشرية برسالة عربية", "3" in str(ex) and "1.350" in str(ex), str(ex))
check("قيمة السطر = الوزن × السعر ثم money", money(D("1.350") * D("165")) == Decimal("222.75"),
      money(D("1.350") * D("165")))
check("تقريب HALF_UP", money("2.345") == Decimal("2.35"), money("2.345"))
check("الوزن بدون تقريب", fmt_qty("1.350", trim=False) == "1.350", fmt_qty("1.350", trim=False))
check("عرض الفلوس بخانتين", fmt_money("222.7") == "222.70", fmt_money("222.7"))

# ============ 2) الأنواع في قاعدة البيانات ============
types = {r["table_name"] + "." + r["column_name"]: r["data_type"]
         for r in db.query("SELECT table_name, column_name, data_type FROM information_schema.columns "
                           "WHERE table_schema = 'public'")}
check("الكيلو NUMERIC", types.get("lots.kilos") == "numeric" and
      types.get("stock_ledger.kilos") == "numeric" and
      types.get("stock_balances.kilos") == "numeric")
check("الفلوس NUMERIC", types.get("sales_invoices.total") == "numeric")
created = {r["table_name"] for r in db.query(
    "SELECT table_name FROM information_schema.columns WHERE column_name = 'created_at' "
    "AND data_type = 'timestamp with time zone'")}
check("الأوقات TIMESTAMPTZ", {"lots", "sales_invoices", "purchases"} <= created, sorted(created))

# ============ 3) مسار كامل: شراء ← بيع ← مرتجع ============
class _StubUser:
    """مستخدم مدير وهمي: الاختبار ده مش بيختبر الصلاحيات (شوف test_perms.py)."""
    user_id = 1
    username = "admin"
    is_admin = True

    def can(self, key, action="inquire"):
        return True


context.set_user(_StubUser())
erp.create_purchase("ready", "2026-12-01", SUP, WH1, "A-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": "100.500", "count_tops": 10, "price": "85",
     "sale_price": "130"}])
lot = db.query("SELECT id, lot_no FROM lots WHERE lot_no = 'P0001/1'")[0]
sale = erp.create_sale("2026-12-02", CUS, REP, "cash", "S-1", "", [
    {"lot_id": lot["id"], "kilos": "30.250", "count_tops": 3, "price": "130"}], warehouse_id=WH1)
returns.create_customer_return("2026-12-03", CUS, REP, "RET-1", "", [
    {"lot_id": lot["id"], "kilos": "10.100", "count_tops": 1, "price": "130"}], warehouse_id=WH2)

# ============ 4) الدفتر = الأرصدة = إجمالي اللوط ============
ok = True
detail = []
for row in db.query("SELECT id, lot_no, kilos_available, count_available FROM lots"):
    for b in db.query("SELECT warehouse_id, kilos, count_tops FROM stock_balances WHERE lot_id = %s",
                      (row["id"],)):
        led = db.query("SELECT COALESCE(SUM(kilos),0) AS k, COALESCE(SUM(count_tops),0) AS c "
                       "FROM stock_ledger WHERE lot_id = %s AND warehouse_id = %s",
                       (row["id"], b["warehouse_id"]))[0]
        if D(led["k"]) != D(b["kilos"]) or int(led["c"]) != int(b["count_tops"]):
            ok = False
            detail.append((row["lot_no"], b["warehouse_id"], str(led["k"]), str(b["kilos"])))
    tot = db.query("SELECT COALESCE(SUM(kilos),0) AS k, COALESCE(SUM(count_tops),0) AS c "
                   "FROM stock_ledger WHERE lot_id = %s", (row["id"],))[0]
    if D(tot["k"]) != D(row["kilos_available"]) or int(tot["c"]) != int(row["count_available"]):
        ok = False
        detail.append((row["lot_no"], "total", str(tot["k"]), str(row["kilos_available"])))
check("كل رصيد في المخازن = مجموع حركات الدفتر", ok, detail)
check("إجمالي اللوط = مجموع الدفتر", ok)

# ============ 5) الدفتر إلحاقي: ممنوع التعديل والحذف ============
try:
    db.query("UPDATE stock_ledger SET kilos = 0 WHERE id = (SELECT min(id) FROM stock_ledger)")
    check("منع تعديل الدفتر", False)
except Exception as ex:
    check("منع تعديل الدفتر", "إلحاقي" in str(ex), str(ex)[:80])
try:
    db.query("DELETE FROM stock_ledger WHERE id = (SELECT min(id) FROM stock_ledger)")
    check("منع حذف الدفتر", False)
except Exception as ex:
    check("منع حذف الدفتر", "إلحاقي" in str(ex), str(ex)[:80])

# ============ 6) سجل التدقيق ============
rows = db.query("SELECT action, entity, doc_no FROM audit_log ORDER BY id")
check("سجل التدقيق فيه إنشاء شراء وبيع ومرتجع",
      {"purchases", "sales_invoices", "returns_customer"} <= {r["entity"] for r in rows},
      [r["entity"] for r in rows])
check("سجل التدقيق فيه اسم المستخدم",
      all(r["username"] == "admin" for r in db.query("SELECT username FROM audit_log")))

# ============ 7) الإلغاء: الأصل بيفضل، الأثر بيتعكس ============
# فاتورة مستقلة للإلغاء: الفاتورة اللي عليها مرتجع ما بتتلغيش (قرار ٢٦ ديسمبر)
sale_cx = erp.create_sale("2026-12-05", CUS, REP, "credit", "S-CX", "", [
    {"lot_id": lot["id"], "kilos": "30.250", "count_tops": 3, "price": "140"}],
    warehouse_id=WH1)
before = D(db.query("SELECT kilos FROM stock_balances WHERE lot_id = %s AND warehouse_id = %s",
                    (lot["id"], WH1))[0]["kilos"])
documents.cancel_document("sales_invoices", sale_cx["doc_id"], "غلط في العميل")
after = D(db.query("SELECT kilos FROM stock_balances WHERE lot_id = %s AND warehouse_id = %s",
                   (lot["id"], WH1))[0]["kilos"])
check("إلغاء الفاتورة رجّع الكمية للمخزن", after == before + Decimal("30.250"), (before, after))
head = db.query("SELECT status, cancel_reason, version FROM sales_invoices WHERE id = %s",
                (sale_cx["doc_id"],))[0]
check("الفاتورة ظاهرة بحالة ملغي وسببها", head["status"] == "cancelled" and
      head["cancel_reason"] == "غلط في العميل" and head["version"] >= 2, dict(head))
check("حركة عكسية في الدفتر", db.query(
    "SELECT count(*) AS c FROM stock_ledger WHERE doc_id = %s AND doc_type = 'sales_invoices_reverse'",
    (sale_cx["doc_id"],))[0]["c"] > 0)
check("الإلغاء مسجل في سجل التدقيق", any(r["action"] == "cancel" for r in
                                       db.query("SELECT action FROM audit_log")))
try:
    documents.cancel_document("sales_invoices", sale_cx["doc_id"], "تاني")
    check("منع الإلغاء مرتين", False)
except BusinessError as ex:
    check("منع الإلغاء مرتين", "ملغي" in str(ex), str(ex))

# ============ 8) التعديل: نسخة قديمة + عكس + ترحيل ============
sale2 = erp.create_sale("2026-12-04", CUS, REP, "credit", "S-2", "", [
    {"lot_id": lot["id"], "kilos": "20.000", "count_tops": 2, "price": "140"}], warehouse_id=WH1)
documents.edit_sales_invoice(sale2["doc_id"], "2026-12-04", CUS, REP, "credit", "S-2", "",
                             [{"lot_id": lot["id"], "kilos": "25.500", "count_tops": 3,
                               "price": "150"}], warehouse_id=WH1)
head2 = db.query("SELECT total, version FROM sales_invoices WHERE id = %s", (sale2["doc_id"],))[0]
check("التعديل حسب الإجمالي الجديد", D(head2["total"]) == Decimal("3825.00"), dict(head2))
check("الإصدار اتزود", head2["version"] == 2)
check("النسخة القديمة محفوظة", db.query(
    "SELECT count(*) AS c FROM doc_versions WHERE entity = 'sales_invoices' AND entity_id = %s",
    (sale2["doc_id"],))[0]["c"] == 1)
check("تعديل مسجل في التدقيق", any(r["action"] == "edit" for r in
                                  db.query("SELECT action FROM audit_log")))

# ============ 9) التعديل اللي بيكسر مستندات لاحقة بيترفض ============
try:
    documents.edit_sales_invoice(sale2["doc_id"], "2026-12-04", CUS, REP, "credit", "S-2", "",
                                 [{"lot_id": lot["id"], "kilos": "9999.000", "count_tops": 3,
                                   "price": "150"}], warehouse_id=WH1)
    check("رفض تعديل أكبر من المتاح", False)
except BusinessError as ex:
    check("رفض تعديل أكبر من المتاح برسالة عربية", "أكبر من المتاح" in str(ex), str(ex))

# ============ 10) الأرقام الآلية ما تتكررش ============
nums = [r["sys_no"] for r in db.query("SELECT sys_no FROM sales_invoices ORDER BY sys_no")]
check("أرقام الفواتير بدون تكرار", len(nums) == len(set(nums)), nums)

# ============ 11) الطبقات: مفيش PySide6 في الخدمات، ومفيش db في الواجهة ============
bad = []
for folder in ("app/services", "app/repos"):
    for f in os.listdir(folder):
        if f.endswith(".py"):
            text = open(os.path.join(folder, f), encoding="utf-8").read()
            if re.search(r"^\s*(import PySide6|from PySide6)", text, re.M):
                bad.append(os.path.join(folder, f))
check("مفيش PySide6 في services/repos", not bad, bad)
bad_ui = []
for f in os.listdir("app/ui"):
    if f.endswith(".py"):
        text = open(os.path.join("app/ui", f), encoding="utf-8").read()
        if re.search(r"from app import .*\bdb\b|from app\.db import", text) or "db.query" in text:
            bad_ui.append(f)
check("الواجهة ما بتناديش db مباشرة", not bad_ui, bad_ui)

# ============ 12) مفيش تجميع SQL في الخدمات ============
bad_sql = []
for folder in ("app/services", "app/repos"):
    for f in os.listdir(folder):
        if not f.endswith(".py"):
            continue
        text = open(os.path.join(folder, f), encoding="utf-8").read()
        for m in re.finditer(r'f"(\s*)(SELECT|INSERT|UPDATE|DELETE)', text, re.I):
            bad_sql.append((folder, f, m.group(0)))
        if re.search(r'"\s*\+\s*(self\.|table|name)\b', text):
            bad_sql.append((folder, f, "concat"))
check("مفيش تجميع SQL بالنص", not bad_sql, bad_sql)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
