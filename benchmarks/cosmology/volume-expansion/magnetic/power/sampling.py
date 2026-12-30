"""Compare live particle sampling at identical gas and PM resolution."""
import hashlib
import json
import sys
from pathlib import Path

from power import MD, history, near, parse, reduce, require, take


def load_record(data, dense):
    if not dense:
        return data
    first, body = data.split("\n", 1)
    load = take(parse(first), "LOAD")
    require(load["nx"] == 15 and load["count"] == 135, "particle load")
    near(load["mass"]*135, MD, "point mass")
    return body


def compare(original, repeat):
    for k in ("defect", "mode", "surface"):
        near(original[k], repeat[k], k)
    for k in ("ls", "mean", "limited"):
        near(original["peaks"][k], repeat["peaks"][k], k)
    for k in ("lg", "lx", "ld"):
        for term in ("gas", "dm", "binding", "defect"):
            near(original["interactions"][k][term], repeat["interactions"][k][term], term)


def improves(values, previous):
    x, y, z = map(abs, values)
    return z < y < x and y < abs(previous)


def audit(folder, phase):
    require(phase in ("repeat", "all"), "phase")
    base = reduce(folder.parent/"rows", "all")["cases"]
    meta = json.loads((folder/"provenance.json").read_bytes())
    cases, checks = {}, {}
    plan = [("long", 12, 4)]
    if phase == "all":
        plan.extend(("dense", n, count) for n in (3, 6, 12, 24) for count in (2, 4))
    for law, n, count in plan:
        label = f"{law}-guide-{n}-{count}"
        run = meta["runs"][label]
        data = (folder/(label+".txt")).read_bytes()
        require(run["inputs"]["solver"] == meta["binaries"]["volume-expansion"] and
                run["args"] == ["timeout", "900", "./solver", "power", *label.split("-")] and
                run["return_code"] == 0 and
                hashlib.sha256(data).hexdigest() == run["archived_sha256"] and
                hashlib.sha256(data+b"\n"*run["trailing_lfs_removed"]).hexdigest() == run["output_sha256"],
                "receipt")
        body = load_record(data.decode(), law == "dense")
        r, _ = history(body, "long", "guide", n, count)
        cases[label] = r
        if law == "long":
            compare(base[label], r)
    if phase == "all":
        for clock in (2, 4):
            ref = base[f"long-guide-12-{clock}"]
            runs = [cases[f"dense-guide-{n}-{clock}"] for n in (6, 12, 24)]
            checks[clock] = dict(
                total=improves([s["defect"] for s in runs], ref["defect"]),
                cross=improves([s["interactions"]["lx"]["defect"] for s in runs],
                               ref["interactions"]["lx"]["defect"]))
    return dict(cases=cases, improved=checks)


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1]), sys.argv[2]), indent=2, sort_keys=True, allow_nan=False))
