"""One REANA case. Verify the three original streams before any intervention."""
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

from seam import bound
from transport import LIMIT, require


FIELDS = ("opening", "closing", "work", "min_pressure", "min_density",
          "impulse_residual", "mass_residual", "energy_residual",
          "seam_l1", "inward_l1", "other_l1", "seam_work", "inward_work",
          "other_work")
STREAMS = {"record.faces": "sha256", "solver.txt": "stdout_sha256", "work.txt": "work_sha256"}


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def check(row, base, old_d, old_c):
    require(all(math.isfinite(row[k]) for k in FIELDS), "nonfinite measurement")
    require(min(row["min_density"], row["min_pressure"]) > 0, "positivity")
    for k in ("impulse_residual", "mass_residual", "energy_residual"):
        require(0 <= row[k] < LIMIT, k)
    need = row["opening"] + row["closing"] - row["work"]
    require(row["deficit"] == need, "kinetic minus face work")
    require(row["capacity"] >= 0 and row["capacity"] == row["a"] - row["b"],
            "closing capacity")
    require(row["margin"] == row["capacity"] - need, "capacity less need")
    if need <= LIMIT:
        verdict = "overshoot" if need < -LIMIT else "unresolved"
    elif abs(row["margin"]) <= LIMIT:
        verdict = "unresolved"
    else:
        verdict = "feasible" if row["margin"] > 0 else "excluded"
    require(row["verdict"] == verdict, "capacity verdict")
    if verdict == "feasible":
        x = row["factor"]
        require(0 <= x <= 1 and 0 <= row["error"] < LIMIT
                and abs(x * (row["a"] - x * row["b"]) - need) < LIMIT, "witness")
    else:
        require(row["factor"] is None and row["error"] is None, "unexpected witness")
    for k in ("seam", "inward", "other"):
        require(row[k + "_l1"] >= 0, "transport magnitude")
    released = sum(row[k + "_work"] for k in ("seam", "inward", "other"))
    require(abs(released - (row["work"] - base["work"])) < LIMIT, "signed transport")
    if row["t"] == 0:
        require(all(row[k] == 0 for k in FIELDS[-6:]), "unchanged transport")
        require(abs(row["work"] - old_d[1]) < LIMIT
                and abs(need - old_d[3]) < LIMIT
                and abs(row["capacity"] - old_c[2]) < LIMIT
                and verdict == old_c[-1], "prior work, capacity and verdict")


def measure(lines, j, t, n):
    tag, step, frac, *values = next(lines).split()
    require(tag == "R" and int(step) == j and float(frac) == t
            and len(values) == len(FIELDS), "step inventory")
    row = dict(zip(FIELDS, map(float, values)))
    pairs = []
    for _ in range(3 * n**2):
        tag, *values = next(lines).split()
        require(tag == "P" and len(values) == 5, "closing pair")
        pairs.append(tuple(map(float, values)))
    need = row["opening"] + row["closing"] - row["work"]
    # A nonpositive saving has no constructive witness under this bound.
    # Ask for an unattainable positive target to recover just the maximum.
    capacity = bound(pairs, need if need > LIMIT else 1e99)
    if need <= LIMIT:
        capacity.update(margin=capacity["capacity"] - need,
                        verdict="overshoot" if need < -LIMIT else "unresolved")
    return dict(row, j=j, t=t, deficit=need, **capacity)


def run(key):
    _, seed, spin, side = key.split("-")
    args = [seed, spin, side]
    prior = read("entropy.json")["cases"][key]
    deficit = read("deficit.json")["values"][key]
    capacity = read("capacity.json")["values"][key]
    with Path("solver.txt").open("xb") as f:
        subprocess.run(["./solver", "--opening-reference", *args], stdout=f, check=True)
    identity = {k: digest(k) for k in STREAMS}
    require(identity == {k: prior[v] for k, v in STREAMS.items()},
            f"original history did not reproduce {identity}")
    checkpoints = [digest(f"parent-{i}.bin") for i in range(1, 33)]
    lines = iter(subprocess.check_output(
        ["./solver", "--opening-probe", *args], text=True).splitlines())
    rows = []
    for i in range(32):
        steps = [measure(lines, i + 1, t, int(side)) for t in (0., .5, 1.)]
        for row in steps:
            check(row, steps[0], deficit[i], capacity[i])
        rows.extend(steps)
    require(next(lines, None) is None, "extra measurements")
    return dict(key=key, original=prior["workflow"], identity=identity,
                checkpoints=checkpoints, rows=rows)


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]), allow_nan=False, separators=(",", ":")))
