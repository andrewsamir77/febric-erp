"""قياس الأداء على بيانات سنتين (perf_run).

بيقيس: فتح البرنامج، كل شاشة، كل تقرير، حفظ فاتورة سطر واحد، حفظ فاتورة 100 سطر،
إلغاء، ونسخة احتياطية/استرجاع. median وp95 لكل بند.

التشغيل: python3 qa/perf.py
"""
import json
import os
import statistics
import subprocess
import sys
import time
from decimal import Decimal

REPO = "/workspace/feb"
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication                       # noqa: E402

from app import auth, db, screens                                 # noqa: E402
from app.services import (context, documents, extra_reports,      # noqa: E402
                          extra_reports2, extra_reports3, financials,
                          pricing, purchases, reports as rep, sales,
                          stock_inquiry, stock_value)

D = Decimal
RUNS = int(os.environ.get("PERF_RUNS", "5"))
OUT = {}


def measure(name, fn, runs=RUNS):
    times = []
    last = None
    for _ in range(runs):
        t = time.perf_counter()
        try:
            last = fn()
            ok = True
        except Exception as ex:
            last = str(ex)[:120]
            ok = False
        times.append(time.perf_counter() - t)
        if not ok:
            break
    times.sort()
    med = statistics.median(times)
    p95 = times[min(len(times) - 1, int(round(0.95 * (len(times) - 1))))]
    OUT[name] = {"median": round(med, 3), "p95": round(p95, 3),
                 "runs": len(times), "ok": ok, "note": "" if ok else str(last)}
    print("%-46s median %.3fs  p95 %.3fs %s"
          % (name, med, p95, "" if ok else "FAILED: " + str(last)), flush=True)
    return last


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", default="all")
    ap.add_argument("--out", default="/tmp/perf_results.json")
    args = ap.parse_args()
    phase = args.phase

    app = QApplication.instance() or QApplication([])
    t0 = time.perf_counter()
    session = auth.login("admin", "admin")
    context.set_user(session)
    startup = time.perf_counter() - t0
    OUT["startup_login"] = {"median": round(startup, 3), "p95": round(startup, 3),
                            "runs": 1, "ok": True, "note": ""}
    print("login %.3fs" % startup, flush=True)

    from app.ui.main_window import MainWindow
    if phase in ("all", "start"):
        measure("startup_main_window", lambda: MainWindow(session), runs=3)

    # الشاشات
    keys = []
    for s in screens.SCREENS:
        if s.key not in keys and s.key != "codes_home":
            keys.append(s.key)
    if phase in ("all", "screens"):
        win = MainWindow(session)
        for key in keys:
            measure("screen:" + key, lambda k=key: win.build_page(k), runs=3)
    if phase in ("start", "screens"):
        json.dump(OUT, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return

    # التقارير
    for mod, lst in ((extra_reports, extra_reports.REPORTS),
                     (extra_reports2, extra_reports2.REPORTS2),
                     (extra_reports3, extra_reports3.REPORTS3)):
        for k, title, fn in lst:
            measure("report:" + k,
                    lambda f=fn: f("2025-01-01", "2026-12-31"), runs=3)
    measure("report:trial_balance",
            lambda: financials.trial_balance("2025-01-01", "2026-12-31"), runs=3)
    measure("report:income_statement",
            lambda: financials.income_statement("2025-01-01", "2026-12-31"), runs=3)
    measure("report:balance_sheet", lambda: financials.balance_sheet("2026-12-31"), runs=3)
    measure("report:stock_by_lot", lambda: stock_inquiry.rows_for(None, None), runs=3)
    measure("report:stock_value",
            lambda: stock_value.total_value(stock_value.lots_with_cost(stage="ready")), runs=3)
    measure("report:customer_statement", lambda: rep.customer_statement(1), runs=3)
    measure("report:supplier_statement", lambda: rep.supplier_statement(1), runs=3)

    # حفظ فاتورة: لوط كبير من الخدمات
    if phase in ("all", "write"):
        run_writes()
    json.dump(OUT, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved", args.out)


def run_writes():
    p = purchases.create_purchase("ready", "2026-06-01", 1, 1, "PERF", "",
                                  [{"product_id": 1, "color_id": 1, "kilos": 20000,
                                    "count_tops": 2000}])
    purchases.set_prices(p["doc_id"], {r["id"]: "50"
                                       for r in purchases.lines_with_ids(p["doc_id"])})
    lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s",
                   (p["doc_id"],))[0]["lot_id"]
    pricing.set_lot_sale_price(lot, "120")

    def one_line():
        return sales.create_sale("2026-06-05", 1, None, "credit", "P1", "",
                                 [{"lot_id": lot, "kilos": D("1"), "count_tops": 1,
                                   "price": D("120")}], warehouse_id=1)

    def hundred_lines():
        lines = [{"lot_id": lot, "kilos": D("1"), "count_tops": 1, "price": D("120")}
                 for _ in range(100)]
        return sales.create_sale("2026-06-05", 1, None, "credit", "P100", "",
                                 lines, warehouse_id=1)

    last = measure("save_invoice_1_line", one_line, runs=3)
    measure("save_invoice_100_lines", hundred_lines, runs=3)
    inv = one_line()
    measure("cancel_invoice", lambda: documents.cancel_document(
        "sales_invoices", one_line()["doc_id"], "قياس"), runs=3)

    # نسخة احتياطية/استرجاع
    dump = "/tmp/perf_backup.dump"
    t = time.perf_counter()
    subprocess.run(["pg_dump", "-h", "127.0.0.1", "-p", "5544", "-U", "sandbox",
                    "-Fc", "-f", dump, "perf_run"], check=True,
                   env=dict(os.environ, PGPASSWORD=""))
    OUT["backup_pg_dump"] = {"median": round(time.perf_counter() - t, 3),
                             "p95": round(time.perf_counter() - t, 3), "runs": 1,
                             "ok": True, "note": "%d bytes" % os.path.getsize(dump)}
    print("backup %.3fs %d bytes" % (time.perf_counter() - t, os.path.getsize(dump)), flush=True)
    t = time.perf_counter()
    subprocess.run(["psql", "-h", "127.0.0.1", "-p", "5544", "-U", "sandbox",
                    "-d", "postgres", "-c", "DROP DATABASE IF EXISTS perf_restore",
                    "-c", "CREATE DATABASE perf_restore"], check=True, capture_output=True)
    subprocess.run(["pg_restore", "-h", "127.0.0.1", "-p", "5544", "-U", "sandbox",
                    "-d", "perf_restore", dump], check=False, capture_output=True)
    OUT["restore_pg_restore"] = {"median": round(time.perf_counter() - t, 3),
                                 "p95": round(time.perf_counter() - t, 3), "runs": 1,
                                 "ok": True, "note": ""}
    print("restore %.3fs" % (time.perf_counter() - t), flush=True)

    counts = {}
    for table in ("customers", "lots", "sales_invoices", "sales_invoice_lines",
                  "stock_ledger", "journal_entries", "journal_lines"):
        counts[table] = db.query("SELECT COUNT(*) AS n FROM " + table)[0]["n"]
    OUT["_counts"] = counts
    json.dump(OUT, open("/tmp/perf_results.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps(counts, ensure_ascii=False))


if __name__ == "__main__":
    main()
