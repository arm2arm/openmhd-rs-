#!/usr/bin/env python3
"""Compare the test shards of ci.yml with one `cargo test --workspace`.

Run by hand after changing the shards. It lists tests and does not run them.
Every (program, test) pair of the single command must appear in exactly one
shard. The lint job covers the documentation tests of mhd-vector-pot.
"""

import collections
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]


def inventory(arguments):
    command = ["cargo", "test", "--locked", *arguments]
    command += ["--list"] if "--" in arguments else ["--", "--list"]
    run = subprocess.run(command, cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if run.returncode:
        sys.exit(run.stdout[-4000:])
    found, program = collections.Counter(), None
    for line in run.stdout.splitlines():
        if match := re.match(r"\s+(?:Running (.*?)\((.*)-[0-9a-f]+(?:\.exe)?\)|Doc-tests (\S+))", line):
            program = match[3] and "doc " + match[3] or pathlib.Path(match[2]).name + " " + match[1].strip()
        elif line.endswith(": test"):
            found[program, line.removesuffix(": test")] += 1
    return found


def main():
    source = (ROOT / ".github/workflows/ci.yml").read_text()
    shards = dict(re.findall(r"- shard: (\S+)\n +select: (.+)", source))
    shards["lint"] = "-p mhd-vector-pot --doc"
    whole, parts = inventory(["--workspace"]), collections.Counter()
    for name, select in shards.items():
        part = inventory(select.split())
        print(f"{name}: {sum(part.values())} tests")
        parts += part
    if whole != parts:
        sys.exit(f"missing {sorted(whole - parts)}\nrepeated or new {sorted(parts - whole)}")
    print(f"{sum(whole.values())} tests, each in one shard")


if __name__ == "__main__":
    main()
