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
                      ("--locale=C", "initdb بـ locale=C"),
                      ("app.trial_build", "الـ hidden-import لمدة التجربة")):
    check(label, needle in build)

print()
print("FAILED: " + ", ".join(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
