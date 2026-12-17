"""Replay the three gravity schedules with common and refined gas clocks."""
from fractions import Fraction
import gzip
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from analyze import ARCHIVE as PRIOR, LEVELS, BOOST, difference, sha
from replay import replay, require

SOURCE = "84f1df0108f9cf27fa081cd130edf9ec315a7023"
BINARY = "1334bf95c4be4a0e3b446dedbdf17cdec22da625a823a0c9639302a6b3fc3640"
PLAN = "9c5bba0afffe9eee74411762745f3af361888179"
ARCHIVE = PRIOR.parent / SOURCE[:10]
PATHS = ("prefix", "contact", "adaptive", "boost")
SCHEMES = {"Original": "", "Held": "-held", "Fine": "-fine"}


def trace(manifest, tag):
    """The controls reuse only previously verified, unchanged physical rows."""
    if tag in manifest["checkpoints"]:
        original = gzip.decompress((PRIOR/(tag+".txt.gz")).read_bytes())
        base, _, _, end = original.rsplit(b"\n", 3)
        require(not end, "unterminated control")
        p, q = manifest["checkpoints"][tag]
        return base + f"\nPARENT {p}\nMATCH {q}\n".encode()
    return gzip.decompress((ARCHIVE/(tag+".txt.gz")).read_bytes())


def archive():
    m = json.loads((ARCHIVE/"checks.json").read_bytes())
    require((m["source"], m["binary"], m["plan"]) == (SOURCE, BINARY, PLAN), "revision")
    require(m["workers"] == 4, "workers")
    for filename in ("PLAN.md", "trial.sh"):
        require(sha((HERE/filename).read_bytes()) == m["inputs"][filename], "plan or runner")
    old = (PRIOR/"checks.json").read_bytes()
    require(sha(old) == "5becd3256d65792b008de3cc0488cd322d3d40e18fff61750efe69f98017e33b", "prior manifest")
    previous = json.loads(old)["jobs"]
    tags = {f"{p}{s}-{n}" for p in PATHS for s in SCHEMES.values() for n in LEVELS}
    require(m["jobs"].keys() == tags and m["checkpoints"].keys() == previous.keys(), "matrix")
    ids = set()
    outcomes = {}
    for tag in sorted(tags):
        if tag in previous:
            prior = gzip.decompress((PRIOR/(tag+".txt.gz")).read_bytes())
            require(sha(prior) == previous[tag][0]["trace"], "prior trajectory")
        raw = trace(m, tag)
        jobs = m["jobs"][tag]
        require(len(jobs) == 2 and {j["node"] for j in jobs} == {0, 1}, "node pair")
        for job in jobs:
            require(job["id"] > 0 and job["id"] not in ids, "job identity")
            require(re.fullmatch(r"[a-f0-9]{64}", job["log"]), "log digest")
            require(sha(raw) == job["trace"], "trajectory digest")
            ids.add(job["id"])
        name, n = tag.rsplit("-", 1)
        states, metrics = replay(raw.decode(), name, int(n))
        expected = 5 if name.endswith("-fine") else 13
        require(metrics["solves"] == (len(states)-1)*expected, "PM count")
        outcomes[name, int(n)] = states, metrics
    compare_inputs(outcomes)
    return outcomes


def compare_inputs(data):
    first = data["prefix", 1][0][0]
    hydro = data["prefix", 1][1]["hydro"]
    for path in PATHS:
        start = data[path, 1][0][0]
        if path == "contact":
            require(start == first, "different chain fixture")
        for n in LEVELS:
            ref, record = data[path, n]
            for suffix in SCHEMES.values():
                states, m = data[path+suffix, n]
                require(states[0] == start, "initial state")
                require([s.cells.keys() for s in states] == [s.cells.keys() for s in ref],
                        "different edits")
                for key in ("mixed", "changed", "deferred"):
                    require(m[key] == record[key], "different gas work")
                if path == "prefix":
                    require(m["hydro"] == hydro, "different gas schedule")
                    require(m["changed"] == m["deferred"] == 0, "early contact")
                if path == "contact":
                    require(m["changed"] == 40 and m["deferred"] == 12, "contact counts")


def offset(data, path, suffix, n):
    return difference(data[path+suffix, n][0][-1], data[path+"-fine", n][0][-1])


def refinement(data, path, suffix):
    a, b, c = [data[path+suffix, n][0][-1] for n in LEVELS]
    x, y = difference(a, b), difference(b, c)
    return tuple((x[k], y[k], x[k]/y[k]) for k in (1, 3))


