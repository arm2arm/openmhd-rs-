"""One REANA trajectory and independent synchronization checks for ADAPTIVE.md."""

import argparse
import csv
from hashlib import sha256
from itertools import groupby
import json
import math
from pathlib import Path
import subprocess
import tarfile


SOURCE = "64f32d501533103653e1f7a5e3faa00b6315d86aae81e889f27d714e9a61224d"
INITIAL = "71350b163cbacd16bf781e880135b5d0ab139e1904e261db83fadb72fe8768d9"
SOLVER = "58a99bfebb103e970ad027705fd43fb08f2125a7c108b4aa394e99b9d18335d9"
SIZE = 64**3
START = 1/64
EPOCHS = (0.3535533905932738, 0.5946035575013605, 1.)
EARLY = (START*math.exp(0.0024),)
CASES = {
    # PM side, cap in ln a, short-range eta.
    "coarse": (512, 0.0025, 0.0025),
    "fine": (512, 0.00125, 0.0025),
    "local": (512, 0.0025, 0.000625),
    "joint": (512, 0.00125, 0.000625),
    "mesh": (256, 0.00125, 0.000625),
}
CLOCK = "step,scale_start,scale_end,bin,particles,pair_kicks,finest_intervals,mesh_evaluations"
NATIVE = "id,mass,x,y,z,vx,vy,vz,qx,qy,qz"


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(path):
    h = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024**2), b""):
            h.update(chunk)
    return h.hexdigest()


def arguments(key):
    side, cap, eta = CASES[key]
    return ["./solver", "--threads", "8", "--gaussian-split-tsc", "0.01",
            "--block-step", str(eta), "12", "initial.csv", "100", str(side),
            "0.308", "100", "43.0187083681447", str(START), str(cap), "epochs", "native"]


def expected_counts(cap, early):
    factor = {0.0025: 1, 0.00125: 2}[cap]
    return (factor,) if early else tuple(n*factor for n in (1248, 1456, 1664))


def audit_clock(stream, cap, early, size=SIZE):
    """Check all step boundaries, including intervals without short-range subcycling."""
    epochs = EARLY if early else EPOCHS
    counts = expected_counts(cap, early)
    rows = csv.DictReader(stream)
    require(rows.fieldnames == CLOCK.split(","), "wrong clock columns")
    target = previous = START
    mixed, population, kicks = [], [0]*13, [0]*13
    high = step = pm = index = 0
    for step, (number, block) in enumerate(groupby(rows, lambda r: int(r["step"])), 1):
        block = list(block)
        require(index < len(counts) and number == step and 1 <= len(block) <= 13,
                "step or bin inventory")
        end = float(block[0]["scale_end"])
        target = epochs[index]
        require(previous < end <= target and
                abs(math.log(end/previous)-min(cap, math.log(target/previous))) < 1e-14,
                "unexpected PM step")
        occupancies = []
        evaluations = 2 if step == 1 else 1
        for i, row in enumerate(block):
            n, pairs = int(row["particles"]), int(row["pair_kicks"])
            require(None not in row and n >= 0 and pairs >= 0
                    and int(row["bin"]) == i and int(row["mesh_evaluations"]) == evaluations
                    and int(row["finest_intervals"]) == 2**(len(block)-1)
                    and float(row["scale_start"]) == previous and float(row["scale_end"]) == end,
                    "bin clock, count or PM inventory")
            population[i] += n
            kicks[i] += pairs
            occupancies.append(n)
        require(sum(occupancies) == size and occupancies[-1] > 0, "missing or extra particles")
        if sum(n > 0 for n in occupancies) > 1:
            mixed.append(step)
        pm += evaluations
        high = max(high, len(block)-1)
        if step == counts[index]:
            require(end == target, "missed synchronized output")
            index += 1
        previous = end
    require(step == counts[-1] and index == len(counts) and previous == epochs[-1],
            "incomplete history")
    require(early or mixed, "no mixed interval in full history")
    return dict(steps=step, pm_evaluations=pm, first_mixed=mixed[0] if mixed else None,
                mixed_steps=len(mixed), highest_bin=high, particles_per_bin=population,
                pair_kicks_per_bin=kicks, total_pair_kicks=sum(kicks))


