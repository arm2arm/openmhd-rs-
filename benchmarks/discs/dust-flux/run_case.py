"""One short gas and dust capture per REANA workflow. See PROTOCOL.md."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess


CASES = {f"{code}-{mode}": (st, mode)
         for code, st in [("s006", "0.006"), ("s016", "0.016")]
         for mode in ("plain", "observed", "resumed")}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def commands(case):
    st, mode = CASES[case]
    ends = ["0.2", "0.4"] if mode == "resumed" else ["0.4"]
    extra = [] if mode == "plain" else ["--dust-flux"]
    return [["./solver", "4", "4", "20", end, "1", "run", st, "0.0035", *extra] for end in ends]


def capture(case):
    folder = Path("run")
    folder.mkdir()  # Never take an old restart as the initial state.
    runs = []
    for args in commands(case):
        result = subprocess.run(args, stdout=subprocess.PIPE, text=True, check=True)
        runs.append(dict(args=args, output=result.stdout, restart=digest(folder / "restart.bin")))
    return dict(case=case, binary=digest(Path("solver")), runs=runs,
                picture=digest(folder / "snap-0000.bin"),
                history=(folder / "history.tsv").read_text(encoding="ascii"),
                frames={p.name: p.read_text(encoding="ascii") for p in sorted(folder.glob("dust-*.tsv"))})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    options = parser.parse_args()
    print(json.dumps(capture(options.case), sort_keys=True, allow_nan=False))
