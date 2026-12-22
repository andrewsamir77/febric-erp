"""اختبار القايمة الجانبية الجديدة (7 أقسام زي برنامج العميل القديم).

• 7 أقسام بالترتيب: الإعدادات، التكويد، مخزن الخيوط، مخزن الخام، مخزن الجاهز،
  التخطيط، التقارير.
• كل شاشة ظاهرة في البرنامج موجودة في القايمة، والمخفية مش موجودة.
• كل مفتاح في القايمة له شاشة وله صلاحية — مفيش مفتاح بيضيع.
• الشاشات الأربعة اللي مستنية قرار العميل لسه موجودة وممكن تتفتح.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import auth, db
from app.screens import (BY_KEY, NAV, SCREENS, SECTION_CODES, SECTION_ORDER,
                         SECTION_PLAN, SECTION_RAW, SECTION_READY,
                         SECTION_REPORTS, SECTION_SETTINGS, SECTION_YARN,
                         nav_sections)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
auth_screens = dict(auth.SCREENS)

# ---------- 1) الأقسام السبعة ----------
check("سبعة أقسام بالترتيب",
      SECTION_ORDER == [SECTION_SETTINGS, SECTION_CODES, SECTION_YARN,
                        SECTION_RAW, SECTION_READY, SECTION_PLAN,
                        SECTION_REPORTS], SECTION_ORDER)
check("القايمة فيها سبع أقسام", len(NAV) == 7, len(NAV))

# ---------- 2) كل شاشة ظاهرة موجودة في القايمة ----------
nav_keys = [k for _sec, groups in NAV for _g, keys in groups for k in keys]
nav_set = set(nav_keys)
visible = {s.key for s in SCREENS if not s.hidden}
missing = visible - nav_set
check("كل شاشة ظاهرة موجودة في القايمة", not missing, missing)
hidden_in_nav = {s.key for s in SCREENS if s.hidden} & nav_set
check("المخفية مش في القايمة", not hidden_in_nav, hidden_in_nav)

# ---------- 3) المفاتيح سليمة ----------
unknown = [k for k in nav_keys if k not in BY_KEY]
check("كل مفتاح في القايمة له شاشة", not unknown, unknown)
no_perm = [k for k in nav_keys if k not in auth_screens]
check("كل مفتاح في القايمة له صلاحية", not no_perm, no_perm)

# ---------- 4) كل قسم فيه شاشات فعلية ----------
for section, rows in nav_sections():
    total = sum(len(screens) for _g, screens in rows)
    check(f"القسم «{section}» فيه شاشات", total > 0, total)

# ---------- 5) المخازن بتملك حركتها وتقاريرها ----------
ready = {s.key for _g, screens in dict(nav_sections())[SECTION_READY]
         for s in screens}
raw = {s.key for _g, screens in dict(nav_sections())[SECTION_RAW]
       for s in screens}
check("مخزن الجاهز فيه أوامر شراء الجاهز", "po_ready" in ready)
check("مخزن الجاهز فيه استلام المصبغة", "dye_receipt" in ready)
check("مخزن الجاهز فيه تقارير رصيده",
      {"stock_lot_ready", "stock_total_ready", "stock_value_ready"} <= ready)
check("مخزن الخام فيه أمر شراء خام", "po_raw" in raw)
check("مخزن الخام فيه تقارير رصيده",
      {"stock_lot_raw", "stock_total_raw", "stock_value_raw"} <= raw)
check("البيع متاح من المخزنين", "sales_invoice" in ready and "sales_invoice" in raw)

# ---------- 6) التسعير بقى جوه المخزن، مش قسم لوحده ----------
check("مفيش قسم اسمه التسعير",
      not any(sec == "التسعير" for sec, _rows in NAV))
check("تسعير الخام جوه مخزن الخام", "pricing_raw" in raw)
check("تسعير الجاهز جوه مخزن الجاهز", "pricing_ready" in ready)
check("تسعير المسابك جوه مخزن الجاهز", "pricing_dye" in ready)

# ---------- 7) الشاشات الأربعة المستنية قراره لسه موجودة ----------
for key in ("yarn_pricing", "mfg_pricing", "shaping_pricing", "yarn_balance"):
    check(f"الشاشة {key} لسه موجودة ومتاحة", key in nav_set and key in BY_KEY)

# ---------- 8) التكويد بقى شاشات فرعية مش شاشة واحدة ----------
codes = {s.key for _g, screens in dict(nav_sections())[SECTION_CODES]
         for s in screens}
check("التكويد فيه العملاء لوحدهم", "customers" in codes)
check("التكويد فيه الموردين لوحدهم", "suppliers" in codes)
check("التكويد فيه 12 شاشة", len(codes) == 12, len(codes))

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات القايمة نجحت.")
