"""Verify the live slab experiment and replay it from the archived text streams."""
from hashlib import sha256
import json
import lzma
from math import fsum, remainder, sin, tau
from pathlib import Path
import re
import sys

import volume as v
from slices import read_slice
from volume import m, require

HERE = Path(__file__).resolve().parent
MOTION = HERE.parent
REPO = HERE.parents[5]
sys.path.insert(0, str(MOTION/"flux"))
import reduce as flux

PROFILES = {"volume": ("fixed-volume", "planes-volume"),
            "volume-e32": ("fixed-volume-e32", "planes-volume-e32")}
m.PROFILES.update(PROFILES)
for pair in PROFILES.values():
    for method in pair:
        m.GRIDS[method] = "EXPANDING_"+method.replace("-", "_").upper()+"_V1"


def digest(data):
    return sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=m.j.unique)


def physical(raw):
    rows = raw.splitlines(keepends=True)
    records = [r.split() for r in rows if r.startswith(b"RESTART ")]
    require([int(r[1]) for r in records] == list(range(16, 33))
            and all(len(r) == 4 and r[2] == r[3] and m.j.DIGEST.fullmatch(r[2].decode())
                    for r in records), "same-build checkpoint pairs")
    return [r for r in rows if not r.startswith(b"RESTART ")]


def slice_controls():
    meta = read(HERE/"slice-controls.json")
    revision = meta["revision"]
    files = [HERE/"slices.py", HERE/"test_slices.py", HERE/"rows/planes-volume-zero.xz"]
    inputs = {p.name: digest(p.read_bytes()) for p in files}
    expected = {"native_records", "wrong_indices_and_width"}
    require(revision.startswith("a53218267") and set(meta["runs"]) == expected, "slice controls")
    for key, row in meta["runs"].items():
        name = "om26-c2slicer30"+revision[:8]+"-"+key.replace("_", "-")+".1"
        out = row["progress"]
        proof = row["receipt"].splitlines()
        require(row["name"] == name and row["inputs"] == inputs
                and row["args"] == ["python3", "-B", files[1].name, "Slices.test_"+key, "-v"]
                and row["cpu"] == row["threads"] == 1 and row["memory"] == "1Gi"
                and row["output_sha256"] == digest(out.encode())
                and proof[-2:] == ["status 0", digest(out.encode())+"  progress"]
                and all(h+"  "+p in proof for p, h in inputs.items())
                and "Ran 1 test" in out and out.rstrip().endswith("OK"), key)
    return len(expected)


def controls():
    folder = HERE/"controls"
    meta = read(folder/"provenance.json")
    require(meta["profile"] == "volume" and meta["library_revision"].startswith("61b2b0e49")
            and meta["revision"].startswith("4aa3e2590") and meta["reader"].startswith("57e7e1e9b"),
            "control revisions")
    expected = {}
    src = REPO/"crates/cosmology"
    for phase, prefix, path in (
        ("lib", "plane_gravity::tests::", src/"src/plane_gravity/tests.rs"),
        ("unit", "tests::", src/"examples/expanding_guide/tests.rs"),
        ("unit", "volume::tests::", src/"examples/expanding_guide/volume/tests.rs"),
    ):
        for key in re.findall(r"#\[test\]\s*fn (\w+)\(", path.read_text()):
            solver = meta["library" if phase == "lib" else "unit_solver"]
            expected[key] = (phase, ["./solver", "--exact", prefix+key, "--nocapture"],
                             {"solver": solver})
    motion = [MOTION/"motion.py", MOTION/"test_motion.py", MOTION.parent/"growth.py",
              MOTION.parents[1]/"joint/joint.py", MOTION.parent/"test_growth.py"]
    for phase, files, suite in (("py", motion, "Motion"),
                                ("pyv", [HERE/"volume.py", HERE/"test_volume.py", *motion], "Volume")):
        hashes = {p.name: digest(p.read_bytes()) for p in files}
        for key in re.findall(r"def test_(\w+)\(", files[1].read_text()):
            expected[key] = (phase, ["python3", "-B", files[1].name, suite+".test_"+key, "-v"], hashes)
    expected["baseline"] = ("base", ["./solver", "--planes-product", "warm-guide", "8", "32"],
                            {"solver": meta["solver"]})
    require(len(expected) == 49 and set(expected) == meta["runs"].keys(), "complete controls")
    current = lzma.decompress((folder/"baseline.xz").read_bytes())
    for key, (phase, args, inputs) in expected.items():
        row = meta["runs"][key]
        raw = current if phase == "base" else row["output"].encode()
        proof = row["receipt"].splitlines()
        rev = meta["library_revision" if phase == "lib" else
                   "reader" if phase.startswith("py") else "revision"]
        name = "om26-cvpg30"+rev[:8]+phase+"-"+key.replace("_", "-")+".1"
        require(row["name"] == name and row["args"] == args and row["inputs"] == inputs
                and row["output_sha256"] == digest(raw) and row["threads"] == row["cpu"] == 1
                and row["memory"] == ("1Gi" if phase.startswith("py") else "2Gi")
                and row["phase"] == phase and row["resources"] == proof[1:5]
                and proof[-2:] == ["status 0", digest(raw)+"  progress"]
                and all(h+"  "+p in proof for p, h in inputs.items()), key)
        if phase in ("lib", "unit"):
            require(("test "+args[2]+" ... ok").encode() in raw and b"1 passed; 0 failed" in raw, key)
        if phase.startswith("py"):
            require(b"Ran 1 test" in raw and raw.rstrip().endswith(b"OK"), key)
    base = MOTION/"product/rows"
    key = "planes-product-warm-guide-8-32"
    prior = read(base/"provenance.json")
    case = ("planes-product", "warm-guide", 8, 32)
    original = m.authenticate(base, key, prior["runs"][key], prior["solver"], case)
    require(m.history(current, *case)["passed"] and physical(original) == physical(current),
            "centroid replay")
    return dict(controls_verified=len(expected)+slice_controls(), physical_rows=len(physical(current)),
                physical_sha256=digest(b"".join(physical(current))),
                full_cross_build_equality=original == current)


