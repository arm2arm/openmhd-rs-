"""Serialize literal O7a inputs only. No spline, image search, jet or solver calls."""

import json
from hashlib import sha256
from itertools import product
from pathlib import Path
from sys import argv

HERE = Path(__file__).resolve().parent
LIMITS = {"cpu_request": 1, "cpu_limit": 1, "threads": 1, "memory": "2Gi", "seconds": 300}
PIN = "48d2cd14947e437cdcbb8f5066093c63f623e497"
SOURCES = (
    "docs/galaxy/BOUNDARY_MHD_SPEC.md",
    "docs/galaxy/BOUNDARY_MHD_KERNEL_REVIEW.md",
    "docs/galaxy/BOUNDARY_MHD_DESIGN_REVIEW.md",
    "docs/galaxy/BOUNDARY_MHD_REVISION_REVIEW.md",
    "docs/galaxy/boundary_mhd_sources.json",
    "docs/galaxy/boundary_mhd_kernel_review_sources.json",
    "docs/REANA.md",
    "tests/reference/m1_final_acceptance/acceptance.json",
)


def line(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n"


def digest(data):
    return sha256(data.encode()).hexdigest()


def xyz(values):
    return [float(x).hex() for x in values]


def owner(cell_id, y, speed, volume=1):
    return {"id": cell_id, "y": xyz(y), "v_minus_W": xyz(speed), "volume": float(volume).hex()}


# Round the nominal chart and owner coordinates ONCE, independently.
ANCHOR = xyz([.3, -.2, .7])
EXACT = xyz([.25, -.25, .5])
WIDTH = xyz([1, 1.5, .75])
REAL = owner(41, [.55, .3, 1], [1, 2, 3])
OTHER = owner(7, [1.05, .8, 1.15], [-3, 5, -2], .5)
LOW = owner(19, [.3, .3, 1], [-1, 4, 2], .25)
CORNER = owner(23, [.25, 1.25, .5], [2, -1, 5])
CENTER = owner(29, [.75, .5, .875], [1, 2, 3])
# y = a + L / 8 and y = a + L / 1024, respectively.
TINY = owner(31, [.375, -.0625, .59375], [1, 2, 3], 2.0**-1074)
SPARSE = owner(37, [.2509765625, -.24853515625, .500732421875], [1, 2, 3], 2.0**-1000)

# Literal Taylor data.  Each row gives beta, beta', beta'', beta''' left/right.
KNOTS = {
    -2: ("0", "0", "0", 0, 1),
    -1: ("1/6", "1/2", "1", 1, -3),
    0: ("2/3", "0", "-2", -3, 3),
    1: ("1/6", "-1/2", "1", 3, -1),
    2: ("0", "0", "0", -1, 0),
}

# Each component is keyed by a literal list of (m,sigma), NOT by an O7 search.
AXES = {
    "lower": [(-1, 1), (0, -1), (0, 1), (1, -1)],
    "upper": [(0, -1), (0, 1), (1, -1), (1, 1)],
    "plane0": [(0, -1), (0, 1)],
    "plane1": [(0, 1), (1, -1)],
}
ROOT = ("lower", "upper")
LOWER_PLANE = ("plane0", "upper")
UPPER_PLANE = ("lower", "plane1")
LEFT = ("plane0", "plane0", "plane1")
RIGHT = ("plane0", "plane1", "plane1")


def keys(node, templates):
    raw = []
    for cell, axes in templates.items():
        choices = [AXES[axis[k]] for axis, k in zip(axes, node)]
        for (i, a), (j, b), (k, c) in product(*choices):
            raw.append([cell, i, j, k, a, b, c])
    return sorted(raw)


def freeze(dest):
    dest.mkdir(parents=True, exist_ok=False)
    cases, words, jobs = [], [], []

    def add(name, kind, expect, *, phase="kernel", **params):
        case = dict(id=name, kind=kind, expect=expect, **params)
        cases.append(line(case))
        jobs.append(dict(case=name, phase=phase, resources=LIMITS, case_sha256=digest(cases[-1])))

    for knot, data in KNOTS.items():
        label = "m" + str(-knot) if knot < 0 else str(knot)
        for side, shift in [(0, 0), *product((-1, 1), (8, 20, 40))]:
            delta = side * 2.0**-shift
            suffix = ("-left" if side < 0 else "-right") + str(shift) if side else ""
            supported = (-2 < knot < 2 or (knot == -2 and side > 0) or (knot == 2 and side < 0))
            r = knot + delta
            add("k" + label + suffix, "kernel", "value", r=r.hex(), z=(.25 - r).hex(),
                a=EXACT, n=1, node_x=0,
                base=data[:3], third=data[3 if side < 0 else 4], delta=delta.hex(),
                support=supported)

    for r, value in [(-.75, "121/384"), (-.5, "23/48"), (.5, "23/48"), (.75, "121/384")]:
        add("probe-" + str(r).replace("-", "m").replace(".", "p"), "kernel", "value",
            r=r.hex(), z=(.25 - r).hex(), a=EXACT, n=1, node_x=0, support=True, beta=value)
    for r, wrong in [(-.75, "-41/384"), (-.5, "17/48")]:
        add("signed-" + str(r)[3:], "signed-cubic", "reject-mutant", r=r.hex(),
            z=(.25 - r).hex(), a=EXACT, n=1, node_x=0, beta=wrong)

    def deposition(name, n, node, anchor, owners, templates, **options):
        record = line({"id": name, "keys": keys(node, templates)})
        words.append(record)
        add(name, "deposit", "value", node=node, n=n, a=anchor, owners=owners,
            words_sha256=digest(record), **options)

    for node in product(range(2), repeat=3):
        xyz_id = "".join(map(str, node))
        deposition("root-" + xyz_id, 1, node, ANCHOR, [REAL], {41: [ROOT]*3})
        deposition("plane-" + xyz_id, 1, node, ANCHOR, [REAL, LOW],
                   {41: [ROOT]*3, 19: [LOWER_PLANE, ROOT, ROOT]}, algebra_planes=[19])
        deposition("corner-" + xyz_id, 1, node, EXACT, [CORNER],
                   {23: [LOWER_PLANE, UPPER_PLANE, LOWER_PLANE]}, algebra_planes=[23])

    for node in product(range(3), repeat=3):
        xyz_id = "".join(map(str, node))
        deposition("unequal-" + xyz_id, 2, node, ANCHOR, [REAL, OTHER],
                   {41: [LEFT]*3, 7: [RIGHT]*3})
        add("jet-" + xyz_id, "jets", "value", n=2, node=node, a=EXACT)

    for name, parent, defect in [
        ("nearest", "root-000", "nearest-layer-only"),
        ("unsigned", "root-111", "signed-denominator"),
        ("deduplicate", "corner-010", "merge-coincident"),
        ("unpaired", "plane-000", "omit-first"),
        ("unequal", "plane-111", "repeat-first"),
        ("endpoint", "root-111", "wrap-upper"),
        ("odd-gradient", "jet-011", "zero-normal-derivative"),
        ("even-gradient", "jet-211", "retain-odd-jet"),
    ]:
        add("bad-" + name, "mutation", "reject-mutant", parent=parent, defect=defect)

    for sign, tag in [(-1, "minus"), (1, "plus")]:
        add("uncertain-" + tag, "support-interval", "AuxiliaryImageBoundaryUnresolved",
            r=xyz([2*sign - 2.0**-48, 2*sign + 2.0**-48]))
    deposition("center-000", 1, (0, 0, 0), EXACT, [CENTER], {29: [ROOT]*3})
    for field, interval, parent in [
        ("beta", [-2.0**-60, 0, 2.0**-60], "k2"),
        ("D", [1, 1, 1 + 2.0**-39], "center-000"),
        ("N", [0, 0, 2.0**-39], "center-000"),
    ]:
        add("bad-bound-" + field.lower(), "bound", "reject-mutant", parent=parent,
            field=field, interval=xyz(interval))
    add("underflow", "root-failure", "AuxiliarySupportUnresolved", a=EXACT, n=1,
        node=[1, 1, 1], owners=[TINY], reason="underflow")
    add("empty", "root-failure", "AuxiliarySupportUnresolved", a=EXACT, n=1,
        node=[0, 0, 0], owners=[], reason="empty")
    add("uncertain-d", "root-failure", "AuxiliarySupportUnresolved", a=ANCHOR,
        n=1, node=[0, 0, 0], owners=[REAL], D_injected=xyz([0, 4]), reason="unresolved")
    add("plane-as-real", "real-owner", "reject-plane", a=ANCHOR, owners=[LOW])

    # Distinct later-stage algebra controls. These cannot qualify a physical run.
    later = {"phase": "grid"}
    for axis in range(3):
        for label, x, cell in [("lower", 0, 0), ("left", 1, 0), ("right", 1, 1), ("upper", 2, 1)]:
            sample, cells = [.5, .5, .5], [0, 0, 0]
            sample[axis], cells[axis] = x, cell
            sample[(axis+2) % 3], cells[(axis+2) % 3] = 1.5, 1
            add("hermite-" + "xyz"[axis] + "-" + label, "hermite", "value", n=2,
                a=EXACT, index=xyz(sample), element=cells, axis=axis, **later)
    deposition("reorder", 2, (0, 1, 2), ANCHOR, [OTHER, REAL],
               {7: [RIGHT]*3, 41: [LEFT]*3}, **later)
    for name, boost in [("boost-a", [2, -1, .5]), ("boost-b", [10, 7, -3])]:
        deposition(name, 2, (0, 1, 2), ANCHOR, [REAL, OTHER],
                   {41: [LEFT]*3, 7: [RIGHT]*3}, boost=xyz(boost), **later)
    for n in (4, 8, 16):
        add("covered-" + str(n), "covered", "requested-grid", n=n, a=EXACT,
            axis_indices=list(range(1, n, 2)), volume=1.0.hex(), v_minus_W=xyz([1, 2, 3]),
            **later)
    for name, expect in [("algebra", "rebuilt"), ("restart", "rebuild-identical"),
                         ("physical", "reject-coarsening")]:
        add("fallback-" + name, "fallback", expect, a=EXACT, n=4, owners=[SPARSE], mode=name,
            history=[[4, "empty"], [2, "underflow"], [1, "positive"]], **later)
    for field, value in [
        ("kernel", "signed-cubic"), ("qr", "unspecified"), ("stage", "predicted"),
        ("geometry_epoch", 12), ("state_epoch", 14), ("source_epoch", 16),
        ("active", 2), ("anchor", ANCHOR), ("time", 1.0.hex()),
        ("source_sha256", digest("stale source\n")), ("sorted_owner_map_sha256", digest("stale map\n")),
        ("chart_sha256", digest("stale chart\n")),
    ]:
        add("stale-" + field.replace("_", "-"), "cache", "reject-cache",
            field=field, replacement=value, **later)

    spec = {
        "schema": "openmhd.b-aux-kernel.v1", "baseline": PIN,
        "sources": {p: sha256((HERE.parents[3]/p).read_bytes()).hexdigest() for p in SOURCES},
        "scope": "author registration only, non-evolving algebra, independent review pending",
        "kernel": "anchored-even-beta3-v1", "qr": "boundary-qr-frobenius-v1",
        "profile": "box-conducting-slip-relative-v1", "images": "O7-complete-strict",
        "root_policy": "whole-grid-halving", "jet_policy": "shared-centered-xyz",
        "L": WIDTH, "X0": xyz([.5, -.25, 2]), "W": xyz([.25, -.5, .125]),
        "t0": 0.0.hex(), "time": .5.hex(), "stage": "old",
        "geometry_epoch": 11, "state_epoch": 13, "source_epoch": 15,
        "source_sha256": digest("no sources\n"), "seed": None,
        "nominal": {"a": ["3/10", "-1/5", "7/10"], "widths": ["1", "3/2", "3/4"],
                    "offset_fraction": ["1/4", "1/3", "2/5"], "y": ["11/20", "3/10", "1"]},
        "jet_axes": {"normal": [0, 1, 0], "tangential": [1, 2, 3], "amplitude": [1, 2, 3]},
        "tolerance": "1/1000000000000", "kernel_scales": [1, 1, 1],
        "algebra_tolerance": "1/10000000000",
        "image_box": [-4, 4], "word_order": ["CellId", "mx", "my", "mz", "sx", "sy", "sz"],
    }
    plan = {
        "schema": "openmhd.b-aux-reana.v1", "environment_sha256":
            "aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7",
        "preflight": {"resources": LIMITS, "requires": ["scoped-M1", "independent-literal-review"]},
        "reducer-check": {
            "resources": LIMITS, "requires": ["verified-preflight"],
            "checks": {"center-000": "accepted", "bad-weight": "rejected", "wrong-partner": "rejected"},
        },
        "phases": {"kernel": ["verified-preflight", "verified-reducer-check"], "grid": ["kernel-reviewed"]},
        "scheduling": "one independent workflow per row, all ready rows concurrently",
        "jobs": jobs,
    }
    for name, data in [("registration", spec), ("plan", plan)]:
        (dest / (name + ".json")).write_text(json.dumps(data, indent=2) + "\n")
    (dest/"cases.jsonl").write_text("".join(cases))
    (dest/"words.jsonl").write_text("".join(words))


if __name__ == "__main__":
    freeze(Path(argv[1]))
