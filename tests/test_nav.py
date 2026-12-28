"""اختبار القايمة الجانبية الجديدة (7 أقسام زي برنامج العميل القديم).

• 8 أقسام بالترتيب: الإعدادات، الخزينة والمصروفات، التكويد، مخزن الخام،
  مخزن الجاهز، الأرصدة الافتتاحية، التخطيط، التقارير.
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
                         SECTION_REPORTS, SECTION_SETTINGS, SECTION_TREASURY,
                         nav_sections)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


db.init_schema()
auth_screens = dict(auth.SCREENS)

# ---------- 1) الأقسام السبعة ----------
check("ثمانية أقسام بالترتيب",
      SECTION_ORDER == [SECTION_SETTINGS, SECTION_TREASURY, SECTION_CODES,
                        SECTION_RAW, SECTION_READY, "الأرصدة الافتتاحية",
                        SECTION_PLAN, SECTION_REPORTS],
      SECTION_ORDER)
check("القايمة فيها ثمانية أقسام", len(NAV) == 8, len(NAV))
check("الأرصدة الافتتاحية قسم لوحدها مش تحت المخزن",
      any(sec == "الأرصدة الافتتاحية"
          and any("opening" in keys for _g, keys in groups)
          for sec, groups in NAV),
      [s for s, _g in NAV])

# ---------- 1ب) الخزينة والمصروفات قسم لوحدها، مش جوه الإعدادات ----------
CASH = {"receipts", "payments", "expenses", "partner_withdrawals", "cheques"}
treasury = {s.key for _g, screens in dict(nav_sections())[SECTION_TREASURY]
            for s in screens}
settings = {s.key for _g, screens in dict(nav_sections())[SECTION_SETTINGS]
            for s in screens}
check("الخزينة والمصروفات فيها الخمس شاشات", CASH <= treasury, sorted(CASH - treasury))
check("الخمس شاشات اتشالت من الإعدادات", not (CASH & settings), sorted(CASH & settings))
check("الإعدادات فيها الإعدادات والمستخدمين والاستيراد بس",
      settings == {"settings", "users_admin", "import"}, sorted(settings))
check("القسم الجديد بعد الإعدادات على طول",
      SECTION_ORDER.index(SECTION_TREASURY) == SECTION_ORDER.index(SECTION_SETTINGS) + 1,
      SECTION_ORDER)
check("الخمس شاشات على القسم الجديد في بيانات الشاشة",
      all(BY_KEY[k].section == SECTION_TREASURY for k in CASH),
      {k: BY_KEY[k].section for k in CASH})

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
check("مخزن الجاهز مفيهوش تقارير رصيد (مكانها شجرة التقارير)",
      not ({"stock_lot_ready", "stock_total_ready", "stock_value_ready"} & ready))
check("مخزن الخام فيه أمر شراء خام", "po_raw" in raw)
check("مخزن الخام مفيهوش تقارير رصيد (مكانها شجرة التقارير)",
      not ({"stock_lot_raw", "stock_total_raw", "stock_value_raw"} & raw))

# ---------- 5ب) كل تقرير مرة واحدة، وكل شاشة مرة واحدة ----------
rep = {s.key for _g, screens in dict(nav_sections())[SECTION_REPORTS]
       for s in screens}
check("تقارير المخزون التلاتة في شجرة التقارير",
      {"stock_lot", "stock_total", "stock_value"} <= rep)
check("مفيش تقارير رصيد مكررة في شجرة التقارير",
      not ({"stock_lot_ready", "stock_lot_raw", "stock_total_ready",
            "stock_total_raw", "stock_value_ready", "stock_value_raw"} & rep))

flat = [k for _sec, rows in NAV for _g, keys in rows for k in keys]
# شاشات الحركة اللي بتتكرر في المخزنين عن قصد (العميل ما طلبش شيلها)
ALLOWED = {"sales_invoice", "ret_customer", "stock_adjustment",
           "stock_revaluation", "transfer_wh"}
dups = {k for k in flat if flat.count(k) > 1}
check("مفيش تقرير متكرر في القايمة", not (dups - ALLOWED), sorted(dups - ALLOWED))
check("التكرار المتبقي هو شاشات الحركة المعروفة بس", dups <= ALLOWED, sorted(dups))
visible = [s.key for s in SCREENS if not s.hidden]
missing = sorted(set(visible) - set(flat))
check("كل شاشة ظاهرة موجودة في القايمة", not missing, missing)
hidden_in_nav = sorted({s.key for s in SCREENS if s.hidden} & set(flat))
check("الشاشات المخفية مش في القايمة", not hidden_in_nav, hidden_in_nav)
check("البيع متاح من المخزنين", "sales_invoice" in ready and "sales_invoice" in raw)

# ---------- 6) التسعير بقى جوه المخزن، مش قسم لوحده ----------
check("مفيش قسم اسمه التسعير",
      not any(sec == "التسعير" for sec, _rows in NAV))
check("تسعير الخام جوه مخزن الخام", "pricing_raw" in raw)
check("مفيش تسعير تصنيع ولا تشكيل", "mfg_pricing" not in raw
      and "shaping_pricing" not in ready)
check("تسعير الجاهز جوه مخزن الجاهز", "pricing_ready" in ready)
check("تسعير المصابغ جوه مخزن الجاهز", "pricing_dye" in ready)

# ---------- 7) الخيوط والتصنيع والتشكيل اتشالوا خلاص ----------
gone = ("yarn_purchase", "yarn_issue", "yarn_return", "yarn_pricing",
        "yarn_balance", "mfg_order", "mfg_receipt", "mfg_return", "mfg_pricing",
        "shaping_send", "shaping_receipt", "shaping_pricing", "yarns",
        "factories")
for key in gone:
    check(f"الشاشة {key} اتشالت", key not in BY_KEY and key not in nav_set)

# ---------- 8) التكويد بقى شاشات فرعية مش شاشة واحدة ----------
codes = {s.key for _g, screens in dict(nav_sections())[SECTION_CODES]
         for s in screens}
check("التكويد فيه العملاء لوحدهم", "customers" in codes)
check("التكويد فيه الموردين لوحدهم", "suppliers" in codes)
check("التكويد فيه 10 شاشات", len(codes) == 10, len(codes))

print("")
if fails:
    print(f"{len(fails)} فشل: " + ", ".join(fails))
    sys.exit(1)
print("كل تأكيدات القايمة نجحت.")
