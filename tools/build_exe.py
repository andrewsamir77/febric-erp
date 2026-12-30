"""بناء نسخة الديمو بـ PyInstaller من غير الاعتماد على PATH.

المشكلة اللي بيحلها: على أجهزة كتير `pyinstaller` مش في PATH، أو موجود في
Scripts بتاع بايثون تاني غير اللي فيه PySide6/psycopg2. السكربت ده بيدوّر على
الـ interpreter الصح بنفسه:

  1. بيجرب `python` اللي في PATH (اللي شغّل السكربت).
  2. `py -3` وكل نسخ بايثون اللي `py -0p` بيعرفها.
  3. أي `python.exe` في المسارات المعتادة (LocalAppData\\Programs\\Python\\...).
  4. آخر حل: `pyinstaller.exe` من أي Scripts.

بيختار أول واحد عنده **كل** المكتبات المطلوبة (PySide6 + psycopg2 + openpyxl
+ PyInstaller)، وبيطبع مساره وإصداره، وبعدها بينادي `-m PyInstaller`.

لو مفيش ولا واحد عنده كل حاجة: بيطبع جدول بكل مرشح وناقصه إيه، وسطر التركيب
الجاهز. بيرجع كود 1.
"""

import argparse
import glob
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REQUIRED = ["PySide6", "psycopg2", "openpyxl", "PyInstaller"]

PYINSTALLER_ARGS = [
    "--noconfirm", "--clean", "--windowed", "--name", "AlGehanyTexDemo",
    "--add-data", os.path.join("app", "migrations") + os.pathsep + os.path.join("app", "migrations"),
    "--add-data", "config.ini" + os.pathsep + ".",
    "--add-data", "sample_data.sql" + os.pathsep + ".",
    "--add-data", os.path.join("app", "ui", "assets") + os.pathsep
    + os.path.join("app", "ui", "assets"),
    "--hidden-import", "psycopg2",
    "--hidden-import", "openpyxl",
    "--hidden-import", "app.trial_build",
    "main.py",
]

# أيقونة البرنامج: بتتحط على الـexe وعلى الاختصار في الإنستولر.
# لو الملف مش موجود البناء بيكمّل بأيقونة PyInstaller الافتراضية.
_ICON = os.path.join(ROOT, "build_win", "app.ico")
if os.path.exists(_ICON):
    PYINSTALLER_ARGS[-1:-1] = ["--icon", _ICON]

PROBE = ("import importlib,sys\n"
         "missing=[]\n"
         "for m in %r:\n"
         "    try:\n"
         "        importlib.import_module(m)\n"
         "    except Exception:\n"
         "        missing.append(m)\n"
         "print('MISSING=' + ','.join(missing))\n"
         "print('VERSION=' + sys.version.split()[0])\n"
         "print('EXE=' + sys.executable)\n")


def _run(cmd, timeout=120):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except Exception as ex:
        return subprocess.CompletedProcess(cmd, 1, "", str(ex))


def python_candidates():
    """بيرجع list of (label, [command...]) مرتبة بالأفضلية."""
    out = []
    seen = set()

    def add(label, cmd):
        key = " ".join(cmd).lower()
        if key not in seen:
            seen.add(key)
            out.append((label, cmd))

    add("python (PATH)", [sys.executable])
    add("py -3", ["py", "-3"])

    if shutil.which("py"):
        listed = _run(["py", "-0p"], timeout=30)
        for line in (listed.stdout or "").splitlines():
            line = line.strip()
            if ":" in line:
                path = line.split(":", 1)[1].strip()
                if path.lower().endswith("python.exe") and os.path.exists(path):
                    add(path, [path])

    patterns = []
    for base in (os.environ.get("LOCALAPPDATA", ""),
                 os.environ.get("APPDATA", ""),
                 os.environ.get("ProgramFiles", ""),
                 os.environ.get("ProgramFiles(x86)", ""),
                 "C:\\"):
        if not base:
            continue
        patterns += [
            os.path.join(base, "Programs", "Python", "Python3*", "python.exe"),
            os.path.join(base, "Python3*", "python.exe"),
            os.path.join(base, "Python", "Python3*", "python.exe"),
        ]
    for pattern in patterns:
        for path in sorted(glob.glob(pattern), reverse=True):
            add(path, [path])

    return out


