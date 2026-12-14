"""Verify the plane-wave archive and optionally replay the physical histories."""
import argparse
import csv
import json
from math import isclose, isfinite
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from archive import compare, require, sha

SOURCE = "643fc64d52b16e081565f96c172ff1a9d4d8c427"
DATA = HERE.parents[7]/"tests/reference/m4_face_work"/SOURCE[:10]
FILES = ("PLAN.md", "moving.py", "test_moving.py", "campaign.py", "pack.py",
         "../mesh.py", "../replay.py", "../archive.py", "../../audit.py",
         "../../modes.py", "../../../force/live/verify.py")
GRIDS = ("g4p8", "g4p16", "g8p8", "g8p16", "g8p8d16", "g8p16d16")
GROUPS = ("fluid-d8", "fluid-d16", "drift-d8", "drift-d16")


def summary(row):
    values = {**row["initial"], **row["totals"]}
    end = row["motion"][-1] if row["motion"] else dict(min_width=1., max_width=1.)
    return dict(values, min_entropy_change=min(r["entropy"] for r in row["intervals"]),
                max_error=max(row["errors"].values()), max_slab_error=row["errors"]["slab"],
                max_divergence=max(max(d) for d in row["divergence"]),
                end_min_relative_width=end["min_width"], end_max_relative_width=end["max_width"])


def verify_group(group, meta, replay):
    if replay:
        from moving import Wave

    motion, d = group.split("-")
    cases = sorted(f"{motion}-spectral-{grid}-sub2" for grid in GRIDS
                   if grid.endswith("d16") == (d == "d16"))
    path = DATA/(group+".tar.xz")
    require(sha(path.read_bytes()) == meta["archives"][group], "archive checksum")
    records = {}
    with tarfile.open(path, "r|xz") as stream:
        def entry(name):
            item = stream.next()
            require(item and item.isfile() and item.name == name, "archive entry "+name)
            return stream.extractfile(item).read()

        for case in cases:
            for n in (1, 2):
                key = f"{case}-{n}"
                raw = entry(key+"/trace.txt")
                row = json.loads(entry(key+"/report.json"))
                job = json.loads(entry(key+"/receipt.json"))
                require(job["source"] == SOURCE and job["binary"] == meta["binary"]
                        and job["team"] == 4 and 0 < job["seconds"] < 1200, "release")
                require((case, n) == (job["case"], job["level"]) == (row["case"], row["level"])
                        and job["trace"] == row["trace"] == sha(raw), "trajectory identity")
                require(raw.startswith(f"WAVE {case} {n} ".encode())
                        and raw.endswith(("MATCH "+row["digest"]+"\n").encode())
                        and raw.count(b"\nRESUME\n") == 1, "joint restart")
                require(len(row["motion"]) == (2*n if motion == "fluid" else 0)
                        and len(row["intervals"]) == 2*n and len(row["divergence"]) == 3,
                        "intervals")
                for step in row["motion"]:
                    require(0 < step["min_width"] < 1 < step["max_width"]
                            and step["refresh"] > 1e-10, "missing plane motion")
                s = summary(row)
                require(row["entropy_decreases"] == 0 and s["min_entropy_change"] >= -1e-10
                        and 0 <= s["max_error"] <= 1e-10 and s["max_slab_error"] <= 1e-12
                        and 0 <= s["max_divergence"] <= 1e-10, "physical checks")
                for name, value in row["totals"].items():
                    # The archived Python 3.10 run accumulated binary64 values
                    # in interval order. Newer sum() can round differently.
                    total = 0.0
                    for interval in row["intervals"]:
                        total += interval[name]
                    require(isfinite(value) and value == total, name)
                if replay:
                    compare(row, Wave(case, n).measure(raw), key)
                records[key] = row
        require(stream.next() is None, "additional record")
    return records


def previous(rows):
    # The historical tables report 12 significant digits from another build.
    seen = set()
    for ref in ("a24a57ec4e", "71de638e05"):
        with (DATA.parent/ref/"measurements.csv").open() as source:
            for row in csv.DictReader(source):
                if (row["mesh_motion"] != "drift" or row.get("force_rule", row.get("rule")) != "spectral"
                        or row.get("particle_side", "16") != "16"):
                    continue
                grid = "g"+row.get("gas_side", "8")+"p"+row["force_side"]
                if ref == "71de638e05":
                    grid += "d16"
                key = f"drift-spectral-{grid}-sub2-"+row["level"]
                require(key not in seen, "duplicate control")
                seen.add(key)
                current = summary(rows[key])
                for name in ("gd", "gg", "dg", "dd", "total", "motion", "flux", "entropy"):
                    require(isclose(current[name], float(row[name]), abs_tol=1e-12, rel_tol=1e-10),
                            key+" "+name)
    require(len(seen) == 12, "earlier drift coverage")


def review(replay=False):
    meta = json.loads((DATA/"checks.json").read_bytes())
    require(meta["source"] == SOURCE and set(meta["archives"]) == set(GROUPS), "identity")
    require(meta["scripts"] == {p: sha((HERE/p).read_bytes()) for p in FILES}, "scripts")
    rows = {}
    for group in GROUPS:
        rows.update(verify_group(group, meta, replay))
    require(len(rows) == 24 and sum(len(r["intervals"]) for r in rows.values()) == 72, "matrix")
    for dense in (False, True):
        require(len({v["initial"]["particle_hash"] for k, v in rows.items()
                     if ("d16-" in k) == dense}) == 1, "particle sample")
    table = DATA/"measurements.csv"
    require(sha(table.read_bytes()) == meta["csv"], "table checksum")
    with table.open() as source:
        for key, row in zip(sorted(rows), csv.DictReader(source), strict=True):
            require(row.pop("case_level") == key, "table order")
            expected = summary(rows[key])
            require(all(float(value) == expected[k] for k, value in row.items()), "measurements")
    previous(rows)
    print("24 waves, 72 intervals, 12 earlier drift controls, full replay", replay)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true")
    review(parser.parse_args().replay)
