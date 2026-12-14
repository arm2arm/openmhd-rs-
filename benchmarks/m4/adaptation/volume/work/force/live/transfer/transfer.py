"""Audit accepted changing-contact transfers against the prior live and gravity runs."""
import argparse
from functools import lru_cache
import gzip
import json
import lzma
import math
from math import fsum
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"budget"))
import budget
from spectral import gather
from verify import DATA, H, LEVELS, METHODS, REFERENCE, apply, dot, numbers, replay, require, sha

SOURCE = "d72920bcbfbbd09d97052955f46cc667f98df615"
DEFAULT = REFERENCE/"m4_face_work"/SOURCE[:10]
PARENT = DATA.parent/budget.SOURCE[:10]
N = 27


@lru_cache(maxsize=1)
def sources():
    seal = (PARENT/"checks.json").read_bytes()
    require(sha(seal) == "e40e1d005b6c043c9de52d9ea6b6f4167736569ede6be26761a729174bf9334a",
            "source seal")
    info = json.loads(seal)
    raw = (PARENT/"components.json.xz").read_bytes()
    require(sha(raw) == info["archive"], "source archive")
    rows = json.loads(lzma.decompress(raw))
    require(rows.keys() == info["cases"].keys() and all(sha(s.encode("ascii")) ==
            info["cases"][name]["trace"] for name, s in rows.items()), "source rows")
    return rows, info["cases"]


def split(text, method, level):
    """Check all ordinary rows and discard only the old executable's MATCH digest."""
    parent = gzip.decompress((DATA/f"{method}-{level}.txt.gz").read_bytes()).decode("ascii")
    require(text.endswith("\n") and text.count("RESUME\n") == 1, "incomplete restart")
    trace, books, resumed = [], [], False
    extra = []
    for line in text.splitlines():
        if line.startswith(("TRANSFERS ", "FLOW ", "MAGNETIC ")):
            extra.append(line)
            continue
        if line.startswith("WINDOW "):
            key = int(line.split()[1])
            require(extra and extra[0].split()[:2] == ["TRANSFERS", str(key)], "misplaced record")
            if resumed:
                require(extra == books[key], "changed transfer on restart")
            else:
                require(key == len(books), "wrong transfer order")
                books.append(extra)
            extra = []
        require(not extra, "detached record")
        resumed |= line == "RESUME"
        trace.append(line)
    require(not extra and len(books) == 2*level, "transfer count")
    require(trace[:-1] == parent.splitlines()[:-1], "prior physical trace changed")
    plain = "\n".join(trace)+"\n"
    replay(plain, method, level)
    return plain, books


def unpack(lines, index, level, history):
    contact = index == int((.375+1/2048)*level)
    tag, t, event, count, posts, err = lines[0].split()
    require((tag, int(t), int(event)) == ("TRANSFERS", index, int(contact))
            and int(count) == len(lines)-1-N > 0 and 0 <= float(err) <= 1e-10, "transfer header")
    magnetic = []
    for i, line in enumerate(lines[1:1+N]):
        words = line.split()
        require(words[:2] == ["MAGNETIC", str(i)], "field order")
        magnetic.append(numbers(words[2:], 6))
    opened, closed = set(), set()
    rows = {}
    seen = born = retired = 0
    for line in lines[1+N:]:
        words = line.split()
        require(words[0] == "FLOW" and len(words) == 17, "bad face row")
        key = tuple(map(int, words[1:6]))
        i, j, *image = key
        require(0 <= i < j < N and max(map(abs, image)) <= 1 and key not in rows, "face key")
        size, before, after, starts, ends = map(int, words[6:11])
        require(size > 0 and before in (0, 1) and after in (0, 1) and min(starts, ends) >= 0
                and before+starts == after+ends and starts+ends <= size, "face history")
        if contact:
            require(size <= history[1], "coarse or duplicated exchange")
        else:
            require(starts == ends == 0 and before == after == 1, "unexpected smooth event")
        if before:
            opened.add(key)
        if after:
            closed.add(key)
        seen += size
        born += starts
        retired += ends
        sweep, *flux = numbers(words[11:], 6)
        rows[key] = (sweep, flux, bool(starts+ends))
    require(seen == int(posts) and (born, retired) == (tuple(history[2:4]) if contact else (0, 0)),
            "ledger or change count")
    require(list(rows) == sorted(rows), "noncanonical face order")
    return magnetic, rows, opened, closed, dict(contact=contact, posts=seen, faces=len(rows),
                                              born=born, retired=retired, heun_error=float(err))


