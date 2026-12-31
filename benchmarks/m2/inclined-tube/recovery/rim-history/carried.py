"""Decode the actual carried pairs, checking gas, field and divergence."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "reversal"))
from frames import read


if __name__ == "__main__":
    with open("carried.bin", "rb") as stream:
        sample = read(stream, int(sys.argv[1]), carried=True)
    print("CARRIED", json.dumps(sample, sort_keys=True, allow_nan=False))
