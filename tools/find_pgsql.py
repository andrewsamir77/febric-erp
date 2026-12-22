"""بيدوّر على ملفات PostgreSQL الموجودة على الجهاز وينسخها في build_win\\pgsql.

الهدف: بناء الديمو من غير أي خطوة نسخ يدوي. لو المستخدم عنده نسخة قديمة من
المشروع أو dist مبني قبل كده، السكربت بيلاقي `pgsql` جواها وينسخها.

الاستخدام:
    python tools\\find_pgsql.py                (بيدوّر في Downloads/Desktop/Documents)
    python tools\\find_pgsql.py --from "C:\\path\\to\\pgsql"
    python tools\\find_pgsql.py --check        (بيفحص build_win\\pgsql بس)

بيرجع 0 لو build_win\\pgsql جاهز وسليم، و1 لو ملقاش أو النسخة تالفة.
"""

import argparse
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEST = os.path.join(ROOT, "build_win", "pgsql")
MAX_DEPTH = 5


def search_roots():
    home = os.path.expanduser("~")
    names = ["Downloads", "Desktop", "Documents",
             os.path.join("OneDrive", "Downloads"),
             os.path.join("OneDrive", "Desktop"),
             os.path.join("OneDrive", "Documents")]
    roots = [os.path.join(home, n) for n in names]
    roots.append(ROOT)
    return [r for r in roots if os.path.isdir(r)]


def looks_like_pgsql(path):
    return (os.path.isfile(os.path.join(path, "bin", "initdb.exe"))
            or os.path.isfile(os.path.join(path, "bin", "initdb")))


def has_bki(path):
    for sub in ("share", os.path.join("share", "postgresql")):
        if os.path.exists(os.path.join(path, sub, "postgres.bki")):
            return True
    return False


def bki_path(path):
    for sub in ("share", os.path.join("share", "postgresql")):
        cand = os.path.join(path, sub, "postgres.bki")
        if os.path.exists(cand):
            return cand
    return None


def bki_has_nul(path):
    try:
        with open(path, "rb") as f:
            return b"\x00" in f.read(400000)
    except Exception:
        return False


def find_candidates(roots):
    found = []
    for root in roots:
        base_depth = root.rstrip(os.sep).count(os.sep)
        for base, dirs, _files in os.walk(root):
            depth = base.count(os.sep) - base_depth
            if depth > MAX_DEPTH:
                dirs[:] = []
                continue
            # مجلدات مش محتاجة نتفرج عليها
            dirs[:] = [d for d in dirs
                       if d.lower() not in ("node_modules", "__pycache__",
                                            "appdata", ".git", "windows")]
            if os.path.basename(base).lower() in ("pgsql", "postgres", "pgsql-win") \
                    and looks_like_pgsql(base) and has_bki(base):
                found.append(base)
    # الأحدث أولًا
    found.sort(key=lambda p: _mtime(os.path.join(p, "bin")), reverse=True)
    return found


def _mtime(path):
    try:
        return os.path.getmtime(path)
    except Exception:
        return 0


def validate(path):
    """بيرجع نص المشكلة أو None لو سليم."""
    if not looks_like_pgsql(path):
        return "initdb مش موجود في bin"
    bki = bki_path(path)
    if not bki:
        return "share\\postgres.bki مش موجود (نسخة ناقصة)"
    if bki_has_nul(bki):
        return ("share\\postgres.bki فيه بايتات غريبة (الملف تالف — غالبًا اتفتح "
                "أو اتنقل على ماك/فولدر مشترك)")
    return None


def install(src, dest=DEST):
    if os.path.abspath(src) == os.path.abspath(dest):
        return 0
    print(f"[*] Copying PostgreSQL from: {src}")
    print(f"[*]                   to: {dest}")
    if os.path.isdir(dest):
        shutil.rmtree(dest, ignore_errors=True)
    # مجلد data جوه pgsql معناه قاعدة بيانات شغّالة — مينفعش تتنقل ولا تتسلّم.
    skipped = os.path.isdir(os.path.join(src, "data"))
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns("data"))
    if skipped:
        print("[!] skipped pgsql\\data (a live cluster is never copied or shipped)")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="لاقي PostgreSQL وانسخها لـ build_win")
    ap.add_argument("--from", dest="src", help="مسار pgsql مباشرة")
    ap.add_argument("--dest", default=DEST)
    ap.add_argument("--check", action="store_true", help="افحص الموجود بس")
    args = ap.parse_args(argv)

    dest = os.path.abspath(args.dest)

    if args.check:
        problem = validate(dest) if os.path.isdir(dest) else "مفيش مجلد pgsql"
        if problem:
            print(f"[ERROR] build_win\\pgsql: {problem}")
            return 1
        print("[OK] build_win\\pgsql جاهزة")
        return 0

    if os.path.isdir(dest) and not args.src:
        problem = validate(dest)
        if problem is None:
            print(f"[OK] build_win\\pgsql موجودة وسليمة: {dest}")
            return 0
        print(f"[!] build_win\\pgsql موجودة بس فيها مشكلة: {problem}")

    sources = [args.src] if args.src else find_candidates(search_roots())
    if not sources:
        print("[ERROR] مفيش مجلد pgsql فيه bin\\initdb.exe وshare\\postgres.bki")
        print("        دوّرت في: Downloads, Desktop, Documents, ومجلد المشروع")
        print("        الحل: فك ضغط ملف PostgreSQL الرسمي وحط مجلده باسم")
        print(f"        {dest}")
        return 1

    problems = []
    for src in sources:
        problem = validate(src)
        if problem:
            problems.append((src, problem))
            print(f"[!] تجاهلت: {src} — {problem}")
            continue
        install(src, dest)
        problem = validate(dest)
        if problem:
            print(f"[ERROR] النسخ مش سليم: {problem}")
            return 1
        print(f"[OK] build_win\\pgsql جاهزة (من: {src})")
        return 0

    print("[ERROR] كل النسخ اللي لقيتها فيها مشكلة:")
    for src, problem in problems[:5]:
        print(f"        {src}: {problem}")
    print("        الحل: فك ضغط PostgreSQL الرسمي جوه ويندوز وحاول تاني.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