def pressure(row, field):
    m, px, py, pz, e, _, _, _, volume, _ = row
    kinetic = .5*fsum(v*v for v in (px, py, pz))/m
    return (5/3-1)*((e-kinetic)/volume-.5*dot(field, field))


def hydro(audit, a, b, dt, magnetic, faces):
    before, after = a["gas"], b["gas"]
    opened = apply(before, a["dm"], dt)[0]
    closed = apply(after, b["dm"], dt)[0]
    volume = [c[8] for c in before]
    moved = [c[:5] for c in opened]
    for (i, j, *_), (sweep, flux, _) in faces.items():
        volume[i] += sweep
        volume[j] -= sweep
        for k, x in enumerate(flux):
            moved[i][k] -= x
            moved[j][k] += x
    for k in range(N):
        audit.check("swept volume", [volume[k]-after[k][8]])
        audit.check("gas integrals", [x-y for x, y in zip(moved[k], after[k][:5], strict=True)])
        for row, field in ((before[k], magnetic[k][:3]), (opened[k], magnetic[k][:3]),
                           (after[k], magnetic[k][3:]), (closed[k], magnetic[k][3:])):
            audit.check("pressure", [pressure(row, field)-row[9]])
    return closed

def source(audit, a, b, dt, qa, qb, field, faces, tag, ref, offset):
    # The two assignment rows sample a common mean potential. This is
    # generally different from time averaging the two sampled potentials.
    e0 = [gather(row, field) for row in qa["rows"]]
    e1 = [gather(row, field) for row in qb["rows"]]
    psi = budget.average(e0, e1)
    w, shape = [], []
    for i, (ca, cb) in enumerate(zip(a["gas"], b["gas"], strict=True)):
        work = 0.
        for c, q in ((ca, qa), (cb, qb)):
            mean = [c[1+k]/c[0]+dt*c[5+k]/4 for k in range(3)]
            work += c[0]*dt/2*dot(mean, q["gas"][i][offset:offset+3])
        w.append(work)
        shape.append(.5*(ca[0]+cb[0])*(e1[i]-e0[i]))
    # One potential for the face. The two half-drops have the same
    # sign for energy, while mass and momentum have opposite signs.
    local = [x+y for x, y in zip(w, shape, strict=True)]
    drops = {True: [], False: []}
    for (i, j, *_), (_, flux, changed) in faces.items():
        drop = flux[0]*(psi[j]-psi[i])
        drops[changed].append(drop)
        local[i] += .5*drop
        local[j] += .5*drop
    persistent, changed = drops[False], drops[True]
    signed = fsum(changed+persistent)
    audit.check(tag+" mass, shape and work", [signed-ref[tag+"_mass"], fsum(shape)-ref[tag+"_shape"],
                                            fsum(w)-ref[tag+"_work"], fsum(local)-ref[tag]])
    return local, dict(work=fsum(w), shape=fsum(shape), changed=fsum(changed),
                       stable=fsum(persistent), changed_abs=fsum(map(abs, changed)),
                       stable_abs=fsum(map(abs, persistent)), residual=fsum(local))


def thermal(audit, a, closed, magnetic, corrections):
    p, ratio = [], []
    for first, last, field, correction in zip(a["gas"], closed, magnetic, corrections, strict=True):
        trial = last.copy()
        trial[4] -= correction
        value = pressure(trial, field[3:])
        require(math.isfinite(value) and value > 0, "nonpositive adjusted pressure")
        audit.check("thermal increment", [value-last[9]+(5/3-1)*correction/last[8]])
        p.append(value)
        ratio.append(value/first[9]*(first[0]*last[8]/(first[8]*last[0]))**(5/3))
    return dict(min_pressure=min(p), min_ratio=min(ratio), below=sum(x < 1-1e-12 for x in ratio))