def endpoints(lines, off, n, rows):
    """Match the independent per-plane records to individual particles and gas cells."""
    require(lines[off] == f"CELLS {n**3}", "endpoint header")
    stream = iter(lines[off+1:off+1+2*n**3])
    cells = [m.j.read(stream, "GAS", i) for i in range(n**3)]
    dark = [m.j.read(stream, "DM", i) for i in range(n**3)]
    peak = 0.
    for i, record in enumerate(rows):
        mass, x, gg, gu, gd, cu, dg, du, dd, pu = record
        require(abs(fsum(c["m"] for c in cells[i::n])-mass) < 1.e-12, "slice gas mass")
        for gas, particle in zip(cells[i::n], dark[i::n], strict=True):
            peak = max(peak, abs(gas["gx"]-gg-gd), abs(gas["gy"]), abs(gas["gz"]),
                       abs(gas["potential"]-gu-cu), abs(remainder(particle["x"]-x, 1.)))
        peak = max(peak, abs(dark[i]["gx"]-dg-dd), abs(dark[i]["potential"]-du-pu))
    require(peak < 1.e-10, "slice field or particle mismatch")
    return peak


def evaluate(raw, grid, name, n, steps):
    eps = 1/32 if grid.endswith("-e32") else 1/16
    require(raw.endswith(b"\n") and b"\r" not in raw, "record framing")
    lines = raw.decode("ascii").splitlines()
    rs = [m.j.read(iter([line]), "ROW", i)
          for i, line in enumerate(s for s in lines if s.startswith("ROW "))]
    kicks = [m.j.read(iter([line]), "STEP", i+1)
             for i, line in enumerate(s for s in lines if s.startswith("STEP "))]
    starts = [i for i, line in enumerate(lines) if line.startswith("PLANES ")]
    require(len(starts) == len(rs) == steps+1 and len(kicks) == steps, "boundary count")
    gravity, split, skip = [], [], set()
    for i, (start, clocks) in enumerate(zip(starts, rs, strict=True)):
        stream = iter(lines[start:start+n+2])
        points = m.values(stream, "PLANES", i, 3*n)
        centers, widths, _ = m.planes(points, n)
        boxes = [(c[0]-.5*w[0], c[0]+.5*w[0]) for c, w in zip(centers[:n], widths[:n])]
        self_energy, cross, short, symmetry = m.values(stream, "VOLUME", i, 4)
        rows = [read_slice(stream, i, j) for j in range(n)]
        skip.update(range(start+1, start+n+2))
        masses, dark_x = ([r[k] for r in rows] for k in (0, 1))
        require(0 <= symmetry <= 1.e-10 and abs(fsum(masses)-clocks["gas_mass"]) < 1.e-12,
                "slab geometry or mass")
        state = v.solve(boxes, masses, dark_x, eps)
        check = v.compare(state, rows, clocks["tree"], short, [self_energy, cross])
        check["symmetry"] = symmetry
        if i in (0, steps):
            check["endpoints"] = endpoints(lines, start+n+2, n, rows)
        gravity.append(check)
        if i:
            split.append(v.balance(previous, state, rs[i-1]["a"], clocks["a"], kicks[i-1]["face_work"]))
        else:
            def sine(x, g):
                return -2*tau*fsum(sin(tau*u)*z for u, z in zip(x, g, strict=True))/(n*.001)
            opening = {label: sine(xs, [r[column] for r in rows])
                       for label, column, xs in (("gg", 2, [c[0] for c in centers[:n]]),
                                                 ("gd", 4, [c[0] for c in centers[:n]]),
                                                 ("dg", 6, dark_x), ("dd", 8, dark_x))}
        previous = state
    original = ("\n".join(line for i, line in enumerate(lines) if i not in skip)+"\n").encode()
    report = m.history(original, grid, name, n, steps)
    result = dict(boundaries=len(gravity), opening=opening,
                  peaks={k: max(x.get(k, 0.) for x in gravity) for k in gravity[0]},
                  change={k: fsum(s[k] for s in split) for k in split[0]},
                  absolute={k: fsum(abs(s[k]) for s in split) for k in split[0]})
    require(max(result["absolute"][k] for k in ("split_error", "face_error")) < 1.e-12,
            "accumulated binding or face work error")
    if name == "warm-guide":
        material = flux.diagnostics(original, n, steps)
        require(material["valid"], "invalid slab flux comparison")
        result["flux"] = dict(consistency=material["consistency"], rms=material["end"]["rms"],
                              relative=material["end"]["relative_rms"])
    report["slab"] = result
    return report


