#!/usr/bin/env python3
"""End-to-end check of skills/icon-switcher. Never runs PowerShell or touches /mnt/c.

    verify.py doctor                 read-only: is the skill folder usable?
    verify.py run [--out DIR]        draw an icon, build apply+undo scripts, assert, keep evidence
    verify.py cleanup                remove only the /tmp scripts this check created (evidence stays)

Evidence goes to DIR (default /home/alex/icon-verify/<timestamp>): the PNG, the .ico, copies of
both generated .ps1 files and result.txt.
"""
import argparse
import datetime
import os
import shutil
import stat
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
SK = os.path.join(ROOT, "skills", "icon-switcher", "scripts")
TAG = "verifyicon"  # fixed so cleanup knows exactly what to remove
TMP = [f"/tmp/{TAG}.ps1", f"/tmp/{TAG}-undo.ps1"]
WIN_DEST = r"C:\Users\verify\bin\verify-new.ico"
WIN_ORIG = r"C:\Users\verify\bin\verify-old.ico"
WIN_LNK = "C:\\Users\\verify\\Desktop\\It\u2019s; calc; Test.lnk"  # curly quote on purpose


def doctor() -> int:
    bad = []
    for f in ("icon_lib.py", "make_apply.py", "apply-icon.ps1.template"):
        if not os.path.isfile(os.path.join(SK, f)):
            bad.append(f"missing {SK}/{f}")
    if not shutil.which("wslpath"):
        bad.append("wslpath not on PATH (not WSL?)")
    try:
        import PIL  # noqa: F401
    except ImportError:
        bad.append("Pillow not installed")
    print("\n".join(bad) if bad else f"ok: {SK}")
    return 1 if bad else 0


def make_apply(*extra, lnk=WIN_LNK, tag=TAG, ico=None):
    cmd = [sys.executable, os.path.join(SK, "make_apply.py"), "--ico", ico, "--dest", WIN_DEST,
           "--shortcut", lnk, "--original", WIN_ORIG + ",0", "--tag", tag, *extra]
    return subprocess.run(cmd, capture_output=True, text=True)


def run(out: str) -> int:
    sys.path.insert(0, SK)
    import icon_lib as L
    from PIL import Image

    results = []

    def check(name, ok, detail=""):
        results.append((name, ok, detail))
        print(("PASS " if ok else "FAIL ") + name + (f" ({detail})" if detail else ""))

    os.makedirs(out, exist_ok=True)
    cleanup()
    teal = (18, 120, 126, 255)
    img, d = L.new_canvas()
    L.tile(d, teal)
    L.shape(d, L.mirror([(512, 200), (700, 400), (650, 800), (512, 850)]), (250, 240, 220, 255))
    L.slit(img, 512, 500, 150, 70, 10, teal)
    L.save_icon(img, out, "verify-icon")
    ico = os.path.join(out, "verify-icon.ico")

    sizes = Image.open(ico).info.get("sizes", set())
    check("ico holds 256,128,64,48,32,16", set(sizes) == set(L.SIZES), str(sorted(sizes)))

    r = make_apply(ico=ico)
    check("make_apply exits 0", r.returncode == 0, r.stderr.strip())
    check("printed command is the one-line wslpath form",
          f'-File "$(wslpath -w /tmp/{TAG}.ps1)"' in r.stdout and r.stdout.count("\n! ") <= 2)
    body = open(TMP[0], encoding="utf-8").read() if os.path.exists(TMP[0]) else ""
    check("apply script quotes curly apostrophe (doubled)", "It\u2019\u2019s; calc; Test.lnk" in body)
    check("apply script source is a Windows \\\\wsl path", "$src = '\\\\wsl" in body)
    check("apply script mode 0600", os.path.exists(TMP[0]) and stat.S_IMODE(os.stat(TMP[0]).st_mode) == 0o600)
    undo = open(TMP[1], encoding="utf-8").read() if os.path.exists(TMP[1]) else ""
    check("undo script points at the original icon",
          f"$dst = '{WIN_ORIG}'" in undo and f"$src = '{WIN_ORIG}'" in undo)
    for p in TMP:
        if os.path.exists(p):
            shutil.copy(p, out)

    check("re-run with the same tag works", make_apply(ico=ico).returncode == 0)
    check("bad --tag refused", make_apply(tag="../x", ico=ico).returncode != 0)
    check("newline in path refused", make_apply(lnk="C:\\a\n.lnk", ico=ico).returncode != 0)
    check("dest equal to original refused",
          subprocess.run([sys.executable, os.path.join(SK, "make_apply.py"), "--ico", ico, "--dest", WIN_ORIG,
                          "--shortcut", "x.lnk", "--original", WIN_ORIG + ",0", "--tag", TAG],
                         capture_output=True, text=True).returncode != 0)
    os.unlink(TMP[0])
    os.symlink("/tmp/verifyicon-target", TMP[0])
    check("symlink at script path refused",
          make_apply(ico=ico).returncode != 0 and not os.path.exists("/tmp/verifyicon-target"))

    failed = [n for n, ok, _ in results if not ok]
    with open(os.path.join(out, "result.txt"), "w", encoding="utf-8") as f:
        for n, ok, dtl in results:
            f.write(("PASS " if ok else "FAIL ") + n + (f" ({dtl})" if dtl else "") + "\n")
    cleanup()
    print(f"{len(results) - len(failed)}/{len(results)} passed. Evidence: {out}")
    return 1 if failed else 0


def cleanup() -> int:
    for p in TMP + ["/tmp/verifyicon-target"]:
        if os.path.lexists(p):
            os.unlink(p)
    return 0


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("cmd", choices=["doctor", "run", "cleanup"])
    a.add_argument("--out", default=os.path.join("/home/alex/icon-verify",
                                                 datetime.datetime.now().strftime("%Y%m%d-%H%M%S")))
    o = a.parse_args()
    return {"doctor": doctor, "cleanup": cleanup, "run": lambda: run(o.out)}[o.cmd]()


if __name__ == "__main__":
    sys.exit(main())
