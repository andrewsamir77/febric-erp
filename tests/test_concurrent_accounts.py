"""مستخدمين في نفس اللحظة على نفس الخزينة/العميل: مستندين، رقمين، ومفيش خطأ خام.

الحساب التفصيلي للطرف بيتعمل أول مرة عند أول مستند. لو اتنين عملوا المستند في
نفس اللحظة، INSERT متكرر على نفس الكود كان بيرمي duplicate key خام للمستخدم.
"""
import os
import sys
import threading
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.services import cash, codes, context

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "sample_data.sql"), encoding="utf-8") as f:
    db.query(f.read())
user = auth.login("admin", "admin")
context.set_user(user)

T = codes.save("treasuries", None, {"name": "خزينة التزامن", "kind": "cash"})
CUS = codes.save("customers", None, {"name": "عميل التزامن"})

results = []
lock = threading.Lock()


def worker():
    context.set_user(user)
    try:
        r = cash.create_receipt("2026-12-14", CUS, Decimal("100"), "cash", T)
        out = ("ok", r["sys_no"])
    except Exception as ex:  # noqa: BLE001
        out = ("err", "%s: %s" % (type(ex).__name__, str(ex)[:70]))
    with lock:
        results.append(out)


threads = [threading.Thread(target=worker) for _ in range(2)]
for t in threads:
    t.start()
for t in threads:
    t.join()

oks = [r for r in results if r[0] == "ok"]
errs = [r for r in results if r[0] == "err"]
check("الاتنين اتحفظوا", len(oks) == 2, results)
check("مفيش خطأ قاعدة خام", not errs, errs)
nums = [r[1] for r in oks]
check("رقمين مختلفين", len(set(nums)) == 2, nums)
dup = db.query("SELECT count(*) AS n FROM (SELECT sys_no FROM receipts "
               "GROUP BY sys_no HAVING count(*) > 1) x")[0]["n"]
check("مفيش مستندين بنفس الرقم الآلي", dup == 0, dup)
rows = db.query("SELECT count(*) AS n FROM receipts")[0]["n"]
check("عدد السندات 2", rows == 2, rows)
acc = db.query("SELECT count(*) AS n FROM accounts WHERE party_type = 'treasury' "
               "AND party_id = %s", (T,))[0]["n"]
check("حساب الخزينة اتعمل مرة واحدة", acc == 1, acc)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