def reduce_archive():
    control = controls()
    folder = HERE/"rows"
    meta = read(folder/"provenance.json")
    provenance = read(HERE/"controls/provenance.json")
    require(all(meta[k] == provenance[k] for k in ("profile", "revision", "solver", "reader",
                "library_revision", "library", "unit_solver", "compiler")), "release identity")
    inventory = {key: v for profile in PROFILES
                 for key, v in m.inventory(meta["through"], profile).items()}
    jobs = meta["runs"]
    require(set(jobs) == inventory.keys() and len(set(j["name"] for j in jobs.values())) == len(jobs),
            "complete paired stage")
    data, checks, differences = {}, {}, {}
    flux.preflight()
    for key, case in inventory.items():
        phase = "n"+str(case[2]) if "warm-" in key else "null"
        require(jobs[key]["phase"] == phase and jobs[key]["name"] ==
                "om26-cvpg30"+meta["revision"][:8]+phase+"-"+key+".1", "release group")
        raw = m.authenticate(folder, key, jobs[key], meta["solver"], case)
        data[key] = evaluate(raw, *case)
    for pair in PROFILES.values():
        for grid in pair:
            for n in (8, 16):
                subset = {k.removeprefix(grid+"-"): item for k, item in data.items()
                          if k.startswith(grid+"-warm-")}
                if f"warm-guide-{n}-32" in subset:
                    checks[f"{grid}-{n}"] = m.g.comparisons(subset, n)
    static = read(MOTION/"half/force/slab.json")
    for key, case in inventory.items():
        grid, name, n, steps = case
        if grid.endswith("-e32") or not name.startswith("warm-"):
            continue
        a, b = data[key], data[key.replace("-warm-", "-e32-warm-")]
        delta = {k: b["slab"]["opening"][k]-u for k, u in a["slab"]["opening"].items()}
        expected = static[str(n)]
        err = max(abs(delta[k]-expected[t]["volume_cross"]) for k, t in (("gd", "gas"), ("dg", "dm")))
        require(err < 1.e-9, "opening slab response")
        changes = {s: b["rows"][-1]["growth"][s]["amplitude"]-a["rows"][-1]["growth"][s]["amplitude"]
                   for s in ("gas", "dm")}
        differences[key] = dict(opening=delta, opening_error=err, growth=changes)
    return m.summary(dict(cases=data, comparisons=checks, controls=control, softening=differences,
                          passed=all(v["passed"] for v in [*data.values(), *checks.values()])))


if __name__ == "__main__":
    report = reduce_archive()
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    raise SystemExit(0 if report["passed"] else 1)
