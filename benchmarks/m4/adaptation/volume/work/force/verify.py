"""Verify the frozen records and compare independent reruns in code units."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[5]/"tests/reference/m4_face_work/4ccf1cf756"
sys.path.insert(0, str(HERE.parent))
from verify_pair import compare


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_archive():
    receipt = (DATA/"verification.json").read_bytes()
    if sha(receipt) != "8aa2c78537979b564bf70e40c2ec342af56b08d0b3dfddba9ee55e1ac2403efa":
        raise ValueError("verification record")
    meta = json.loads(receipt)
    raw = (DATA/"cases.json.gz").read_bytes()
    if sha(raw) != meta["sha256"]:
        raise ValueError("case archive")
    rows = json.loads(gzip.decompress(raw))
    keys = {f"{n}-{case}" for n in (8, 16, 32, 64) for case in ("pairs", "centroid", "volume")}
    if rows.keys() != keys or meta["jobs"].keys() != keys:
        raise ValueError("case census")
    for key, row in rows.items():
        compare(key, f"{row['n']}-{row['case']}")
        compare(row["reader"], sha((HERE/"measure.py").read_bytes()))
        compare(row["plan"], sha((HERE/"PLAN.md").read_bytes()))
        original = (json.dumps(row, sort_keys=True, indent=2, allow_nan=False)+"\n").encode()
        compare(sha(original), meta["jobs"][key]["sha256"])
    return rows


def score(rows):
    # The registered 8^3 screen uses all three samples on both archived
    # platforms for each gas law and all four separation groups.
    frames = []
    for law in ("volume", "centroid"):
        for platform in ("reana", "slurm"):
            methods = rows["8-"+law]["platforms"][platform]["methods"]
            frames.extend(a <= b for a, b in zip(methods["mean"]["relative_rms"],
                                                 methods["cic"]["relative_rms"], strict=True))
    pairs = [p["mean"]["relative_rms"] <= p["cic"]["relative_rms"]
             for p in rows["8-pairs"]["pairs"].values()]
    if len(frames) != 12 or len(pairs) != 4:
        raise ValueError("screen census")
    return dict(frames=sum(frames), separations=sum(pairs), passed=all(frames+pairs))


def verify(rows, expected):
    compare(rows, expected)
    for key, row in rows.items():
        if row["case"] == "pairs":
            continue
        for platform, result in row["platforms"].items():
            ref = expected[key]["platforms"][platform]["methods"]
            for tag, v in result["methods"].items():
                # Keep the tiny work residuals visible even below the
                # 1e-10 absolute tolerance of the other observables.
                for field in ("defects", "signed", "absolute"):
                    actual, want = v[field], ref[tag][field]
                    if field != "defects":
                        actual, want = [actual], [want]
                    for x, y in zip(actual, want, strict=True):
                        if not math.isclose(x, y, rel_tol=0., abs_tol=1e-14):
                            raise ValueError(f"{key} {tag} {field}")
    compare(score(rows), score(expected))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory of N-case.json reruns")
    directory = parser.parse_args().directory
    expected = read_archive()
    rows = {key: json.loads((directory/(key+".json")).read_bytes()) for key in expected}
    verify(rows, expected)
    print(json.dumps(score(rows), sort_keys=True))


if __name__ == "__main__":
    main()
