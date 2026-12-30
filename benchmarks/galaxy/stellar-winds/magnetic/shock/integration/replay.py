"""Re-read archived measurements from their original executables, then check the merge."""
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def read(*args, expected=0, marker=None):
    command = [sys.executable, "-B", *args]
    p = subprocess.run(command, cwd=HERE.parent, text=True, capture_output=True)
    print(p.stdout, end="")
    if p.returncode != expected or (marker is not None and marker not in p.stdout):
        print(p.stderr, file=sys.stderr)
        raise SystemExit(f"Unexpected result for {args!r}, exit {p.returncode}")


def upstream_tables():
    root = HERE.parents[1]
    groups = {
        "heat": ("energy", "growth", "gas"),
        "shock": ("rest", "shock", "galaxies"),
        "damping": ("scan", "rest", "shock", "growth", "energy", "gas"),
    }
    for group, flags in groups.items():
        doc = (root / (group.upper() + ".md")).read_text()
        for flag in flags:
            table = subprocess.check_output(
                [sys.executable, "-B", f"{group}/report.py", "--" + flag], cwd=root, text=True
            ).strip()
            if not table or table not in doc:
                raise SystemExit(f"Historical table changed in {group} {flag}")
        print(group, len(flags), "upstream tables reproduced")


if __name__ == "__main__":
    upstream_tables()
    read("convergence.py", "--receipts")
    read("convergence.py", "--check-archive", expected=1,
         marker="Archived N ≥ 192 comparison FAIL (6 of 18 outside ±0.00005)")
    for folder in ("stages", "frozen", "split"):
        read(f"{folder}/cases.py", "receipts")
        read(f"{folder}/reduce.py", "--check")
    read("integration/cases.py", "receipts")