def analyze(text, method, level):
    parent, samples, _ = budget.catalogue(method, level)
    plain, books = split(text, method, level)
    key = f"{method}-{level}"
    data, checks = sources()
    ref = checks[key]
    dt = H/level
    fields = iter(data[key].splitlines())
    prior = budget.prior_rows()
    audit = budget.Audit()
    intervals = []
    previous = None
    for i, (lines, terms) in enumerate(zip(books, ref["intervals"], strict=True)):
        magnetic, faces, opened, closed, result = unpack(lines, i, level, parent["histories"][-1])
        a, b = samples[2*i:2*i+2]
        qa = budget.parse(fields, a["epoch"], prior)
        qb = budget.parse(fields, b["epoch"], prior)
        if previous is not None:
            keys, last, q = previous
            require(opened == keys and last == [v[:3] for v in magnetic] and q == qa, "face or field gap")
        previous = closed, [v[3:] for v in magnetic], qb
        gas = hydro(audit, a, b, dt, magnetic, faces)
        _, _, pg0, pd0 = audit.solve(a, qa, method)
        _, _, pg1, pd1 = audit.solve(b, qb, method)
        gg, result["gg"] = source(audit, a, b, dt, qa, qb, budget.average(pg0, pg1), faces, "gg", terms, 1)
        gd, result["gd"] = source(audit, a, b, dt, qa, qb, budget.average(pd0, pd1), faces, "gd", terms, 4)
        corrections = [x+y for x, y in zip(gg, gd, strict=True)]
        result["original"] = thermal(audit, a, gas, magnetic, [0.]*N)
        result["adjusted"] = thermal(audit, a, gas, magnetic, corrections)
        result["max_cell_change"] = max(map(abs, corrections))
        result["changed_keys"] = sum(row[2] for row in faces.values())
        result["total"] = terms["total"]
        result["remainder"] = terms["total"]-fsum(corrections)
        audit.check("remaining energy", [result["remainder"]-terms["dg"]-terms["dd"]])
        intervals.append(result)
    require(next(fields, None) is None, "trailing field source")
    totals = {k: sum(row[k] for row in intervals) for k in ("posts", "faces", "changed_keys")}
    for tag in ("gg", "gd"):
        totals[tag] = {k: fsum(row[tag][k] for row in intervals) for k in intervals[0][tag]}
        totals[tag]["at_contact"] = fsum(row[tag]["residual"] for row in intervals if row["contact"])
    for tag in ("original", "adjusted"):
        totals[tag] = dict(min_pressure=min(row[tag]["min_pressure"] for row in intervals),
                           min_ratio=min(row[tag]["min_ratio"] for row in intervals),
                           below=sum(row[tag]["below"] for row in intervals))
    totals["total"] = fsum(row["total"] for row in intervals)
    totals["remainder"] = fsum(row["remainder"] for row in intervals)
    totals["max_cell_change"] = max(row["max_cell_change"] for row in intervals)
    audit.check("total energy", [totals["total"]-parent["energy"]])
    return dict(level=level, method=method, plain=sha(plain.encode()), trace=sha(text.encode()),
                restart=plain.splitlines()[-1].split()[1], intervals=intervals, totals=totals,
                errors=audit.errors)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("method", choices=METHODS)
    parser.add_argument("level", type=int, choices=LEVELS)
    parser.add_argument("trace", type=Path)
    parser.add_argument("plain", type=Path)
    args = parser.parse_args()
    measured = analyze(args.trace.read_text(encoding="ascii"), args.method, args.level)
    require(measured["plain"] == sha(args.plain.read_bytes()), "same-build control differs")
    print(json.dumps(measured, allow_nan=False, sort_keys=True))
