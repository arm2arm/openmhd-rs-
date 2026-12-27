#!/usr/bin/env python3
"""Check whether *any* four-row strip could meet the registered square-data limits."""
from fractions import Fraction
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SQUARE = HERE.parent
MANIFEST = "abd4652a7b7771a2e78aedf037efa4fde55eb1425f6bdce1b6880cde82544b1d"
RELEASE = "ca7c4f9d2086eb17f2ae765e0d1b8c802a6304a529b2a6904bc19bcbd9653c66"
RIDGES = "5c687c079651388f314ce04596017e204bee79f182a6043de011489d023099e8"
PROTOCOL = "18c6e9eea013d3bea6f27f78ae288a1e1a379b221a09504172be548e757e5ecc"
DENOMINATOR = 100_000_000
TOL = 1/DENOMINATOR
FIELDS = ("density", "px", "py", "pz", "energy")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def separated(values):
    """Both interval endpoints increase with v. Only the two extrema can bind."""
    require(values and all(math.isfinite(x) for x in values), "empty or nonfinite lane")
    lo, hi = min(values), max(values)
    scale = max(1., abs(lo))+max(1., abs(hi))
    # Fast reject for safely overlapping intervals. Near contact and every
    # positive witness use rational arithmetic, including the decimal limit.
    if hi-lo < .99*TOL*scale:
        return None
    a, b = Fraction(lo), Fraction(hi)
    gap = b-a-Fraction(1, DENOMINATOR)*(max(1, abs(a))+max(1, abs(b)))
    if gap <= 0:
        return None
    return dict(low=lo, high=hi, low_copy=values.index(lo), high_copy=values.index(hi),
                gap=float(gap), required_tolerance=float((b-a)/(max(1, abs(a))+max(1, abs(b)))))


def screen(cells, n, ny, area):
    require(n > ny > 0 and n % ny == 0 and len(cells) == n*n
            and math.isfinite(area) and area > 0, "grid or area")
    require(all(len(c) == len(FIELDS) and c[0] > 0 and c[4] > 0 for c in cells),
            "cell count or positivity")
    entries = {}
    for j, field in enumerate(FIELDS):
        values = [c[j]/area for c in cells]
        if j == 0:
            rho = values
        worst, count = None, 0
        for offset in range(n*ny):
            witness = separated(values[offset::n*ny])
            if witness is None:
                continue
            count += 1
            if worst is None or witness["required_tolerance"] > worst["required_tolerance"]:
                lane, x = divmod(offset, n)
                worst = dict(x=x, lane=lane, low_row=lane+ny*witness["low_copy"],
                             high_row=lane+ny*witness["high_copy"], **witness)
        entries[field] = dict(disjoint=count, worst=worst)
    mean = [math.fsum(rho[i::n])/n for i in range(n)]
    rms = math.sqrt(math.fsum((v-mean[i % n])**2 for i, v in enumerate(rho))/len(rho))
    scale = math.sqrt(math.fsum(max(1., abs(v))**2 for v in rho)/len(rho))
    bound = TOL*(1+scale)
    count = sum(r["disjoint"] for r in entries.values())
    return dict(fields=entries, disjoint=count, transverse_rms=rms, rms_bound=bound,
                rms_excluded=rms >= bound, excluded=count > 0 or rms >= bound)


def timing(rows):
    require(len(rows) == 18*64+1, "stress sample inventory")
    first = None
    for i, row in enumerate(rows):
        require(row["t"] == i/64 and row["variance"] >= row["variance_y"] >= 0
                and math.isfinite(row["density"]), "stress clock or variance")
        rms = math.sqrt(row["variance_y"])
        limit = TOL*(1+math.sqrt(1+row["density"]**2+row["variance"]))
        if rms >= limit and first is None:
            first = dict(t=i/64, transverse_rms=rms, loose_bound=limit)
    return first


def checked(path, expected):
    data = path.read_bytes()
    require(sha256(data).hexdigest() == expected, "changed "+path.name)
    return data


def review():
    sys.path.insert(0, str(SQUARE))
    import balanced as b
    import ridges
    e, rows = b.e, SQUARE/"rows"
    checked(HERE/"PROTOCOL.md", PROTOCOL)
    meta = json.loads(checked(rows/"provenance.json", MANIFEST), object_pairs_hook=e.unique)
    archive = json.loads(checked(SQUARE/"through-18.json", RELEASE), object_pairs_hook=e.unique)
    prior = json.loads(checked(SQUARE/"ridges-18.json", RIDGES), object_pairs_hook=e.unique)
    binary = e.build(meta)
    require(archive["manifest_sha256"] == MANIFEST and archive["binary"] == binary
            and archive["passed"] is True and prior["balanced_sha256"] == RELEASE, "square release")
    frames, first = {}, {}
    for gas in ("g2", "g53"):
        for cap in (256, 512):
            key = f"{gas}-axis-{cap}-18"
            stream = b.packet(rows, meta["runs"][key], binary, gas, "axis", cap, 18)
            require(next(stream, "") == e.header(gas, "axis", cap, 18, binary)
                    and next(stream, "").split() == ["COLUMNS", *e.o.COLUMNS], "axis header")
            checkpoints = archive["cases"][key]["legacy"]["checkpoints"]
            samples = []

            def observe(records):
                for record in records:
                    if record.startswith("FINE "):
                        data = e.o.cooled.numbers(record, "FINE", len(e.o.COLUMNS))
                        samples.append(dict(zip(e.o.COLUMNS, data)))
                    yield record

            for t, line, cells, digest in ridges.frames(observe(stream), 128, 18, checkpoints):
                epoch = f"{gas}-axis-{cap}-{t}"
                old = prior["boundaries"]["balanced"][epoch]
                require(old["cells_sha256"] == digest and old["checkpoint"] == checkpoints[str(t)],
                        "square checkpoint")
                result = screen(cells, 128, 4, (8/128)**2)
                row = dict(zip(e.o.COLUMNS, e.o.cooled.numbers(line, "ROW", len(e.o.COLUMNS))))
                require(row["t"] == t and row["variance_y"] == old["variance_y"]
                        == samples[t*64]["variance_y"]
                        and abs(math.sqrt(row["variance_y"])-result["transverse_rms"]) < 1e-12,
                        "transverse RMS reconstruction")
                frames[epoch] = dict(cells_sha256=digest, **result)
            first[key] = timing(samples)
    require(len(frames) == 12 and len(first) == 4, "incomplete radial inventory")
    failures = sorted(k for k, frame in frames.items() if frame["excluded"])
    return dict(manifest_sha256=MANIFEST, release_sha256=RELEASE, ridges_sha256=RIDGES,
                protocol_sha256=PROTOCOL, tolerance=TOL, frames=frames,
                first_loose_rms_exclusion=first, excluded_epochs=failures, feasible=not failures)


if __name__ == "__main__":
    report = review()
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    sys.exit(0 if report["feasible"] else 1)
