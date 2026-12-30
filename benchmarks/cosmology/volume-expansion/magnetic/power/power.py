"""Audit the work partition, EdS clock and transverse field on accepted paths."""
import hashlib
import json
import math
import sys
from itertools import product
from math import fsum, pi
from pathlib import Path

MG = 0.16 * 3 / (8 * pi)
MD = 0.84 * 3 / (8 * pi)
GUIDE = 0.25 * math.sqrt(MG)
WIDTH = 1 / 1024
RESPONSE = 2 * pi * 0.06 * WIDTH
RADIUS = (3 / (4 * pi * 27)) ** (1 / 3)
DAMPING = math.exp(-0.15 * 0.25 * WIDTH / RADIUS)


def require(ok, label):
    if not ok:
        raise ValueError(label)


def near(x, y, label, tolerance=1e-14):
    require(abs(x-y) <= tolerance, f"{label} {x} vs {y}")


def parse(text):
    rows = []
    for line in text.splitlines():
        kind, *tokens = line.split()
        record = {}
        for token in tokens:
            k, v = token.split("=")
            require(k not in record, "duplicate key")
            if k not in {"tag", "key", "offset", "middle", "final"}:
                v = float(v)
                require(math.isfinite(v), "nonfinite")
            record[k] = v
        rows.append((kind, record))
    return iter(rows)


def take(rows, kind):
    name, record = next(rows)
    require(name == kind, f"expected {kind}, got {name}")
    return record


def account(before, after, step, left, right):
    a, b = before["a"], after["a"]
    m = math.sqrt(a*b)
    near(step["k0"], 2*(math.sqrt(m)-math.sqrt(a)), "K0")
    near(step["k1"], 2*(math.sqrt(b)-math.sqrt(m)), "K1")
    near(step["drift"], 2*(a**-0.5-b**-0.5), "D")
    for j, parts in enumerate((left, right)):
        near(fsum(p["u"] for p in parts), step[f"u{j}"], "potential", 1e-11)
        require(all(0 <= p["recoil"] <= 2e-11 for p in parts), "net force")
    result = {}
    for x, y in zip(left, right):
        key = x["key"]
        require(key == y["key"] and key not in result, "interaction")
        gas, dm = x["gas"]+y["gas"], x["dm"]+y["dm"]
        binding = (a+b)/2 * (y["u"]-x["u"])
        result[key] = dict(gas=gas, dm=dm, binding=binding, defect=gas+dm+binding)
    wg, wd = (fsum(r[k] for r in result.values()) for k in ("gas", "dm"))
    near(wg, step["wg"], "gas work")
    near(wd, step["wd"], "DM work")
    dg = after["eg"] - before["eg"] - step["w0"] - step["w1"]
    dd = after["kd"] - before["kd"]
    near(dg, wg, "gas energy", 1e-10)
    near(dd, wd, "particle energy", 1e-10)
    direct = dg + dd + (a+b)/2*(step["u1"] - step["u0"])
    near(direct, step["defect"], "native")
    near(direct, fsum(r["defect"] for r in result.values()), "partition")
    require(0 <= step["incidence"] <= 1e-11 and 0 <= step["gcl"] <= 1e-12, "ALE")
    return result


def field(cells, n, seed):
    require([c["id"] for c in cells] == list(range(9*n)), "cell order")
    near(fsum(c["width"] for c in cells), 9, "domain", 1e-11)
    terms, areas, flux = [], [], []
    for c in cells:
        x, w = c["x"], c["width"]
        require(0 < w < 1, "width")
        # Undo physical dilution with a^2, then integrate the cell top hat.
        b = c["by"] / GUIDE
        ref = float(seed != "zero")
        integral = (math.sin(2*pi*(x+w/2))-math.sin(2*pi*(x-w/2))) / (2*pi)
        terms.append(2*(b-ref)*integral/9)
        areas.append((b*w*n-ref)**2)
        flux.append((b-ref)*w/9)
    near(fsum(flux), 0, "section flux", 1e-10)
    return fsum(terms), math.sqrt(fsum(areas)/len(cells))


