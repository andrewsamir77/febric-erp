#!/usr/bin/env python3
"""تشخيص عيب الإلغاء في seed 1276: بنعيد التسلسل لخطوة 38 وبعدها نلغي إذن الاستلام
ونقارن حالة اللوطات والحساب 1310 قبل وبعد."""
import importlib.util
import os
import random
import sys
from decimal import Decimal as D

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

spec = importlib.util.spec_from_file_location("fz", os.path.join(REPO, "qa", "fuzz.py"))
fz = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fz)
from app import db                                                # noqa: E402
from app.errors import BusinessError                              # noqa: E402
from app.services import documents                                # noqa: E402


def dump(tag):
    print(f"\n=== {tag} ===")
    print("1310 =", fz.bal("1310"), " calc =",
          D(str(fz.stock_value.total_value(fz.stock_value.lots_with_cost(stage="raw")))))
    for r in db.query("SELECT id,lot_no,stage,kilos,received,cost_per_kg,dyehouse_id,"
                      "parent_lot_id,status FROM lots ORDER BY id"):
        print("   lot:", dict(r))
    for r in db.query("SELECT id,doc_id,lot_id,raw_kilos,finished_kilos,stock_posted,"
                      "remainder_lot_id,sent_kilos,color_id FROM dye_receipt_lines "
                      "ORDER BY id"):
        print("   line:", dict(r))
    for r in db.query("SELECT id,sys_no,status,priced FROM dye_receipts ORDER BY id"):
        print("   doc:", dict(r))
    for r in db.query("SELECT e.id,e.description,l.debit,l.credit FROM journal_lines l "
                      "JOIN accounts a ON a.id=l.account_id "
                      "JOIN journal_entries e ON e.id=l.entry_id "
                      "WHERE a.code='1310' ORDER BY e.id"):
        print("   1310:", dict(r))


def main(seed=1276, upto=39):
    fz.build_template()
    fz.clone_run_db()
    random.seed(seed)
    made = []
    first = random.choice([fz.op_purchase_ready, fz.op_purchase_raw])
    d = first()
    made.append((d["table"], d["id"]))
    for step in range(upto):
        name, fn, _w = random.choices(fz.OPS, weights=[o[2] for o in fz.OPS])[0]
        try:
            doc = fz.op_cancel(made) if fn is None else fn()
        except BusinessError as ex:
            doc = None
        except Exception as ex:                        # noqa: BLE001
            print("DEFECT", step, name, ex)
            doc = None
        else:
            if doc and not doc.get("cancelled"):
                made.append((doc["table"], doc["id"]))
        if step % 5 == 4:
            for _n, mf in fz.must_reject_ops():
                try:
                    mf()
                except Exception:                      # noqa: BLE001
                    pass
        print(f"step {step:2d} {name:20s} {doc}")
    dump("قبل الإلغاء")
    target = db.query("SELECT id FROM dye_receipts WHERE status='posted' "
                      "ORDER BY id DESC LIMIT 1")[0]["id"]
    print("\nهنيجي نلغي إذن الاستلام id =", target)
    documents.cancel_document("dye_receipts", target, "تشخيص")
    dump("بعد الإلغاء")


if __name__ == "__main__":
    main()
