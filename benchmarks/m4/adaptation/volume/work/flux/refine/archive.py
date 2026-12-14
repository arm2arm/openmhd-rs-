"""Check the frozen wave archive with the standard library, or rerun every calculation."""
import argparse
import csv
import hashlib
from io import StringIO
from itertools import product
import json
from math import isclose, isfinite
from pathlib import Path
import tarfile

from sampling import check_initial

HERE = Path(__file__).resolve().parent
SOURCE = "a24a57ec4ea116a5ae59a3ec57b35ed31fcd1ca8"
DATA = HERE.parents[6]/"tests/reference/m4_face_work"/SOURCE[:10]
FILES = ("PLAN.md", "CLOCKS.md", "sampling.py", "test_sampling.py", "mesh.py", "replay.py", "run_case.py", "test_mesh.py", "test_controls.py",
         "../modes.py", "../audit.py", "../sweep.py", "../test_flux.py", "../../force/live/verify.py")
CASES = tuple("-".join(key)+"-sub2" for key in product(("fixed", "drift"), ("spectral", "constant", "linear"),
                                              ("g4p8", "g4p16", "g8p8", "g8p16")))


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def summary(rows):
    out = StringIO()
    writer = csv.writer(out, lineterminator="\n")
    errors = ("gas", "particles", "potential", "sampled_rate", "analytic_rate")
    terms = ("gd", "force", "flux", "temporal", "motion", "gg", "dg", "dd", "total", "entropy")
    writer.writerow(("mesh_motion", "force_rule", "gas_side", "force_side", "level", *errors, *terms,
                     "min_entropy_change", "max_error", "max_slab_error", "max_divergence"))
    for key in sorted(rows):
        motion, method, grid, subcycle, n = key.split("-")
        require(subcycle == "sub2", "clock series")
        ng, nm = grid[1:].split("p")
        r = rows[key]
        values = [r["initial"][k] for k in errors]+[r["totals"][k] for k in terms]
        values.extend((min(x["entropy"] for x in r["intervals"]), max(r["errors"].values()),
                       r["errors"]["slab"], max(max(d) for d in r["divergence"])))
        writer.writerow((motion, method, ng, nm, n, *(f"{v:.12g}" for v in values)))
    return out.getvalue().encode("ascii")


def compare(x, y, name):
    if isinstance(x, dict):
        require(x.keys() == y.keys(), name)
        for k, v in x.items():
            compare(v, y[k], name+"."+k)
    elif isinstance(x, list):
        for v, w in zip(x, y, strict=True):
            compare(v, w, name)
    elif isinstance(x, float):
        require(isclose(x, y, abs_tol=1e-13, rel_tol=1e-10), name)
    else:
        require(x == y, name)


def verify(case, level, r, trace, meta, raw, receipt):
    require((r["case"], r["level"]) == (case, level) ==
            (receipt["case"], receipt["level"]), "case identity")
    require(receipt["source"] == SOURCE == meta["source"] and
            receipt["binary"] == meta["binary"] and receipt["team"] == 4, "release")
    require(receipt["report"] == sha(raw) and receipt["trace"] == r["trace"] == sha(trace),
            "report and trace")
    require(trace.startswith(f"WAVE {case} {level} ".encode()) and
            trace.count(b"\nRESUME\n") == 1 and
            trace.endswith(("MATCH "+r["digest"]+"\n").encode()), "native restart")
    require(len(r["intervals"]) == 2*level and len(r["divergence"]) == 3, "record count")
    require(all(isfinite(x) and 0 <= x <= 1e-10 for x in r["errors"].values())
            and r["errors"]["slab"] <= 1e-12, "budget check")
    require(all(len(row) == 3 and all(0 <= x <= 1e-10 for x in row) for row in r["divergence"]),
            "magnetic diagnostics")
    require(r["entropy_decreases"] == sum(x["entropy"] < -1e-10 for x in r["intervals"]),
            "entropy count")
    for term, value in r["totals"].items():
        require(isfinite(value) and isclose(value, sum(v[term] for v in r["intervals"]),
                                            abs_tol=1e-15, rel_tol=1e-13), term)
    check_initial(case, r["initial"])
    if case.startswith("fixed-"):
        require(r["totals"]["motion"] == r["initial"]["sampled_rate"] ==
                r["initial"]["analytic_rate"] == 0., "stationary mesh")


def load(replay=False):
    if replay:
        from replay import Replay
    meta = json.loads((DATA/"checks.json").read_bytes())
    require(meta["scripts"] == {p: sha((HERE/p).read_bytes()) for p in FILES}, "source digests")
    archive = DATA/"waves.tar.xz"
    require(sha(archive.read_bytes()) == meta["archive"], "archive digest")
    rows = {}
    with tarfile.open(archive, "r|xz") as stream:
        def entry(filename):
            member = stream.next()
            require(member and member.isfile() and member.name == filename, "archive entry "+filename)
            return stream.extractfile(member).read()

        for case in CASES:
            for n in (1, 2):
                key = f"{case}-{n}"
                body = entry(key+"/report.json")
                receipt = json.loads(entry(key+"/receipt.json"))
                trace = entry(key+"/trace.txt")
                row = json.loads(body)
                verify(case, n, row, trace, meta, body, receipt)
                if replay:
                    compare(row, Replay(case, n).measure(trace), key)
                rows[key] = row
                if row["entropy_decreases"]:
                    break
        require(stream.next() is None, "additional record")
    require(len(rows) == meta["cases"], "case count")
    require(len({x["initial"]["particle_hash"] for x in rows.values()}) == 1, "particle sample")
    require(summary(rows) == (DATA/"measurements.csv").read_bytes(), "comparison table")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true", help="recompute every row with NumPy")
    rows = load(parser.parse_args().replay)
    print(len(rows), "trajectories,", sum(len(r["intervals"]) for r in rows.values()), "intervals,",
          sum(r["entropy_decreases"] for r in rows.values()), "entropy decreases")