def history(text, law, seed, n, count):
    rows = parse(text)
    header = take(rows, "CASE")
    flags = [law == "tree", seed == "gauge", seed == "zero"]
    tag = f"volume-power-v1-{n}-" + "-".join(str(b).lower() for b in flags)
    require(header == dict(tag=tag, steps=count, offset=str(seed != "uniform").lower()), "identity")
    keys = ["lg", "lx", "ld"] + (["sg", "sd", "sx"] if law == "tree" else [])
    states, steps, parts = [take(rows, "STATE")], [], []
    for i in range(1, count+1):
        kicks = [[take(rows, "PART") for _ in keys] for _ in range(2)]
        require(all([p["key"] for p in k] == keys for k in kicks), "components")
        step = take(rows, "STEP")
        require(step["i"] == i, "step index")
        if steps:
            near(step["u0"], steps[-1]["u1"], "boundary")
        steps.append(step)
        if i == count:
            cells = [take(rows, "CELL") for _ in range(9*n)]
        states.append(take(rows, "STATE"))
        parts.append(account(states[-2], states[-1], step, *kicks))
    if count == 4:
        restart = take(rows, "RESTART")
    end = take(rows, "END")
    require(next(rows, None) is None, "trailing output")
    if count == 4:
        require(restart["final"] == end["final"] != restart["middle"], "restart")
    for i, state in enumerate(states):
        require(state["i"] == i, "boundary index")
        near(state["a"], 0.25*(1-WIDTH/4)**(-2*i/count), "scale")
        near(state["mg"]/MG, 1, "baryons", 1e-10)
        near(state["md"]/MD, 1, "particles", 1e-10)
        require(max(state["momentum"], state["flux"]) <= 1e-10, "momentum or flux")
    near(fsum(s["drift"] for s in steps), WIDTH, "duration")
    if seed != "uniform":
        require(max(s["deformation"] for s in states) > 1e-10 and
                fsum(s["transported"] for s in steps) > 1e-10, "inactive motion")
    mode, surface = field(cells, n, seed)
    near(mode, states[-1]["mode"], "mode", 1e-11)
    near(surface, states[-1]["surface"], "area", 1e-11)
    if seed == "gauge":
        require(states[-1]["phi"] > 1e-10, "inactive cleaning")
    totals = {k: {v: fsum(p[k][v] for p in parts) for v in parts[0][k]} for k in keys}
    defect = fsum(s["defect"] for s in steps)
    result = dict(interactions=totals, defect=defect, mode=mode, surface=surface,
                  long=fsum(totals[k]["defect"] for k in keys if k.startswith("l")),
                  point_only=fsum(totals[k]["defect"] for k in keys if k.endswith("d")),
                  face_less_kick=fsum(s["face"]-s["wg"] for s in steps),
                  source=fsum(s["w0"]+s["w1"] for s in steps),
                  peaks={k: max(s[k] for s in states) for k in
                         ("momentum", "flux", "ls", "mean", "limited", "phi", "deformation")},
                  target=max(s["target"] for s in steps),
                  incidence=fsum(s["incidence"] for s in steps),
                  gcl=max(s["gcl"] for s in steps), **end)
    require(result["incidence"] <= 1e-10, "cumulative incidence")
    if seed == "uniform":
        error = max(abs(c["phi"]/1e-4-DAMPING) for c in cells)
        near(error, 0, "uniform damping", 1e-10)
        result["damping_error"] = error
    if seed in ("guide", "gauge"):
        result["response_error"] = abs(mode/RESPONSE - 1)
    return result, cells


def paired(a, b):
    require(len(a) == len(b) > 0, "pair size")
    return max(math.dist([x[k] for k in names], [y[k] for k in names])
               for x, y in zip(a, b) for names in (("bx", "by", "bz"), ("vx", "vy", "vz")))


def reduce(folder, phase):
    require(phase in ("first", "all"), "phase")
    meta = json.loads((folder/"provenance.json").read_bytes())
    original = json.loads((Path(__file__).resolve().parents[1]/"through-d.json").read_bytes())
    plan = [(a, b, 3, c) for (a, b), c in product(
        [("tree", "guide"), ("long", "uniform")], [2, 4])]
    if phase == "all":
        plan.extend(("long", *x) for x in product(("guide", "gauge"), (3, 6, 12, 24), (2, 4)))
        plan += [("tree", "guide", 6, c) for c in (2, 4)] + [("tree", "zero", 3, 4)]
    results, cells = {}, {}
    for case in plan:
        label = "-".join(map(str, case))
        run = meta["runs"][label]
        data = (folder/(label+".txt")).read_bytes()
        require(run["inputs"]["solver"] == meta["binaries"]["volume-expansion"] and
                run["args"] == ["timeout", "900", "./solver", "power", *map(str, case)] and
                run["return_code"] == 0 and
                hashlib.sha256(data).hexdigest() == run["archived_sha256"] and
                hashlib.sha256(data+b"\n"*run["trailing_lfs_removed"]).hexdigest() == run["output_sha256"],
                "receipt")
        r, cells[label] = history(data.decode(), *case)
        results[label] = r
        if case[:3] == ("tree", "guide", 3):
            old = original["cases"][f"expanding-offset-guide-{case[3]}"]
            near(r["defect"], old["replay_defect"], "original trajectory")
        if case[1] == "gauge":
            r["paired_max"] = paired(cells[label], cells[label.replace("gauge", "guide")])
            near(r["paired_max"], 0, "gauge leakage", 1e-10)
    e, f = [results[f"long-uniform-3-{c}"]["damping_error"] for c in (2, 4)]
    require(f < e or max(e, f) < 1e-13, "damping refinement")
    ratios = {}
    if phase == "all":
        for clock in (2, 4):
            for key in ("defect", "response_error"):
                values = [abs(results[f"long-guide-{n}-{clock}"][key]) for n in (3, 6, 12, 24)]
                ratios[f"{key}-{clock}"] = dict(coarse_over_fine=[x/y for x, y in zip(values, values[1:])],
                                                 improved=values[-1] < values[-2])
    return dict(cases=results, ratios=ratios, response_target=RESPONSE, damping_target=DAMPING)


if __name__ == "__main__":
    print(json.dumps(reduce(Path(sys.argv[1]), sys.argv[2]), sort_keys=True, indent=2, allow_nan=False))
