#!/usr/bin/env python3
"""Regenerate published tables from committed rows.

A README declares each command right above the table or list it produced:

    <!-- replay: python3 summary.py rows -->

The command runs in the directory of that file. Every line it prints has to be
in the file. The exit status of the command is not checked, because a verdict
script also reports failed limits with it.

usage: replay_tables.py [FILE...]   (default: every Markdown file here)
"""

import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARK = re.compile(r"^<!-- replay: (.+?) -->$", re.MULTILINE)


def missing(path):
    """Commands of one file with the printed lines it does not contain."""
    text = path.read_text(encoding="utf-8")
    lines = {line.strip() for line in text.splitlines()}
    for command in MARK.findall(text):
        words = shlex.split(command)
        if words[0] != "python3":
            raise ValueError(f"{path}: only python3 commands are replayed: {command}")
        done = subprocess.run(
            [sys.executable, "-B", *words[1:]], cwd=path.parent, capture_output=True, text=True
        )
        printed = [line.strip() for line in done.stdout.splitlines() if line.strip()]
        if done.stderr or not printed:
            raise RuntimeError(f"{path}: {command} failed\n{done.stderr}")
        yield command, [line for line in printed if line not in lines]


def main(names):
    files = [Path(n) for n in names] or sorted(ROOT.rglob("*.md"))
    count = failed = 0
    for path in files:
        for command, lost in missing(path):
            count += 1
            failed += bool(lost)
            print(("DIFFERS" if lost else "same"), path, command)
            for line in lost:
                print("   not in the file:", line)
    print(f"{count} commands, {failed} differ")
    return failed or not count


if __name__ == "__main__":
    sys.exit(bool(main(sys.argv[1:])))
