"""أول تشغيل على قاعدة جديدة: بيانات العرض بتتزرع في النسخة التجريبية بس.

النسخة المسلّمة للعميل (من غير trial.flag) بتفتح قاعدة فاضية، والعميل بيعمل
أكواده من شاشة التكويد.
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

# القاعدة جديدة = مفيش أصناف
with db.transaction() as cur:
    cur.execute("DELETE FROM products")
check("القاعدة جديدة (مفيش أصناف)", not demo_seed.already_seeded())

# النسخة العادية: مفيش زرع
check("النسخة العادية (مش تجريبية)", trial.is_trial() is False)
if trial.is_trial():
    demo_seed.seed()
check("النسخة العادية بتفتح فاضية",
      db.query("SELECT count(*) AS n FROM products")[0]["n"] == 0)
check("الدخول بحساب المدير شغال",
      auth.login("admin", "admin") is not None)

# النسخة التجريبية: بتزرع
demo_seed.seed()
check("النسخة التجريبية بتزرع الديمو",
      db.query("SELECT count(*) AS n FROM products")[0]["n"] > 0)
check("بقى فيه شغل جاهز",
      db.query("SELECT count(*) AS n FROM lots")[0]["n"] > 0,
      db.query("SELECT count(*) AS n FROM lots")[0]["n"])
check("مش هيزرع تاني", demo_seed.already_seeded() and demo_seed.seed() is False)

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("أول تشغيل: النسخة العادية فاضية، والتجريبية بتزرع.")
