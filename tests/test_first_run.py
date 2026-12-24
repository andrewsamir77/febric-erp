"""أول تشغيل على قاعدة جديدة: البرنامج بيزرع الديمو حتى لو مش نسخة تجريبية.

من غير كده النسخة اللي بتتسلّم للمراجعة (من غير trial.flag) كانت هتفتح قاعدة
فاضية مفيش فيها شغل، وكل الشاشات تطلع فاضية.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import auth, db, demo_seed, trial

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()

# الحالة اللي البرنامج بيعتمد عليها: القاعدة جديدة = مفيش أصناف
with db.transaction() as cur:
    for t in ("products",):
        cur.execute(f"DELETE FROM {t}")
check("القاعدة جديدة (مفيش أصناف)", not demo_seed.already_seeded())

check("النسخة العادية (مش تجريبية) مش هتقفل", trial.is_trial() is False)
if trial.is_trial() or not demo_seed.already_seeded():
    seeded = demo_seed.seed()
check("الديمو اتزرع", db.query("SELECT count(*) AS n FROM products")[0]["n"] > 0)
check("بقى فيه شغل جاهز",
      db.query("SELECT count(*) AS n FROM lots")[0]["n"] > 0,
      db.query("SELECT count(*) AS n FROM lots")[0]["n"])
admin = auth.login("admin", "admin")
check("الدخول بحساب المدير شغال", admin is not None and admin.username == "admin",
      getattr(admin, "username", None))
check("مش هيزرع تاني", demo_seed.already_seeded() and demo_seed.seed() is False)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("أول تشغيل بيجهّز الديمو صح.")
