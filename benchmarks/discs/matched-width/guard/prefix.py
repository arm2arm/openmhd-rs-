"""Capture the seeded prefix without checkpoint reuse or extending a stopped case."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def collect(gamma):
    gas, end = {"2": ("2", "8.25"), "53": ("5/3", "8.5")}[gamma]
    folder = Path("run")
    folder.mkdir()
    args = ["timeout", "3600", "./solver", gas, "20", "512", "1", end, "0.9", "48", "run"]
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    table = folder / "history.tsv"
    return dict(binary=hashlib.sha256(Path("solver").read_bytes()).hexdigest(), args=args,
                rc=result.returncode, log=result.stdout, history=table.read_text() if table.exists() else "")


if __name__ == "__main__":
    print(json.dumps(collect(sys.argv[1]), sort_keys=True))
