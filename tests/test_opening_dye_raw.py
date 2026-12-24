"""خام المصابغ الافتتاحي بيتسجل «مش مستلم» علشان ينفع يتستلم ويتحول.

مراجعة 25 ديسمبر، بند 23: كان بيتحفظ received = TRUE، فالبرنامج كان بيرفض
استلامه من المصبغة ورفض تحويله.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import auth, db, demo_seed
from app.services import codes, context, dye, opening

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
demo_seed.seed()
context.set_user(auth.login("admin", "admin"))
TODAY = "2026-12-23"
WH = db.query("SELECT id FROM warehouses ORDER BY id LIMIT 1")[0]["id"]
DH = codes.save("dyehouses", None, {"name": "مصبغة الافتتاحي"})

opening.save_opening("raw_at_dyers", "2026-12-01", [
    {"lot_no": "OPN-DH/1", "product_id": 1, "kilos": 50, "count_tops": 5,
     "cost_per_kg": 40, "dyehouse_id": DH}])
lot = db.query("SELECT id, received, stage, dyehouse_id FROM lots "
               "WHERE lot_no = 'OPN-DH/1'")[0]
check("اللوط الافتتاحي اتعمل خام عند المصبغة", lot["stage"] == "raw", lot["stage"])
check("ومتسجل إنه لسه ما اتستلمش", lot["received"] is False, lot["received"])
check("ورايح للمصبغة الصح", lot["dyehouse_id"] == DH, lot["dyehouse_id"])

shown = [r["id"] for r in dye.raw_lots_for_dyehouse(DH)]
check("ظاهر في شاشة استلام المصبغة", lot["id"] in shown, shown)

rec = dye.create_dye_receipt(TODAY, DH, WH, "OPN-N1", "", [
    {"lot_id": lot["id"], "raw_kilos": 50, "finished_kilos": 45, "count_tops": 5,
     "dye_price": "3", "pack_price": "0"}])
after = db.query("SELECT stage, received FROM lots WHERE id = %s", (lot["id"],))[0]
check("الاستلام اشتغل من غير ما يترفض", rec["doc_id"] is not None)
check("واللوط بقى مصبوغ ومستلم", after["stage"] == "dyed" and after["received"] is True,
      (after["stage"], after["received"]))

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات خام المصابغ الافتتاحي نجحت.")
