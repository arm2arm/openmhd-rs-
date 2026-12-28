#!/usr/bin/env python3
"""Read one 32³ projected history with the same independent sums and checks as the first grids."""
import argparse
import json
from pathlib import Path
import sys

import audit


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("seed", choices=audit.iso.SEEDS)
    cli.add_argument("spin", choices=audit.iso.SPINS)
    for arg in ("log", "faces", "work"):
        cli.add_argument(arg, type=Path)
    try:
        row = audit.reduce_case(**vars(cli.parse_args()), n=32, steps=64)
        print(json.dumps(row, sort_keys=True, allow_nan=False, separators=(",", ":")))
    except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError) as error:
        cli.exit(2, f"invalid fine history: {error}\n")
    return int(not row["passed"])


if __name__ == "__main__":
    sys.exit(main())
