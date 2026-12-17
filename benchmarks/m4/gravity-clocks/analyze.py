"""Cross-check synchronized states, matched hydro schedules and repeated jobs."""
from pathlib import Path
import gzip
import hashlib
import json
import math
import re

from replay import replay, require

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2] / "tests/reference"
SOURCE = "99af73827b929c6ddcdd7b9b4d1079de725c5ec7"
BINARY = "b45c696d869f68e0c22d43bc58a04d19805108b91c96d7abc621b539c930937c"
ARCHIVE = ROOT / "m4_gravity_clocks" / SOURCE[:10]
OLD = ROOT / "m4_face_work/9119760381/cic-4.txt.gz"
MODES = ("contact", "adaptive", "boost")
LEVELS = (1, 2, 4)
BOOST = (0.25, -0.125, 0.0625)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def control(text):
    """Match all 0, H and 2H printed observables to the earlier H/4 control."""
    previous = gzip.decompress(OLD.read_bytes())
    require(sha(previous) == "d1d905957bd3886072361d2db670e8a4c17ab05712a63bfc1bde1beff123d9d2",
            "previous control")

    def records(lines):
        return [s.split() for s in lines.split("\nRESUME\n")[0].splitlines()
                if s.startswith(("ENDPOINT ", "STATE "))]
    a, b = records(previous.decode()), records(text)
    require(len(a) == len(b) == 195, "prior endpoint count")
    for x, y in zip(a, b):
        if x[0] == "ENDPOINT":
            require(int(x[1]) == 4*int(y[1]), "endpoint index")
            x[1] = y[1]
        require(x == y, "changed shared-clock solution")


def difference(a, b, boost=(0., 0., 0.), elapsed=0.):
    """RMS Euclidean differences per object, identifying gas by persistent ID."""
    require(a.cells.keys() == b.cells.keys(), "different final inventory")
    require(len(a.particles) == len(b.particles) == 64, "particle inventory")

    def rms(pairs, position, velocity, mass=None):
        dx = dv = 0.
        for x, y in pairs:
            scale = y[mass] if mass is not None else 1.
            for k, u in enumerate(boost):
                dx += math.remainder(y[position+k]-x[position+k]-u*elapsed, 1.)**2
                dv += (y[velocity+k]-scale*u-x[velocity+k])**2
        return math.sqrt(dx/len(pairs)), math.sqrt(dv/len(pairs))

    return (*rms([(a.cells[j], b.cells[j]) for j in a.cells], 0, 5, 4),
            *rms(list(zip(a.particles, b.particles)), 0, 3))


def archive():
    manifest = json.loads((ARCHIVE/"checks.json").read_bytes())
    require((manifest["source"], manifest["binary"]) == (SOURCE, BINARY), "revision")
    for key in ("trial.sh", "PLAN.md"):
        require(sha((HERE/key).read_bytes()) == manifest["inputs"][key], "script or plan")
    expected = {mode+kind+"-"+str(n) for mode in MODES for kind in ("", "-fine") for n in LEVELS}
    require(manifest["jobs"].keys() == expected, "matrix")
    ids = set()
    outcomes = {}
    for tag in sorted(expected):
        raw = gzip.decompress((ARCHIVE/(tag+".txt.gz")).read_bytes())
        runs = manifest["jobs"][tag]
        require(len(runs) == 2, "repeat missing")
        for job in runs:
            require(job["id"] > 0 and job["id"] not in ids, "repeated job")
            require(re.fullmatch(r"[a-f0-9]{64}", job["log"]), "log digest")
            require(sha(raw) == job["trace"], "changed trace")
            ids.add(job["id"])
        name, n = tag.rsplit("-", 1)
        if tag == "contact-fine-1":
            control(raw.decode())
        states, metrics = replay(raw.decode(), name, int(n))
        require(metrics["solves"] == (len(states)-1)*(5 if name.endswith("-fine") else 13),
                "number of mesh fields")
        outcomes[name, int(n)] = (states, metrics)
    for mode in MODES:
        baseline = outcomes[mode, 1][0][0]
        for n in LEVELS:
            a, x = outcomes[mode, n]
            b, y = outcomes[mode+"-fine", n]
            require(a[0] == b[0] == baseline, "different initial states")
            for u, v in zip(a, b):
                require(u.cells.keys() == v.cells.keys(), "changed edit sequence")
            for field in ("mixed", "changed", "deferred"):
                require(x[field] == y[field], "hydro work changed")
    return outcomes


