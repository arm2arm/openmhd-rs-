"""Compare complete coupled curves with the archived source drawing."""
from hashlib import sha256
import json
import lzma
import math
from pathlib import Path

from audit import RULES, require, trajectory

SIDES = (16, 32)
METRICS = ("energy", "axial")
VISIBLE = {"energy": range(1, 65), "axial": range(32, 65)}


def checked(path, expected):
    buf = Path(path).read_bytes()
    require(sha256(buf).hexdigest() == expected, "changed input "+path)
    return json.loads(buf)


def statistics(samples, bounds):
    require(len(samples) == len(bounds) > 0, "sample count")
    inside, errors = [], []
    for value, (center, low, high) in zip(samples, bounds):
        require(0 <= low <= center <= high < math.inf and 0 <= value < math.inf, "stroke")
        errors.append(value-center)
        inside.append(low <= value <= high)
    return dict(count=len(errors), mae=math.fsum(map(abs, errors))/len(errors),
                signed=math.fsum(errors)/len(errors), maximum=max(map(abs, errors)),
                inside=sum(inside)), inside, errors


def matched(measured, n):
    native = measured["curve"]
    require(n in SIDES and len(native) == 4*n+1, "wrong grid or clock")
    return native[::n//16]


def scoring(curves, paper):
    methods = {}
    residuals = {}
    for rule in RULES:
        results, hits, errors = {}, {}, {}
        for j, key in enumerate(METRICS):
            clocks = VISIBLE[key]
            values = [curves[rule][i][j] for i in clocks]
            bounds = [paper[key][i] for i in clocks]
            results[key], hits[key], errors[key] = statistics(values, bounds)
        results["both_ticks"] = [t for t, x, y in zip(VISIBLE["axial"], hits["energy"][-33:],
                                                     hits["axial"]) if x and y]
        results["both"] = len(results["both_ticks"])
        methods[rule], residuals[rule] = results, errors
    for rule in RULES[:-1]:
        methods[rule]["interface_worse_ticks"] = {
            k: [i for i, x, y in zip(VISIBLE[k], residuals["interface"][k], residuals[rule][k])
                if abs(x) > abs(y)] for k in METRICS}
    return methods


def separation(coarse, fine, key):
    j = METRICS.index(key)
    require(len(coarse) == len(fine) == 65, "incomplete comparison")
    values = [b[j]-a[j] for a, b in zip(coarse, fine)]
    # The seed is not a time advance. Its energy difference can include
    # last-bit summation differences between the solver and the reader.
    return dict(delta=values, first_negative=next((i for i in range(1, 65) if values[i] < 0), None),
                positive_visible=sum(values[i] > 0 for i in VISIBLE[key]))


def compare():
    old = checked("prior.json",
                  "9e94104dc5f567396920fc9940e38f00d7b9af80b90e24dfd85ad2e6f7bc6c5f")
    phase = checked("phase.json",
                    "9153b75afdbc69612627be4e38e595937a131135d64ded9161827fdf91807d3a")
    jobs = json.loads(lzma.decompress(Path("measurements.json.xz").read_bytes()))
    names = [j["name"] for group in jobs.values() for j in group.values()]
    require(len(set(names)) == len(names) == 12, "distinct trajectory jobs")
    samples = phase["samples"]
    require([s["t"] for s in samples] == [i/1024 for i in range(65)], "phase clocks")
    data, curves = {}, {}
    for j, n in enumerate(SIDES):
        paper = {key: [s[key]["paper"][j] for s in samples] for key in METRICS}
        for metric, clocks in VISIBLE.items():
            require(all(paper[metric][i] is not None for i in clocks), "clipped reference")
        short = {k: trajectory(jobs["short"][k+str(n)], n, k, "short", old)
                 for k in ("pressure", "interface")}
        track = {k: trajectory(jobs["track"][k+str(n)], n, k, "track", old) for k in RULES}
        require(len({case["frames"][0]["frame"] for case in track.values()}) == 1, "seed mismatch")
        native = {k: matched(v, n) for k, v in track.items()}
        error = max(abs(native["drift"][i][col]-row[key]["drift"]["values"][j])
                    for i, row in enumerate(samples) for col, key in enumerate(METRICS))
        require(error <= 1e-10, "Drift differs from recorded trajectory")
        scores = scoring(native, paper)
        data[n] = dict(short=short, track=track, drift_error=error, scores=scores)
        curves[n] = native
    delta = {rule: {key: separation(curves[16][rule], curves[32][rule], key) for key in METRICS}
             for rule in RULES}
    inherited = {}
    for rule in ("pressure", "interface"):
        def values(n):
            frames = data[n]["short"][rule]["frames"][1::n//16]
            return [r["axial"] for r in frames]
        series = [y-x for x, y in zip(values(16), values(32))]
        inherited[rule] = dict(delta=series, changes=[b-a for a, b in zip(series, series[1:])])
    return dict(grids=data, separation=delta, inherited=inherited)


if __name__ == "__main__":
    print(json.dumps(compare(), sort_keys=True, indent=2, allow_nan=False))
