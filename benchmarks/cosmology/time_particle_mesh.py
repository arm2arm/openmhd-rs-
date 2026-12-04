"""Time matching periodic particle-mesh evolutions within one allocation."""

import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import time


START, END, STEP_CAP, STEPS = 1 / 64, 0.0162, 0.01, 4
ORDER = ("original", "parallel", "parallel", "original", "original", "parallel")
OUTPUTS = ("configuration.txt", "snapshots.csv", "particles-0000.csv", "particles-0001.csv")


def pin(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def run_case(root, case):
    require(case["mesh"] in (128, 256) and case["threads"] == 4, "registered mesh and team")
    require(set(case["binaries"]) == {"original", "parallel"}
            and set(case["inputs"]) == {"initial.json", "particles.csv.gz", "original.gz", "parallel.gz"},
            "exact matched timing inputs")
    for name, identity in case["inputs"].items():
        require(pin((root / name).read_bytes()) == identity, "different input " + name)
    init = json.loads((root / "initial.json").read_bytes())["import"]
    header = init["header"]
    particles = gzip.decompress((root / "particles.csv.gz").read_bytes())
    require(pin(particles) == init["output"] == case["particle_csv"]
            and header["scale_factor"] == START and header["box_length"] == 50.,
            "same verified initial conditions")
    (root / "initial.csv").write_bytes(particles)
    (root / "epochs.txt").write_text(f"{END:.17g}\n", encoding="ascii")
    for profile, identity in case["binaries"].items():
        source = gzip.decompress((root / (profile + ".gz")).read_bytes())
        require(pin(source) == identity, "different compiled binary " + profile)
        path = root / profile
        path.write_bytes(source)
        path.chmod(0o755)
    runs = []
    reference = None
    with Path("native.log").open("xb") as log:
        for i, profile in enumerate(ORDER):
            output = f"step-{i}"
            argv = ["./" + profile, "--threads", str(case["threads"]), "initial.csv",
                    str(header["box_length"]), str(case["mesh"]),
                    *(str(header[key]) for key in ("omega_m", "hubble_today", "gravitational_constant")),
                    str(START), str(STEP_CAP), "epochs.txt", output]
            started = time.monotonic_ns()
            child = subprocess.run(argv, cwd=root, stdout=log, stderr=subprocess.STDOUT, timeout=180)
            seconds = (time.monotonic_ns() - started) / 1e9
            require(child.returncode == 0 and seconds > 0., "successful native run " + output)
            science = {name: (root / output / name).read_bytes() for name in OUTPUTS}
            epochs = list(csv.DictReader(science["snapshots.csv"].decode("ascii").splitlines()))
            require([(float(row["scale_factor"]), int(row["step"])) for row in epochs]
                    == [(START, 0), (END, STEPS)], "exact matched four-step horizon")
            require(pin(science["particles-0000.csv"])["sha256"] == case["initial_snapshot"],
                    "same verified initial state in native output")
            if reference is None:
                reference = science
            require(science == reference, "different science output for " + output)
            runs.append(dict(profile=profile, argv=argv, seconds=seconds, steps=STEPS,
                             outputs={name: pin(body) for name, body in science.items()}))
    packed = gzip.compress(reference["particles-0001.csv"], compresslevel=5, mtime=0)
    Path("endpoint.csv.gz").write_bytes(packed)
    for name in ("configuration.txt", "snapshots.csv"):
        Path(name).write_bytes(reference[name])
    medians = {profile: statistics.median(row["seconds"] for row in runs if row["profile"] == profile)
               for profile in case["binaries"]}
    cpu_info = Path("/proc/cpuinfo").read_text()
    cpu = next(line.split(":", 1)[1].strip() for line in cpu_info.splitlines()
               if line.startswith("model name"))
    return dict(schema="openmhd-c1-particle-mesh-timing-v1", case=case, runs=runs,
                exact_science=True, endpoint=pin(packed), medians=medians,
                speedup=medians["original"] / medians["parallel"],
                worker=dict(cpu=cpu, machine=platform.machine(), kernel=platform.release(),
                            visible_cpus=len(os.sched_getaffinity(0))))


def main():
    root = Path("original").resolve()
    case = json.loads((root / "case.json").read_bytes())
    try:
        report = run_case(root, case)
    except Exception as error:
        report = dict(case=case, exact_science=False, error_type=type(error).__name__, detail=str(error))
    with Path("timing.json").open("x", encoding="utf-8") as out:
        json.dump(report, out, indent=2, allow_nan=False)
        out.write("\n")
    return int(not report["exact_science"])


if __name__ == "__main__":
    raise SystemExit(main())