def results(outcomes):
    """Produce the numerical tables for the report."""
    yield "| Path | Blocks per interval | Gas position | Gas momentum | DM position | DM velocity |"
    yield "| --- | ---: | ---: | ---: | ---: | ---: |"
    for mode in MODES:
        for n in LEVELS:
            a = outcomes[mode, n][0][-1]
            b = outcomes[mode+"-fine", n][0][-1]
            values = difference(a, b)
            yield f"| {mode} | {n} | " + " | ".join(f"{x:.4e}" for x in values) + " |"
    yield "| Schedule | Refinement | Gas position | Gas momentum | DM position | DM velocity |"
    yield "| --- | --- | ---: | ---: | ---: | ---: |"
    for label, suffix in (("Mixed", ""), ("Fine", "-fine")):
        for i, j in zip(LEVELS, LEVELS[1:]):
            a = outcomes["contact"+suffix, i][0][-1]
            b = outcomes["contact"+suffix, j][0][-1]
            values = difference(a, b)
            yield f"| {label} | {i} to {j} | " + " | ".join(f"{x:.4e}" for x in values) + " |"
    yield "| Blocks per interval | At first block | At H | At 2H |"
    yield "| ---: | ---: | ---: | ---: |"
    for n in LEVELS:
        a, b = [outcomes[key, n][0] for key in ("contact", "contact-fine")]
        values = [difference(a[i], b[i])[1] for i in [1, n, 2*n]]
        yield f"| {n} | " + " | ".join(f"{x:.4e}" for x in values) + " |"
    yield "| Path | Blocks per interval | Mixed change | Fine change | Mixed edit contribution |"
    yield "| --- | ---: | ---: | ---: | ---: |"
    for mode in MODES:
        for n in LEVELS:
            a = outcomes[mode, n][1]
            b = outcomes[mode+"-fine", n][1]
            yield (f"| {mode} | {n} | {a['energy']:+.7e} | {b['energy']:+.7e} | "
                   f"{a['remap']:+.7e} |")
    yield "| Gravity | Blocks per interval | Gas position | Gas momentum | DM position | DM velocity |"
    yield "| --- | ---: | ---: | ---: | ---: | ---: |"
    for label, suffix in (("Mixed", ""), ("Fine", "-fine")):
        for n in LEVELS:
            a = outcomes["adaptive"+suffix, n][0][-1]
            b = outcomes["boost"+suffix, n][0][-1]
            values = difference(a, b, BOOST, 4*2.**-20)
            yield f"| {label} | {n} | " + " | ".join(f"{x:.4e}" for x in values) + " |"


def summarize(outcomes):
    states = [s for series, _ in outcomes.values() for s in series]
    metrics = [v for _, v in outcomes.values()]
    summary = {k: max(t[k] for t in metrics) for k in ("kick_error", "gcl", "reaction")}
    summary["divergence"] = list(map(max, zip(*(s.divergence for s in states))))
    summary["mass"] = min(row[4] for s in states for row in s.cells.values())
    summary["pressure"] = min(row[16] for s in states for row in s.cells.values())
    summary["contact_order"] = {}
    for mode in ("contact", "contact-fine"):
        a, b, c = [outcomes[mode, n][0][-1] for n in LEVELS]
        summary["contact_order"][mode] = [math.log2(x/y) if x*y else None
                                          for x, y in zip(difference(a, b), difference(b, c))]
    summary["divergence_by_path"] = {}
    for mode in MODES:
        subset = [s.divergence for (label, _), (history, _) in outcomes.items()
                  if label.removesuffix("-fine") == mode for s in history]
        summary["divergence_by_path"][mode] = list(map(max, zip(*subset)))
    return summary


if __name__ == "__main__":
    data = archive()
    print(*results(data), sep="\n")
    print(json.dumps(summarize(data), sort_keys=True))