def screen(data):
    findings = {}
    for path in ("prefix", "contact"):
        ratios = [z[2] for z in refinement(data, path, "-held")]
        gains = [offset(data, path, "", n)[1]/offset(data, path, "-held", n)[1]
                 for n in LEVELS]
        findings[path] = dict(gains=gains, ratios=ratios, orders=list(map(math.log2, ratios)),
                              passed=min(gains) > 1 and min(ratios) > 3)
    return findings

def trends(data):
    for path in ("prefix", "contact"):
        for n in LEVELS:
            a = offset(data, path, "", n)
            b = offset(data, path, "-held", n)
            yield (f"| {path} | {n} | {a[1]:.5e} | {b[1]:.5e} | {a[1]/b[1]:.2f} |"
                   f" {a[3]:.5e} | {b[3]:.5e} |")


def tables(data):
    yield "| Path | Blocks | Gas original | Gas held | Reduction factor | DM original | DM held |"
    yield "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"
    yield from trends(data)
    yield "| Path | Gravity | Gas 1→2 | Gas 2→4 | Gas ratio | DM 1→2 | DM 2→4 | DM ratio |"
    yield "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"
    for path in ("prefix", "contact"):
        for label, suffix in SCHEMES.items():
            a, b = refinement(data, path, suffix)
            yield (f"| {path} | {label} | {a[0]:.5e} | {a[1]:.5e} | {a[2]:.3f} |"
                   f" {b[0]:.5e} | {b[1]:.5e} | {b[2]:.3f} |")
    yield "| Path | Blocks | Original ΔE | Held ΔE | Fine ΔE | Held edit contribution |"
    yield "| --- | ---: | ---: | ---: | ---: | ---: |"
    for path in PATHS:
        for n in LEVELS:
            a, b, c = [data[path+s, n][1]["energy"] for s in SCHEMES.values()]
            jump = data[path+"-held", n][1]["remap"]
            yield f"| {path} | {n} | {a:+.7e} | {b:+.7e} | {c:+.7e} | {jump:+.7e} |"
    yield "| Contact, four blocks | Gas work | Particle work | Potential change | ΔE / abs(E₀) |"
    yield "| --- | ---: | ---: | ---: | ---: |"
    for label, suffix in SCHEMES.items():
        states, m = data["contact"+suffix, 4]
        du = states[-1].potential - states[0].potential
        start = states[0].total[4] + states[0].potential
        normalized = m["energy"]/abs(start)
        yield (f"| {label} | {m['gas_work']:+.7e} | {m['particle_work']:+.7e} |"
               f" {du:+.7e} | {normalized:+.5e} |")
    yield "| Held vs. reference | Blocks | Gas position | Gas momentum | DM position | DM velocity |"
    yield "| --- | ---: | ---: | ---: | ---: | ---: |"
    for path in ("adaptive", "boost", "common frame"):
        for n in LEVELS:
            if path == "common frame":
                values = difference(data["adaptive-held", n][0][-1], data["boost-held", n][0][-1],
                                    BOOST, 4*2.**-20)
            else:
                values = offset(data, path, "-held", n)
            yield f"| {path} | {n} | " + " | ".join(f"{x:.4e}" for x in values) + " |"
    yield "| Path | Gravity | Least squares | Arithmetic face | Limited face |"
    yield "| --- | --- | ---: | ---: | ---: |"
    for path in PATHS:
        for label, suffix in SCHEMES.items():
            states = [s for n in LEVELS for s in data[path+suffix, n][0]]
            maxima = map(max, zip(*(s.divergence for s in states)))
            yield f"| {path} | {label} | " + " | ".join(f"{x:.5e}" for x in maxima) + " |"


def mean_field(state):
    # Unit box. Multiply and sum the exact binary64 words, then subtract
    # before rounding. Rounding each endpoint first can hide the drift.
    return [sum(Fraction(c[3])*Fraction(c[j]) for c in state.cells.values())
            for j in range(13, 16)]


def summary(data):
    m = [stats for _, stats in data.values()]
    cells = [c for states, _ in data.values() for s in states for c in s.cells.values()]
    drift = 0.
    for states, _ in data.values():
        reference = mean_field(states[0])
        for state in states[1:]:
            delta = [float(a-b) for a, b in zip(mean_field(state), reference)]
            drift = max(drift, math.sqrt(math.fsum(x*x for x in delta)))
    return dict(screen=screen(data), mass=min(c[4] for c in cells),
                density=min(c[4]/c[3] for c in cells), pressure=min(c[-1] for c in cells),
                mean_drift=drift,
                maxima={k: max(x[k] for x in m) for k in ("kick_error", "reaction", "gcl")})


if __name__ == "__main__":
    histories = archive()
    print(*tables(histories), sep="\n")
    print(json.dumps(summary(histories), allow_nan=False, sort_keys=True))
