"""بناء قاعدة بيانات جاهزة (pgdata_template) جوه مجلد النسخة — وقت البناء بس.

الاستخدام (من build.bat):
    python tools\\make_template.py --dist "dist\\AlGehanyTexDemo"

ليه سكربت بايثون مش أوامر في batch: المسارات المطلقة والحروف اللي فيها مسافات
بتتلخبط في batch، و initdb بيرفض مسار نسبي في -L. هنا كل حاجة absolute وبنفحص
النتيجة قبل ما نقول تم.

بيرجع 0 لو القالب اتعمل واتأكد، وغير كده 1 مع رسالة واضحة.
"""

import argparse
import os
import shutil
import subprocess
import sys


def find_pgbin(dist):
    for name in ("pgsql", "postgres", "pgsql-win"):
        for exe in ("initdb.exe", "initdb"):
            path = os.path.join(dist, name, "bin", exe)
            if os.path.exists(path):
                return os.path.dirname(path)
    return None


def find_share(dist):
    for name in ("pgsql", "postgres", "pgsql-win"):
        for sub in ("share", os.path.join("share", "postgresql")):
            cand = os.path.join(dist, name, sub)
            if os.path.exists(os.path.join(cand, "postgres.bki")):
                return cand
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="بناء pgdata_template")
    ap.add_argument("--dist", required=True, help="مجلد النسخة (dist\\AlGehanyTexDemo)")
    ap.add_argument("--template", help="مجلد القالب (افتراضي: <dist>\\pgdata_template)")
    ap.add_argument("--user", default="fabric")
    args = ap.parse_args(argv)

    dist = os.path.abspath(args.dist)
    if not os.path.isdir(dist):
        print(f"[ERROR] dist folder not found: {dist}")
        return 1

    bindir = find_pgbin(dist)
    if not bindir:
        print(f"[ERROR] initdb not found under {dist}\\pgsql\\bin")
        return 1

    template = os.path.abspath(args.template or os.path.join(dist, "pgdata_template"))
    if os.path.isdir(template):
        shutil.rmtree(template, ignore_errors=True)

    initdb = os.path.join(bindir, "initdb.exe")
    if not os.path.exists(initdb):
        initdb = os.path.join(bindir, "initdb")

    cmd = [initdb, "-D", template, "-U", args.user, "-A", "trust",
           "-E", "UTF8", "--locale=C"]
    share = find_share(dist)
    if share:
        cmd += ["-L", os.path.abspath(share)]

    env = {k: v for k, v in os.environ.items()
           if k.upper() not in ("PGDATA", "PGPORT", "PGHOST", "PGUSER",
                                "PGDATABASE", "PGPASSWORD", "PGCLIENTENCODING",
                                "PGOPTIONS", "LC_ALL", "LC_CTYPE", "LC_COLLATE",
                                "LC_MESSAGES", "LANG", "LANGUAGE")}
    env["LC_ALL"] = "C"
    env["LANG"] = "C"
    env["LC_CTYPE"] = "C"

    print("[1/2] initdb ->", template)
    print("      " + " ".join(cmd))
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, env=env)
    except Exception as ex:
        print(f"[ERROR] could not run initdb: {ex}")
        return 1
    if res.returncode != 0:
        print("[ERROR] initdb failed (exit code %d)" % res.returncode)
        print((res.stderr or res.stdout or "").strip()[-1200:])
        print("[HINT] the pgsql files themselves may be damaged - extract the "
              "PostgreSQL zip again inside Windows.")
        return 1

    version = os.path.join(template, "PG_VERSION")
    base = os.path.join(template, "base")
    ok = os.path.exists(version) and os.path.isdir(base) and os.listdir(base)
    print("[2/2] verify:", "PG_VERSION ok" if os.path.exists(version) else "PG_VERSION MISSING",
          "| base dir:", "ok" if ok else "EMPTY")
    if not ok:
        print("[ERROR] template was not created properly - do not ship this build.")
        return 1
    print("OK: ready-made database at", template)
    return 0


if __name__ == "__main__":
    sys.exit(main())
