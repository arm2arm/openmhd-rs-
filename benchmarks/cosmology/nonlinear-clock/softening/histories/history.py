"""One fixed-criterion softening comparison on the original matched 64³ box."""
import argparse
import csv
from itertools import groupby
import json
import math
from pathlib import Path
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
if (HERE.parents[1]/"adaptive_run.py").is_file():
    sys.path.insert(0, str(HERE.parents[1]))
import adaptive_run as base

require = base.require
LATE = "01031636248e545b2330f3f7577eba82bfafeb94d5177d6a84e64066587cad5c"
TIMES = {"early": (base.START, *base.EARLY), "late": (1., 1.0048), "full": (base.START, *base.EPOCHS)}
LIMITS = {"early": 900, "late": 3600, "full": 23*3600}
EPS = {"eps005": .005, "eps020": .02}
CLOCKS = ("coarse", "fine", "local", "joint")
CASES = {f"{tag}-{key}": (eps, base.CASES[key][1], base.CASES[key][2]*(.01/eps))
         for tag, eps in EPS.items() for key in CLOCKS}


def schedule(stage, key):
    cap = CASES[key][1]
    epochs = TIMES[stage]
    stops = base.expected_counts(cap, stage == "early")
    if stage == "late":
        stops = (2 if cap == .0025 else 4,)
    return epochs, (0, *stops)


def arguments(stage, key):
    eps, cap, eta = CASES[key]
    start = TIMES[stage][0]
    return ["./solver", "--threads", "8", "--gaussian-split-tsc", str(eps),
            "--block-step", str(eta), "12", "initial.csv", "100", "512",
            "0.308", "100", "43.0187083681447", str(start), str(cap), "epochs", "native"]


def check_config(text, key):
    eps, cap, eta = CASES[key]
    fields = [line.split("=", 1) for line in text.splitlines()]
    conf = dict(fields)
    require(len(fields) == len(conf) and conf.pop("model", None) == "flat-lambda-cdm-gaussian-split-tsc-v1"
            and conf.pop("timestep", None) == "gaussian-split-adaptive-block-v1", "model or duplicate key")
    require({k: float(v) for k, v in conf.items()} ==
            dict(softening_comoving=eps, box_length=100., mesh_side=512, particles=base.SIZE,
                 omega_m=.308, hubble_today=100., g=43.0187083681447, max_log_step=cap,
                 acceleration_step_eta=eta, maximum_bin=12), "wrong clock or force")


def late_clock(stream, cap, size=base.SIZE):
    """The late packet starts at a = 1, unlike the high-redshift reader."""
    previous, end = TIMES["late"]
    rows = csv.DictReader(stream)
    require(rows.fieldnames == base.CLOCK.split(","), "clock columns")
    history = []
    for step, (index, group) in enumerate(groupby(rows, lambda r: int(r["step"])), 1):
        block = list(group)
        current = float(block[0]["scale_end"])
        require(step == index and previous < current <= end and
                abs(math.log(current/previous)-min(cap, math.log(end/previous))) < 1e-14,
                "unexpected late step")
        counts = [int(r["particles"]) for r in block]
        kicks = [int(r["pair_kicks"]) for r in block]
        require(1 < len(block) <= 13 and min(counts+kicks) >= 0 and sum(counts) == size
                and counts[-1] > 0 and sum(n > 0 for n in counts) > 1, "late clock not mixed")
        pm = 2 if step == 1 else 1
        require(all(None not in row and int(row["bin"]) == i
                    and int(row["mesh_evaluations"]) == pm and float(row["scale_start"]) == previous
                    and float(row["scale_end"]) == current and int(row["finest_intervals"]) ==
                    2**(len(block)-1) for i, row in enumerate(block)), "inconsistent bins or PM work")
        history.append(dict(start=previous, end=current, particles=counts, pair_kicks=kicks, mesh=pm))
        previous = current
    require(previous == end and len(history) == (2 if cap == .0025 else 4), "late endpoint")
    return dict(steps=len(history), mixed_steps=len(history), history=history,
                highest_bin=max(len(x["particles"])-1 for x in history),
                total_pair_kicks=sum(sum(x["pair_kicks"]) for x in history))


def files(stage):
    return ["configuration.txt", "block_timesteps.csv", "snapshots.csv",
            *(f"particles-{i:04}.csv" for i in range(len(TIMES[stage])))]


def audit(folder, stage, key):
    epochs, counts = schedule(stage, key)
    cap = CASES[key][1]
    check_config((folder/"configuration.txt").read_text(), key)
    with (folder/"block_timesteps.csv").open(newline="") as stream:
        clock = late_clock(stream, cap) if stage == "late" else base.audit_clock(stream, cap, stage == "early")
    with (folder/"snapshots.csv").open(newline="") as stream:
        header, *index = csv.reader(stream)
    require(header == ["snapshot", "scale_factor", "redshift", "step"]
            and len(index) == len(epochs), "snapshot inventory")
    errors = []
    for i, (row, a, n) in enumerate(zip(index, epochs, counts)):
        require(len(row) == 4 and int(row[0]) == i and float(row[1]) == a
                and abs(float(row[2])-(1/a-1)) < 1e-12 and int(row[3]) == n, "wrong synchronization")
        path = folder/f"particles-{i:04}.csv"
        if not i:
            require(base.digest(path) == (LATE if stage == "late" else base.INITIAL), "changed initial state")
        with path.open(newline="") as stream:
            roster, momentum, norm = base.snapshot(stream, a)
        if not i:
            initial, total, scale = roster, momentum, norm
            require(scale > 0 and math.isfinite(scale), "momentum scale")
        require(initial == roster, "IDs or masses changed")
        errors.append(math.dist(momentum, total)/scale)
        require(errors[-1] < 1e-10, "net momentum drift")
    return dict(clock=clock, momentum_error=errors, epochs=epochs, steps=counts)


def run(stage, key):
    source = LATE if stage == "late" else base.SOURCE
    require(base.digest(Path("initial.csv")) == source and base.digest(Path("solver")) == base.SOLVER,
            "wrong initial state or binary")
    with Path("epochs").open("x") as stream:
        stream.writelines(f"{a}\n" for a in TIMES[stage][1:])
    args = arguments(stage, key)
    subprocess.run(args, check=True, timeout=LIMITS[stage])
    folder, packet = Path("native"), Path("trajectory.tar.gz")
    report = audit(folder, stage, key)
    names = files(stage)
    require({p.name for p in folder.iterdir()} == set(names), "extra or missing native files")
    with tarfile.open(packet, "x:gz", compresslevel=2) as archive:
        for name in names:
            archive.add(folder/name, arcname=name)
    print(json.dumps(dict(case=key, stage=stage, binary=base.SOLVER, initial=source, command=args,
                          packet=base.digest(packet), files={k: base.digest(folder/k) for k in names},
                          **report), sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=TIMES)
    parser.add_argument("case", choices=CASES)
    opts = parser.parse_args()
    run(opts.stage, opts.case)
