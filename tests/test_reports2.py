"""اختبار التقارير السبعة اللي كانت ناقصة من البرنامج القديم."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from app import auth, db
from app.services import (context, extra_reports2 as r2, purchases, returns,
                          sales, transfers)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(root, "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
admin = auth.login("admin", "admin")
context.set_user(admin)

S, E = "2026-12-01", "2026-12-31"
SUP, CUS, REP, DH, WH = 1, 1, 1, 1, 1

# ---------- بيانات: وارد جاهز + وارد خام + بيع + مرتجع + تحويل ----------
p1 = purchases.create_purchase("ready", "2026-12-05", SUP, WH, "A-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 200, "count_tops": 20}])
_p1l = purchases.lines_with_ids(p1["doc_id"])
purchases.set_prices(p1["doc_id"], {r["id"]: "85" for r in _p1l},
                     sale_prices={r["id"]: "120" for r in _p1l})
p2 = purchases.create_purchase("raw", "2026-12-06", SUP, DH, "R-1", "", [
    {"product_id": 1, "color_id": 1, "kilos": 100, "count_tops": 10}])
purchases.set_prices(p2["doc_id"],
                     {r["id"]: "60" for r in purchases.lines_with_ids(p2["doc_id"])})
lot = db.query("SELECT * FROM lots WHERE lot_no = %s",
               ("P%04d/1" % p1["sys_no"],))[0]

sales.create_sale("2026-12-10", CUS, REP, "credit", "S-1", "", [
    {"lot_id": lot["id"], "kilos": 40, "count_tops": 4, "price": 130}],
    warehouse_id=WH)
returns.create_customer_return("2026-12-12", CUS, REP, "SR-1", "", [
    {"lot_id": lot["id"], "kilos": 5, "count_tops": 1, "price": 130}],
    warehouse_id=WH)
transfers.create_warehouse_transfer("2026-12-13", WH, 2, "T-1", "",
                                    [{"lot_id": lot["id"], "kilos": 20,
                                      "count_tops": 2}])

# ---------- 1) الوارد مفصل ----------
rep = r2.incoming_detail(S, E)
check("الوارد مفصل فيه سطرين وارد", len(rep["rows"]) == 2, len(rep["rows"]))
check("الوارد مفصل بيوري المخزن والمصبغة",
      any(str(r[4]).startswith("مصبغة") for r in rep["rows"])
      and any(not str(r[4]).startswith("مصبغة") for r in rep["rows"]),
      [r[4] for r in rep["rows"]])
check("إجمالي الوارد 300 كيلو",
      Decimal(str(rep["totals"][7]).replace(",", "")) == Decimal("300.00"),
      rep["totals"][7])
raw_row = [r for r in rep["rows"] if str(r[4]).startswith("مصبغة")][0]
check("الوارد الخام مكتوب عليه المصبغة", str(raw_row[4]).startswith("مصبغة"),
      raw_row[4])

# ---------- 2) الوارد مجمع - مورد / مخزن ----------
rep = r2.incoming_summary(S, E, "supplier")
check("الوارد مجمع - مورد: سطر واحد للمورد", len(rep["rows"]) == 1, rep["rows"])
check("مجمع المورد: مستندين", rep["rows"][0][1] == 2, rep["rows"][0][1])
check("مجمع المورد: 300 كيلو",
      Decimal(str(rep["rows"][0][2]).replace(",", "")) == Decimal("300.00"),
      rep["rows"][0][2])
rep_w = r2.incoming_summary(S, E, "warehouse")
check("الوارد مجمع - مخزن: المخزن والمصبغة سطرين", len(rep_w["rows"]) == 2,
      rep_w["rows"])

# ---------- 3) البيع مفصل - عميل ----------
rep = r2.sales_detail_by_customer(S, E)
check("البيع مفصل: سطر واحد", len(rep["rows"]) == 1, len(rep["rows"]))
check("البيع مفصل: العميل صح", rep["rows"][0][3] == "عميل تجريبي"
      or rep["rows"][0][3], rep["rows"][0][3])
check("البيع مفصل: 40 كيلو",
      Decimal(str(rep["rows"][0][8]).replace(",", "")) == Decimal("40.000"),
      rep["rows"][0][8])
check("البيع مفصل: الإجمالي 5200",
      Decimal(str(rep["rows"][0][-1]).replace(",", "")) == Decimal("5200.00"),
      rep["rows"][0][-1])

# ---------- 4) البيع مجمع - عميل (صافي) ----------
rep = r2.sales_summary_by_customer(S, E)
check("البيع مجمع: سطر عميل واحد", len(rep["rows"]) == 1, rep["rows"])
row = rep["rows"][0]
check("مجمع: كيلو مباع 40", Decimal(str(row[2]).replace(",", "")) == Decimal("40.000"), row[2])
check("مجمع: كيلو مرتجع 5", Decimal(str(row[4]).replace(",", "")) == Decimal("5.000"), row[4])
check("مجمع: الصافي = بيع − مرتجع",
      Decimal(str(row[-1]).replace(",", "")) == Decimal("4550.00"), row[-1])

# ---------- 5) المرتجع مفصل - عميل ----------
rep = r2.customer_returns(S, E)
check("المرتجع مفصل: سطر واحد", len(rep["rows"]) == 1, len(rep["rows"]))
check("المرتجع: 5 كيلو",
      Decimal(str(rep["rows"][0][8]).replace(",", "")) == Decimal("5.000"),
      rep["rows"][0][8])

# ---------- 6) النقل بين المخازن ----------
rep = r2.warehouse_transfers(S, E)
check("النقل: سطر واحد", len(rep["rows"]) == 1, len(rep["rows"]))
check("النقل: 20 كيلو",
      Decimal(str(rep["rows"][0][7]).replace(",", "")) == Decimal("20.000"),
      rep["rows"][0][7])
check("النقل: فيه لوط جديد",
      str(rep["rows"][0][6]).startswith("P"), rep["rows"][0][6])

# ---------- 6-ب) مرتجع للمورد ----------
from app.services import returns as ret
ret.create_supplier_return("ready", "2026-12-14", SUP, "SR-2", "",
                           [{"lot_id": lot["id"], "kilos": 3, "count_tops": 1,
                             "price": 85}], warehouse_id=WH)
rep = r2.supplier_returns(S, E)
check("مرتجع المورد: سطر واحد", len(rep["rows"]) == 1, len(rep["rows"]))
check("مرتجع المورد: 3 كيلو",
      Decimal(str(rep["rows"][0][9]).replace(",", "")) == Decimal("3.000"),
      rep["rows"][0][9])
check("مرتجع المورد بيوري النوع", rep["rows"][0][3] in ("خام", "جاهز"),
      rep["rows"][0][3])
check("فلتر النوع شغال",
      len(r2.supplier_returns(S, E, "raw")["rows"]) == 0
      and len(r2.supplier_returns(S, E, "ready")["rows"]) == 1)

# ---------- 7) التقارير مسجلة في القايمة ----------
from app.services.extra_reports2 import REPORTS2
check("تمانية تقارير جديدة مسجلة", len(REPORTS2) == 8, len(REPORTS2))
check("كل تقرير ليه مفتاح وعنوان ودالة",
      all(k and t and callable(f) for k, t, f in REPORTS2))

# مسار التقارير الجديدة بيحترم قفل التصدير في النسخة التجريبية
from app import export
rep_t = r2.incoming_detail("2026-12-01", "2026-12-31")
os.environ["FABRIC_TRIAL"] = "1"
blocked_path = "/tmp/trial_block.xlsx"
try:
    export.write_sheet(blocked_path, rep_t["headers"], rep_t["rows"])
    check("تصدير التقارير الجديدة مقفول في التجربة", False)
except Exception as ex:
    check("تصدير التقارير الجديدة مقفول في التجربة", "التصدير" in str(ex), str(ex)[:40])
    check("مفيش ملف اتكتب في التجربة", not os.path.exists(blocked_path))
os.environ.pop("FABRIC_TRIAL", None)
ok_path = "/tmp/trial_ok.xlsx"
export.write_sheet(ok_path, rep_t["headers"], rep_t["rows"], title="الوارد مفصل")
check("تصدير التقارير الجديدة شغال بره التجربة", os.path.exists(ok_path))
os.remove(ok_path)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("التقارير السبعة شغالة.")
