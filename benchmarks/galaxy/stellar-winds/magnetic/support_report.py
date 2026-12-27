"""Check both sealed, non-evolving O1 geometry outputs and their receipts."""

from pathlib import Path
from math import isfinite
import hashlib
import json

HERE = Path(__file__).resolve().parent
RELEASE = "173e95ac7ec2d6a59db2e0dd9e060710415580997cbdef4b86c989630d4c526e"
ORIGINAL = "1808b01b2d0a69d1426feb697ded8cd4169859f994375d6bd171f3d300f21ae3"


def read(mode):
    base = HERE / "support"
    lines = (base / (mode + ".log")).read_text().splitlines()
    receipt = (base / (mode + ".receipt")).read_text().splitlines()
    driver = hashlib.sha256((HERE / "support.sh").read_bytes()).hexdigest()
    if (driver + "  solver" not in receipt or RELEASE + "  disc" not in lines
            or ORIGINAL + "  original" not in lines or lines[-1] != "frame unchanged"):
        raise ValueError(f"{mode} binary, wrapper or frame mismatch")
    key = "input_sha256 "
    frame = next(i for i, line in enumerate(lines) if line.startswith(key))
    rows = (HERE.parent / "fivefold/movie_rows" / (mode + ".jsonl")).read_text()
    if lines[frame] != key + json.loads(rows.splitlines()[0])["checkpoint"]:
        raise ValueError("unregistered frame")
    name, digest = lines[frame+1].split()
    if name != "ordered_counts_sha256" or len(bytes.fromhex(digest)) != 32:
        raise ValueError("bad ordered counts digest")
    data = {}
    for pair in lines[frame+2:-2]:
        key, value = pair.split()
        number = float(value) if key.endswith("_median") else int(value)
        if key in data or not isfinite(number) or number < 0:
            raise ValueError(pair)
        data[key] = number
    if data["disc_cells"] + data["ambient_cells"] != 227521:
        raise ValueError("missing owners")
    if data["overfull"] != data["disc_over"] + data["ambient_over"]:
        raise ValueError("inconsistent capacity count")
    pilot = (HERE / "resolution" / (mode + ".log")).read_text().splitlines()
    if (f"REJECT stencil exceeds capacity {data['active_overfull']}" not in pilot
            or data["active_overfull"] > data["overfull"]):
        raise ValueError("different field-active stencil count")
    failed = any(data[k] for k in ("overfull", "singular_gradient", "opposite", "diameter_failed"))
    reason = 'Error: "FAIL necessary geometric conditions"' if failed else "NO CONFIRMED VIOLATION"
    if receipt[-1] != f"status {int(failed)}" or lines[-2] != reason:
        raise ValueError(f"{mode} missing or inconsistent verdict")
    return digest, data


if __name__ == "__main__":
    directory = HERE / "support"
    for row in (directory / "SHA256SUMS").read_text().splitlines():
        expected, name = row.split("  ")
        if hashlib.sha256((directory / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"changed evidence for {name}")
    if len(json.loads((directory / "controls.json").read_bytes())) != 12:
        raise ValueError("incomplete support controls")
    first, second = [read(mode) for mode in ("thermal", "kinetic")]
    if first != second:
        raise ValueError("different owner counts")
    _, data = first
    print("| Gas | Cells | Minimum | Median | Maximum | Above 256 |")
    print("|:---|---:|---:|---:|---:|---:|")
    for gas in ("disc", "ambient"):
        fields = [data[gas + "_" + k] for k in ("cells", "min", "median", "max", "over")]
        print(f"| {gas} | " + " | ".join(f"{n:g}" for n in fields) + " |")
    print()
    print(f"Overfull supports per galaxy total {data['overfull']}, including "
          f"{data['active_overfull']} in the original active sample.")
    print(f"The audit found {data['singular_gradient']} singular gradients, "
          f"{data['opposite']} opposite-wall cells, {data['diameter_failed']} definite "
          f"diameter failures and {data['diameter_unresolved']} unresolved diameters.")
