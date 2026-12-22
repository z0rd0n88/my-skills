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
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))


def ps_quote(s: str) -> str:
    return s.replace("'", "''")  # inside a PowerShell single-quoted string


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

    out = f"/tmp/{o.tag}.ps1"
    open(out, "w", encoding="utf-8").write(fill(tpl, wsl_to_win(os.path.abspath(o.ico)), o.dest, o.shortcut))
    print("apply (paste into the session):")
    print(f'! powershell.exe -ExecutionPolicy Bypass -File "$(wslpath -w {out})"')

    if o.original:
        old = o.original.rsplit(",", 1)[0]
        undo = f"/tmp/{o.tag}-undo.ps1"
        # src == dst, so the template skips the copy and only repoints the shortcut
        text = fill(tpl, old, old, o.shortcut)
        open(undo, "w", encoding="utf-8").write(text)
        print("undo:")
        print(f'! powershell.exe -ExecutionPolicy Bypass -File "$(wslpath -w {undo})"')


if __name__ == "__main__":
    main()