def snapshot(stream, a, size=SIZE):
    """Recover the initial ID order, equal mass and canonical momentum budget."""
    reader = csv.reader(stream)
    require(next(reader, None) == NATIVE.split(","), "wrong native columns")
    ids, mass = [], None
    components = [[], [], []]
    for row in reader:
        require(len(row) == 11, "wrong particle row width")
        identity = int(row[0])
        values = tuple(map(float, row[1:]))
        m, x, y, z, vx, vy, vz, *q = values
        if mass is None:
            mass = m
        require(m == mass and m > 0 and all(map(math.isfinite, values))
                and 0 <= identity < 2**64 and (not ids or identity > ids[-1])
                and all(0 <= p < 100 for p in (x, y, z)), "invalid particle")
        require([vx, vy, vz] == [p/a for p in q], "wrong peculiar velocity")
        ids.append(identity)
        for sums, p in zip(components, q):
            sums.append(m*p)
    require(len(ids) == size and size > 0, "particle count")
    return (ids, mass), tuple(map(math.fsum, components)), math.fsum(
        math.hypot(*p) for p in zip(*components))


def check_config(text, key):
    side, cap, eta = CASES[key]
    rows = [s.split("=", 1) for s in text.splitlines()]
    config = dict(rows)
    require(len(rows) == len(config)
            and config.pop("model") == "flat-lambda-cdm-gaussian-split-tsc-v1"
            and config.pop("timestep") == "gaussian-split-adaptive-block-v1", "force or timestep")
    require({k: float(v) for k, v in config.items()} ==
            dict(softening_comoving=0.01, box_length=100., mesh_side=side, particles=SIZE,
                 omega_m=0.308, hubble_today=100., g=43.0187083681447, max_log_step=cap,
                 acceleration_step_eta=eta, maximum_bin=12), "wrong simulation constants")


def audit(folder, key, early):
    _, cap, _ = CASES[key]
    epochs = (START, *(EARLY if early else EPOCHS))
    counts = (0, *expected_counts(cap, early))
    check_config((folder / "configuration.txt").read_text(), key)
    with (folder / "block_timesteps.csv").open(newline="") as stream:
        clock = audit_clock(stream, cap, early)
    with (folder / "snapshots.csv").open(newline="") as stream:
        reader = csv.reader(stream)
        require(next(reader) == ["snapshot", "scale_factor", "redshift", "step"], "index columns")
        index = list(reader)
    require(len(index) == len(epochs), "missing or extra output")
    errors = []
    for i, (row, a, n) in enumerate(zip(index, epochs, counts)):
        require(len(row) == 4 and int(row[0]) == i and float(row[1]) == a
                and abs(float(row[2]) - (1/a-1)) < 1e-12 and int(row[3]) == n, "wrong index")
        path = folder / f"particles-{i:04}.csv"
        if not i:
            require(digest(path) == INITIAL, "changed native initial conditions")
        with path.open(newline="") as stream:
            roster, momentum, norm = snapshot(stream, a)
        if not i:
            initial, total, scale = roster, momentum, norm
            require(scale > 0 and math.isfinite(scale), "bad momentum scale")
        require(roster == initial, "particle IDs or masses changed")
        errors.append(math.dist(momentum, total)/scale)
        require(errors[-1] < 1e-10, "net canonical momentum drift")
    return dict(clock=clock, momentum_error=errors, epochs=epochs, steps=counts)


def run(key, early):
    require(digest(Path("initial.csv")) == SOURCE and digest(Path("solver")) == SOLVER,
            "wrong matched input or build")
    epochs = EARLY if early else EPOCHS
    with Path("epochs").open("x") as stream:
        stream.writelines(f"{a}\n" for a in epochs)
    args = arguments(key)
    subprocess.run(args, check=True, timeout=900 if early else 23*3600)
    folder, packet = Path("native"), Path("trajectory.tar.gz")
    report = audit(folder, key, early)
    files = ["configuration.txt", "block_timesteps.csv", "snapshots.csv",
             *(f"particles-{i:04}.csv" for i in range(len(epochs)+1))]
    require(set(p.name for p in folder.iterdir()) == set(files), "unexpected output files")
    with tarfile.open(packet, "x:gz", compresslevel=2) as archive:
        for name in files:
            archive.add(folder / name, arcname=name)
    print(json.dumps(dict(case=key, early=early, command=args, initial=SOURCE, binary=SOLVER,
                          packet=digest(packet), files={k: digest(folder/k) for k in files}, **report),
                     sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("--early", action="store_true")
    args = parser.parse_args()
    run(args.case, args.early)
