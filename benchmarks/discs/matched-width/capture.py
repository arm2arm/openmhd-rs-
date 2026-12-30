"""Run one registered disc control in an empty REANA workspace."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

CHECKPOINTS = {20: "de42578cfb1c83b03c84895ab5ba96322ccd218af7aa28f2eaf71e7ec62382b3",
               40: "638ddd9fde1280c559a71408ae0f7f73842ab16a0e75bf85a5a332dec764ff4a"}
CASES = {f"{mode}-{width}-{cells}": (mode, width, cells)
         for mode, cells in (("saved", 5), ("start", 5), ("start", 7)) for width in CHECKPOINTS}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(case):
    mode, width, cells = CASES[case]
    return ["./solver", str(cells), str(width), "10", "100.4" if mode == "saved" else "0.4",
            "1", "run", "0.1", "0.01", "--dust-flux"]


def run(case):
    mode, width, cells = CASES[case]
    target = Path("run")
    target.mkdir()
    raw = Path("saved")
    restart = target / "restart.bin"
    if mode == "saved":
        if sha(raw) != CHECKPOINTS[width]:
            raise ValueError("unregistered restart")
        shutil.copyfile(raw, restart)
    elif raw.exists():
        raise ValueError("unexpected restart")
    args = command(case)
    out = subprocess.run(args, text=True, stdout=subprocess.PIPE, check=True, timeout=1800)
    if not out.stdout.startswith("COMPLETE " + args[4] + "0 in "):
        raise ValueError(out.stdout)
    return dict(case=case, args=args, binary=sha(Path("solver")), final=sha(restart), status=out.stdout,
                history=(target / "history.tsv").read_text(),
                frames={p.name: p.read_text() for p in sorted(target.glob("dust-*.tsv"))})


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]), sort_keys=True))
