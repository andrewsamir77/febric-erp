"""اختبار ملفات البناء: كل ملفات .bat لازم تكون CRLF وبالإنجليزية (ASCII) فقط.

سبب الاختبار: cmd.exe بيفشل في تشغيل سكربت .bat لو أسطره LF، والنصوص العربية
في UTF-8 بتطلع رموز غريبة في كونسول ويندوز (CP1256). حصلت المشكلة دي فعلًا
على جهاز البناء، فالاختبار بيمنعها تتكرر.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {".git", "dist", "build", "__pycache__", "backups", "pgsql"}

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def walk(suffix):
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if name.lower().endswith(suffix):
                yield os.path.join(base, name)


bats = sorted(walk(".bat"))
check("فيه ملفات .bat في المشروع", len(bats) >= 4, len(bats))

for path in bats:
    rel = os.path.relpath(path, ROOT)
    data = open(path, "rb").read()
    crlf = data.count(b"\r\n")
    lf = data.count(b"\n")
    check(f"{rel}: كل الأسطر CRLF", crlf == lf and lf > 0, f"CRLF={crlf} LF={lf}")
    check(f"{rel}: مفيهوش CR لوحده", data.replace(b"\r\n", b"").count(b"\r") == 0)
    bad = [b for b in data if b > 127]
    check(f"{rel}: ASCII بس (من غير عربي)", not bad, f"{len(bad)} بايت")

for path in sorted(walk(".sh")):
    rel = os.path.relpath(path, ROOT)
    data = open(path, "rb").read()
    check(f"{rel}: LF مش CRLF", data.count(b"\r") == 0)

build = open(os.path.join(ROOT, "build_win", "build.bat"), "rb").read().decode("ascii")
for needle, label in (("TRIAL_DAYS", "مدة التجربة إعداد في build.bat"),
                      ("pgdata_template", "بناء قاعدة بيانات جاهزة"),

                      ("app.trial_build", "الـ hidden-import لمدة التجربة")):
    check(label, needle in build)

# مسارات مطلقة وأوامر بتوقف البناء فعلًا (initdb بيرفض -L نسبي)
check("build.bat بيستخدم مسار مطلق للـ dist",
      'set "DIST=%ROOT%\\dist\\AlGehanyTexDemo"' in build)
check("build.bat بيستدعي make_template.py بمسار مطلق",
      'python "%ROOT%\\tools\\make_template.py" --dist "%DIST%"' in build)
check("build.bat مفيهوش كتل أوامر (parenthesised blocks)",
      "if errorlevel 1 (" not in build)
check("كل فشل بيروح على label بيخرج بكود خطأ",
      ":bad_template" in build and ":bad_copy" in build and ":fail" in build)
check("build.bat مبيرجعش نجاح غير في الآخر", build.count("exit /b 0") == 1)
check("build.bat بيتأكد من PG_VERSION بعد القالب",
      'if not exist "%DIST%\\pgdata_template\\PG_VERSION" goto :bad_template' in build)

mt_path = os.path.join(ROOT, "tools", "make_template.py")
check("سكربت القالب موجود", os.path.exists(mt_path))
mt = open(mt_path, encoding="utf-8").read()
check("سكربت القالب بيحوّل المسارات لمطلقة",
      "os.path.abspath(args.dist)" in mt and '["-L", os.path.abspath(share)]' in mt)
check("سكربت القالب بيتأكد من النتيجة وبيرجع فشل",
      "PG_VERSION" in mt and "return 1" in mt)
check("build.bat بيلاقي pgsql لوحده",
      "tools\\find_pgsql.py" in build and ":have_pgsql" in build)
fp = os.path.join(ROOT, "tools", "find_pgsql.py")
check("سكربت البحث عن pgsql موجود", os.path.exists(fp))
fp_src = open(fp, encoding="utf-8").read()
check("سكربت البحث بيفحص postgres.bki",
      "postgres.bki" in fp_src and "bki_has_nul" in fp_src)
check("سكربت البحث بيدوّر في Downloads",
      "Downloads" in fp_src and "Desktop" in fp_src)
check("initdb في سكربت القالب بـ locale=C", '"--locale=C"' in mt)
check("سكربت القالب بيمسح متغيرات البيئة الموروثة", '"PGCLIENTENCODING"' in mt)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
