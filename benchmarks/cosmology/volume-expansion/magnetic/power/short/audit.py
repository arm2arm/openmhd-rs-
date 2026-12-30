"""Verify archived receipts and reduce signed contrasts without evolving a state."""

import hashlib
import json
from math import fsum
from pathlib import Path

from probe import reduce
from power import MG, MD, near, parse, require

HERE = Path(__file__).resolve().parent
RUST = "34a8f04ba61a372ee2c0833e9513d6086a26cdb3"
PYTHON = "ed788ac72a6b9caeedb95c3e63d25a54029dc66b"
IMAGE = "aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify(folder, count, revision):
    base = HERE / folder
    meta = json.loads((base/"provenance.json").read_bytes())
    rows = meta["runs"]
    require(len(rows) == count and meta["revision"] == revision, folder)
    data = {}
    for case, r in rows.items():
        raw = (base/(case+".txt")).read_bytes()
        require(sha(raw) == r["archived_sha256"] and r["trailing_lfs_removed"] >= 0, case)
        require(sha(raw+b"\n"*r["trailing_lfs_removed"]) == r["output_sha256"], case)
        require(r["return_code"] == 0 and r["cpu"] == r["threads"] == 1, case)
        require(r["memory"] == ("2Gi" if revision == RUST else "1Gi"), case)
        require(r["image_sha256"] == IMAGE, case)
        if revision == RUST:
            inputs = {"solver"}
        else:
            inputs = {"power.py", "probe.py", "slab.py"}
            inputs.add("test_slab.py" if folder == "controls" else "trace.txt")
            if folder == "sparse-analysis":
                inputs.add(f"tree-guide-{case[1]}-4.txt")
        require(r["inputs"].keys() == inputs, case)
        if folder == "tests":
            require(b"1 passed; 0 failed; 0 ignored;" in raw and "--exact" in r["args"], case)
        elif folder == "controls":
            require(b"Ran 1 test" in raw and raw.strip().endswith(b"OK"), case)
        else:
            require(r["args"][:2] == ["timeout", "900"], case)
        for key, digest in r["inputs"].items():
            if key == "solver":
                target = "volume-expansion" + ("-tests" if folder == "tests" else "")
                actual = meta["binaries"][target]
            elif key == "trace.txt":
                path = HERE / folder.split("-")[0] / ("n"+case[1:]+".txt")
                actual = sha(path.read_bytes())
            elif key.startswith("tree-guide-"):
                actual = sha((HERE.parent/"rows"/key).read_bytes())
                original = json.loads((HERE.parent/"rows/provenance.json").read_bytes())
                require(actual == original["runs"][Path(key).stem]["archived_sha256"], key)
            else:
                root = HERE.parent if key == "power.py" else HERE
                actual = sha((root/key).read_bytes())
            require(actual == digest, key)
        data[case] = raw.decode()
    return data


def match(a, b):
    """Allow libm variation up to the registered absolute arithmetic tolerance."""
    if isinstance(a, dict):
        require(a.keys() == b.keys(), "keys")
        for key in a:
            match(a[key], b[key])
    elif isinstance(a, list):
        require(len(a) == len(b), "length")
        for x, y in zip(a, b):
            match(x, y)
    elif isinstance(a, float):
        near(a, b, "reader replay")
    else:
        require(a == b, "reader replay")


def interval(text, receipt, n, d):
    old = (HERE.parent/"rows"/f"tree-guide-{n}-4.txt").read_text() if d == 3 else None
    r = json.loads(receipt)
    match(r, reduce(text, n, d, old))
    if old is not None:
        physical = [row for row in text.splitlines(keepends=True)
                    if row.startswith(("STATE ", "PART ", "STEP "))]
        require(physical == old.splitlines(keepends=True)[1:16], "archived physical rows")
    for label, s in parse(text):
        if label == "STATE":
            near(s["mg"]/MG, 1., "gas mass", 1e-10)
            near(s["md"]/MD, 1., "point mass", 1e-10)
            near(s["a"], .25*(1-1/4096)**(-s["i"]/2), "clock")
            require(max(s["momentum"], s["flux"]) <= 1e-10, "momentum or flux")
    terms = r["split"]
    near(fsum(terms[k] for k in ("mass", "width", "translation_plus_kicks")),
         r["reference"]["defect"], "split with kicks")
    for c in r["costs"]:
        left = 5e8 - c["reserve"] - c["field"] - c["search"] - c["replay"]
        require(bool(c["extra"]) == (4*c["replay"] + c["search"] <= left), "refinement")
    return r


def differences(left, right):
    def contrast(x, y):
        return dict(total=y["total"]-x["total"],
                    **{k:y[k]["defect"]-x[k]["defect"] for k in ("lx","sx")})

    a, b = left["fixed"], right["fixed"]
    for k in ("3","15"):
        near(a[k]["initial_power"], b[k]["initial_power"], "initial power")
    require(left["header"]["tag"] == right["header"]["tag"], "initial gas digest")
    return dict(initial_gas=left["header"]["tag"],
                initial_power={k:a[k]["initial_power"] for k in a},
                live_total_change=right["defect"]-left["defect"],
                live_cross_change=right["live_cross"]-left["live_cross"],
                live_terms={k:right["parts"][k]["defect"]-v["defect"]
                            for k,v in left["parts"].items()},
                load_change_on_path={"3":contrast(a["3"],a["15"]),
                                     "15":contrast(b["3"],b["15"])},
                path_change_at_load={k:contrast(a[k],b[k]) for k in a})


def audit():
    verify("tests", 19, RUST)
    verify("controls", 6, PYTHON)
    cases = {}
    for d, folder in [(3,"sparse"),(15,"dense")]:
        traces = verify(folder, 2, RUST)
        reports = verify(folder+"-analysis", 2, PYTHON)
        for n in (3,6):
            cases[n,d] = interval(traces[f"n{n}d{d}"], reports[f"r{n}d{d}"], n, d)
    return {n:differences(cases[n,3], cases[n,15]) for n in (3,6)}


if __name__ == "__main__":
    print(json.dumps(audit(), sort_keys=True, indent=2, allow_nan=False))
