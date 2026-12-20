"""Check synchronized 3D CIC evolution against cosmology-box inside an allocation.

Run the serial executable once per reference, then launch MPI with one
worker per rank. A timeout, launcher error or partial rejected snapshot
fails the comparison. The output directory must be new.
"""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import random
import shlex
import signal
import struct
import subprocess


LENGTH, OMEGA, H0, G = 50.0, 0.3, 1.0, 1.0
EPOCHS = (0.25, 0.2734375, 0.2890625, 0.3125)
MAX_LOG_STEP = 0.03
INPUT = "id,mass,x,y,z,vx,vy,vz"
SNAPSHOT = INPUT + ",qx,qy,qz"
INDEX = "snapshot,scale_factor,redshift,step"
REJECTED = "cosmology-box-mpi rejected: "
PARTICLE = struct.Struct(">Q10d")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def fixture(count):
    # Split the exact binary64 numerator into unequal integral shares.
    # Every partial sum is representable with the original denominator.
    mass = 3 * OMEGA * H0**2 / (8 * math.pi * G) * LENGTH**3
    units, denominator = mass.as_integer_ratio()
    weights = range(count, 2 * count)
    total = sum(weights)
    shares = [units * w // total for w in weights]
    shares[-1] += units - sum(shares)
    draws = random.Random(20261221)
    particles = []
    for i, share in enumerate(shares):
        # Noncontiguous IDs above i64::MAX catch lossy numeric conversions.
        identity = 10**19 + 37 * i
        x = [LENGTH * draws.random() for _ in range(3)]
        v = [2 * draws.random() - 1 for _ in range(3)]
        if i == 0:
            x[0], v[0] = LENGTH / 32768, -8.0  # cross the periodic seam
        if i == 1:
            v[2] = -0.0  # include the sign bit in snapshot comparisons
        particles.append((identity, share / denominator, *x, *v))
    require(sum(p[1] for p in particles) == mass, "fixture mass")
    return particles


def write_input(path, particles, fault=None, ranks=1):
    rows = [[str(i), *(f"{v:+.17e}" for v in values)] for i, *values in particles]
    # The reader assigns a row by its starting byte after the header.
    # Keep every row the same length even when damaging one field.
    width = len(",".join(rows[0])) + 1
    cut = len(rows) * width * (ranks - 1) // ranks
    first = (cut + width - 1) // width
    require(first < len(rows) - 1, "need two rows on the last rank")
    if fault == "malformed":
        rows[-1][2] = "x" + rows[-1][2][1:]
    elif fault == "duplicate":
        rows[-1][0] = rows[-2][0]
    elif fault == "boundary":
        require(first > 0, "missing rank boundary")
        rows[first][0] = rows[first - 1][0]
    elif fault == "unordered":
        rows[-2][0], rows[-1][0] = rows[-1][0], rows[-2][0]
    else:
        require(fault is None, "unknown fault")
    lines = [",".join(row) + "\n" for row in rows]
    require(all(len(line) == width for line in lines), "changed input partition")
    path.write_bytes((INPUT + "\n" + "".join(lines)).encode("ascii"))


def read_rows(path, columns, count):
    with path.open(encoding="ascii", newline="") as stream:
        rows = list(csv.reader(stream, strict=True))
    header = columns.split(",")
    require(len(rows) == count + 1 and rows[0] == header
            and all(len(row) == len(header) for row in rows), f"invalid CSV shape in {path}")
    return rows[1:]


def state(path, epoch, initial):
    rows = read_rows(path, SNAPSHOT, len(initial))
    result = []
    for row, source in zip(rows, initial):
        identity, values = int(row[0]), tuple(map(float, row[1:]))
        require(identity == source[0] and values[0] == source[1], f"ID or mass in {path}")
        require(all(map(math.isfinite, values)) and all(0 <= x < LENGTH for x in values[1:4]),
                f"nonfinite state or unwrapped position in {path}")
        velocity, momentum = values[4:7], values[7:]
        require(struct.pack(">3d", *velocity) == struct.pack(">3d", *(q / epoch for q in momentum)),
                f"velocity and momentum differ in {path}")
        result.append(PARTICLE.pack(identity, *values))
    return b"".join(result)


def history(folder, epochs, initial):
    index = read_rows(folder / "snapshots.csv", INDEX, len(epochs))
    files = [folder / f"particles-{i:04}.csv" for i in range(len(epochs))]
    require(set(folder.glob("particles-*.csv")) == set(files), f"snapshot inventory in {folder}")
    series = []
    steps = 0
    for i, (row, epoch, path) in enumerate(zip(index, epochs, files)):
        if i:
            steps += math.ceil(math.log(epoch / epochs[i - 1]) / MAX_LOG_STEP)
        observed = struct.pack(">dd", float(row[1]), float(row[2]))
        require(int(row[0]) == i and int(row[3]) == steps
                and observed == struct.pack(">dd", epoch, 1 / epoch - 1),
                f"epoch or step mismatch at {folder.name} snapshot {i}")
        series.append(state(path, epoch, initial))
    return series


def reference(folder, initial):
    series = history(folder, EPOCHS, initial)
    expected = b"".join(PARTICLE.pack(*p, *(EPOCHS[0] * v for v in p[5:])) for p in initial)
    require(series[0] == expected, "serial initial state differs from the fixture")
    start = list(PARTICLE.iter_unpack(series[0]))
    end = list(PARTICLE.iter_unpack(series[-1]))
    for k in (2, 3, 4, 8, 9, 10):
        require(any(a[k] != b[k] for a, b in zip(start, end)),
                f"serial position or canonical momentum component {k} did not evolve")
    require(end[0][2] > LENGTH / 2, "missing periodic seam crossing")
    return series


def launch(args, name, ranks, source, epochs, mesh, reject=False):
    target = args.out / name
    outputs = args.out / f"{name}.epochs"
    outputs.write_text("".join(f"{a:.17e}\n" for a in epochs[1:]), encoding="ascii")
    cmd = [*args.launcher, "-n", str(ranks), args.mpi] if ranks else [args.serial]
    cmd += ["--threads", "1", source, str(LENGTH), str(mesh), str(OMEGA), str(H0),
            str(G), str(epochs[0]), str(MAX_LOG_STEP), outputs, target]
    env = dict(os.environ, RAYON_NUM_THREADS="1", OMP_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    log = args.out / f"{name}.log"
    with log.open("xb") as stream:
        process = subprocess.Popen(cmd, stdout=stream, stderr=subprocess.STDOUT,
                                   env=env, start_new_session=True)
        try:
            status = process.wait(timeout=args.timeout)
        except subprocess.TimeoutExpired:
            # Include the launcher and its local children in timeout cleanup.
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            raise TimeoutError(f"{name} did not finish in {args.timeout}s") from None
    text = log.read_text(errors="replace")
    if reject:
        require(status > 0 and text.count(REJECTED) == 1
                and text.split(REJECTED, 1)[1].split("\n", 1)[0].strip(),
                f"{name} did not report collective rejection, see {log}")
        require(not (target / "snapshots.csv").exists() and not any(target.glob("particles-*.csv")),
                f"{name} published a rejected state")
    else:
        require(status == 0 and REJECTED not in text, f"{name} failed, see {log}")
    print(f"finished {name} rank_count={ranks or 1} rejected={reject}", flush=True)
    return target


def check(args):
    ranks = sorted({1, min(2, args.max_ranks), min(4, args.max_ranks)})
    largest = ranks[-1]
    writer = 2 if largest > 2 else 1
    cases = {}

    def compare(name, count, source, mesh, particles, epochs, expected):
        path = launch(args, name, count, source, epochs, mesh)
        snapshots = history(path, epochs, particles)
        for i, (got, want) in enumerate(zip(snapshots, expected)):
            require(got == want, f"binary64 mismatch at {name} snapshot {i}")
        require(len(snapshots) == len(expected), f"snapshot count at {name}")
        cases[name] = [hashlib.sha256(state).hexdigest() for state in snapshots]
        return path

    source = args.out / "initial.csv"
    particles = fixture(29)
    write_input(source, particles)
    serial = launch(args, "serial", 0, source, EPOCHS, 7)
    baseline = reference(serial, particles)
    cases["serial"] = [hashlib.sha256(state).hexdigest() for state in baseline]
    for count in ranks:
        compare(f"mpi-{count}", count, source, 7, particles, EPOCHS, baseline)

    prefix = compare("prefix", writer, source, 7, particles, EPOCHS[:2], baseline[:2])
    restart = prefix / "particles-0001.csv"
    faults = ["malformed", "duplicate", "unordered"]
    if largest > 1:
        faults.append("boundary")
    for fault in faults:
        bad = args.out / f"{fault}.csv"
        write_input(bad, particles, fault, largest)
        launch(args, fault, largest, bad, EPOCHS[:2], 7, reject=True)
    launch(args, "wrong-epoch", largest, restart, (EPOCHS[0], *EPOCHS[2:]), 7, reject=True)
    compare("serial-resume", 0, restart, 7, particles, EPOCHS[1:], baseline[1:])
    compare("mpi-resume", largest, restart, 7, particles, EPOCHS[1:], baseline[1:])
    if largest > 3:
        # One rank owns neither input rows nor FFT planes.
        tiny = fixture(3)
        source = args.out / "tiny.csv"
        write_input(source, tiny)
        oracle = reference(launch(args, "serial-tiny", 0, source, EPOCHS, 3), tiny)
        cases["serial-tiny"] = [hashlib.sha256(state).hexdigest() for state in oracle]
        compare("mpi-tiny", largest, source, 3, tiny, EPOCHS, oracle)
    return dict(ranks=ranks, resume=[writer, largest], rejected=faults + ["wrong-epoch"],
                length=LENGTH, omega_m=OMEGA, h0=H0, gravity=G,
                epochs=EPOCHS, max_log_step=MAX_LOG_STEP, state_sha256=cases,
                binaries=dict(serial=digest(args.serial), mpi=digest(args.mpi)),
                harness=digest(Path(__file__)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", type=Path, required=True)
    parser.add_argument("--mpi", type=Path, required=True)
    parser.add_argument("--launcher", required=True, help="command and options before -n RANKS")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--max-ranks", type=int, default=4, help="use at most four ranks")
    parser.add_argument("--timeout", type=float, default=90, help="seconds per launch")
    args = parser.parse_args()
    args.launcher = shlex.split(args.launcher)
    if not args.launcher or args.max_ranks < 1 or not 0 < args.timeout < math.inf:
        parser.error("provide a launcher and positive rank and timeout limits")
    args.serial = args.serial.resolve(strict=True)
    args.mpi = args.mpi.resolve(strict=True)
    args.out = args.out.resolve()
    args.out.mkdir(parents=True)
    result = check(args)
    (args.out / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print("All requested synchronized CIC comparisons passed.", flush=True)


if __name__ == "__main__":
    main()