def launcher_candidates():
    out = []
    patterns = []
    for base in (os.environ.get("APPDATA", ""),
                 os.environ.get("LOCALAPPDATA", ""),
                 "C:\\"):
        if not base:
            continue
        patterns += [
            os.path.join(base, "Python", "Python3*", "Scripts", "pyinstaller.exe"),
            os.path.join(base, "Programs", "Python", "Python3*", "Scripts", "pyinstaller.exe"),
            os.path.join(base, "Python3*", "Scripts", "pyinstaller.exe"),
        ]
    for pattern in patterns:
        for path in sorted(glob.glob(pattern), reverse=True):
            out.append(path)
    return out


def probe(cmd):
    """بيرجع (missing_list, version, executable) أو None لو مشتغلش."""
    res = _run(cmd + ["-c", PROBE % REQUIRED], timeout=60)
    if res.returncode != 0:
        return None
    missing, version, exe = [], "", ""
    for line in (res.stdout or "").splitlines():
        line = line.strip()
        if line.startswith("MISSING="):
            missing = [m for m in line[len("MISSING="):].split(",") if m]
        elif line.startswith("VERSION="):
            version = line[len("VERSION="):]
        elif line.startswith("EXE="):
            exe = line[len("EXE="):]
    if not version and not exe:
        return None
    return missing, version, exe


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="اعرض الاختيار من غير بناء")
    args = ap.parse_args(argv)

    rows = []
    chosen = None
    for label, cmd in python_candidates():
        info = probe(cmd)
        if info is None:
            rows.append((label, "مش قادر أشغّله", "", ""))
            continue
        missing, version, exe = info
        rows.append((label, version, exe, ", ".join(missing) or "كل حاجة موجودة"))
        if not missing and chosen is None:
            chosen = (label, cmd, version, exe)

    launchers = launcher_candidates()

    if chosen is None:
        print("[!] مفيش interpreter فيه كل المكتبات المطلوبة:")
        for label, version, exe, state in rows:
            print(f"    {label:<28} {version:<10} {state}")
            if exe:
                print(f"        {exe}")
        if launchers:
            print("[!] لقيت pyinstaller.exe في:")
            for path in launchers:
                print("    " + path)
            print("    بس مش مضمون إنه بيستخدم interpreter فيه PySide6/psycopg2.")
        print()
        best = next((r for r in rows if "PyInstaller" in r[3]), None)
        if best:
            print("[FIX] الـ interpreter اللي عنده المكتبات التانية ناقصه PyInstaller:")
            print(f'      "{best[2]}" -m pip install pyinstaller')
        else:
            print("[FIX] ثبّت كل المكتبات:")
            print("      python -m pip install -r requirements.txt pyinstaller")
        if rows:
            print("[INFO] python -m pip show pyinstaller:")
            for label, cmd in python_candidates()[:2]:
                res = _run(cmd + ["-m", "pip", "show", "pyinstaller"], timeout=60)
                print(f"      {label}: " + ((res.stdout or res.stderr or "").strip().splitlines() or ["—"])[0])
        return 1

    label, cmd, version, exe = chosen
    print(f"[*] Using: {exe}  (Python {version})  [{label}]")
    if args.dry_run:
        print("[*] dry run — مش هيبني")
        return 0

    full = cmd + ["-m", "PyInstaller"] + PYINSTALLER_ARGS
    print("[*] " + " ".join(full))
    print()
    try:
        proc = subprocess.run(full, cwd=ROOT)
    except Exception as ex:
        print(f"[ERROR] مش قادر أشغّل PyInstaller: {ex}")
        return 1
    if proc.returncode != 0:
        print(f"[ERROR] PyInstaller فشل (كود {proc.returncode}) — الرسالة فوق.")
        return 1
    print()
    print("[OK] PyInstaller خلص")
    return 0


if __name__ == "__main__":
    sys.exit(main())
