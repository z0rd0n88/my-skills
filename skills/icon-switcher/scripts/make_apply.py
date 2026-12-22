#!/usr/bin/env python3
"""Fill apply-icon.ps1.template into a no-argument script and print the one-line apply command.

Writes the filled script to /tmp/<tag>.ps1 (short path, so the paste fits on one line).
With --original, also writes /tmp/<tag>-undo.ps1 that points the shortcut back at the old icon.
Never applies anything: the user runs the printed command.

    python3 make_apply.py --ico /home/alex/icons/work-mask.ico \
        --dest 'C:\\Users\\me\\Apps\\bin\\work-mask.ico' \
        --shortcut 'C:\\Users\\me\\Desktop\\Claude (Work).lnk' \
        --original 'C:\\Users\\me\\Apps\\bin\\claude.ico,0' --tag p
"""
import argparse
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))


def ps_quote(s: str) -> str:
    """Escape for a PowerShell single-quoted string. PowerShell also treats the curly
    quotes U+2018-U+201B as single quotes, so double those too; reject control characters."""
    if any(ord(c) < 32 for c in s):
        raise SystemExit("error: control character in a path argument")
    return re.sub("['\u2018\u2019\u201a\u201b]", lambda m: m.group(0) * 2, s)


def write_private(path: str, text: str) -> None:
    """Create a fresh 0600 file. Replaces an old regular file with the same name (a re-run),
    refuses symlinks, and never follows one planted at the path."""
    if os.path.islink(path):
        raise SystemExit(f"error: {path} is a symlink; remove it")
    if os.path.exists(path):
        os.unlink(path)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)


def wsl_to_win(path: str) -> str:
    return subprocess.run(["wslpath", "-w", path], check=True, capture_output=True, text=True).stdout.strip()


def fill(template: str, src: str, dst: str, lnk: str) -> str:
    return (template.replace("@SRC@", ps_quote(src)).replace("@DST@", ps_quote(dst))
            .replace("@LNK@", ps_quote(lnk)))


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--ico", required=True, help="new .ico, WSL path (durable folder, not the scratchpad)")
    a.add_argument("--dest", required=True, help="Windows path to copy it to; a NEW file name, never the old one")
    a.add_argument("--shortcut", required=True, help="Windows path of the .lnk or .url to change")
    a.add_argument("--original", help="original icon as 'C:\\path\\old.ico,0'; makes the undo script")
    a.add_argument("--tag", default="p", help="script name stem under /tmp (default p)")
    o = a.parse_args()

    if not os.path.isfile(o.ico):
        raise SystemExit(f"error: {o.ico} not found")
    if not o.dest.lower().endswith(".ico"):
        raise SystemExit("error: --dest must end in .ico")
    if o.original and o.original.rsplit(",", 1)[0].lower() == o.dest.lower():
        raise SystemExit("error: --dest equals the original icon; use a new file name")
    tpl = open(os.path.join(HERE, "apply-icon.ps1.template"), encoding="utf-8").read()

    if not re.fullmatch(r"[A-Za-z0-9_-]+", o.tag):
        raise SystemExit("error: --tag must match [A-Za-z0-9_-]+")
    out = f"/tmp/{o.tag}.ps1"
    write_private(out, fill(tpl, wsl_to_win(os.path.abspath(o.ico)), o.dest, o.shortcut))
    print("apply (paste into the session):")
    print(f'! powershell.exe -ExecutionPolicy Bypass -File "$(wslpath -w {out})"')

    if o.original:
        old = o.original.rsplit(",", 1)[0]
        undo = f"/tmp/{o.tag}-undo.ps1"
        # src == dst, so the template skips the copy and only repoints the shortcut
        text = fill(tpl, old, old, o.shortcut)
        write_private(undo, text)
        print("undo:")
        print(f'! powershell.exe -ExecutionPolicy Bypass -File "$(wslpath -w {undo})"')


if __name__ == "__main__":
    main()
