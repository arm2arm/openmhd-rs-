"""Release and measure one 32^3 dark-matter linear-mode pilot on REANA."""
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tarfile
import time


ROOT = Path(__file__).resolve().parent
REVISION = "61d6e7080db5aff1fd8373ef60336262a16c42dd"
OUTPUTS = ["pilot.json", "snapshots.tar.gz", "native.stdout", "native.stderr"]


def require(condition, label):
    if not condition:
        raise ValueError(label)


def pin(data):
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def growth(a, omega):
    """Evaluate the flat-matter-plus-Lambda growing-mode integral."""
    def expansion(value):
        return math.sqrt(omega / value**3 + 1 - omega)

    def integrand(t):
        if t == 0:
            return 0.0
        x = a * t * t
        return 2 * a * t / (x * expansion(x))**3

    count = 2048
    quadrature = (integrand(1.0) + math.fsum(
        (4 if i % 2 else 2) * integrand(i / count) for i in range(1, count))) / (3 * count)
    e = expansion(a)
    matter = (omega / a**3) / e**2
    rate = -1.5 * matter + 1 / (a * a * e**3 * quadrature)
    return e * quadrature, rate, e


def write_initial(case):
    n, omega, first = (case[k] for k in ("side", "omega_m", "initial_scale_factor"))
    length = case["box_length"]
    hubble, gravity = case["h0"], case["G"]
    total_mass = 3 * omega * hubble**2 * length**3 / (8 * math.pi * gravity)
    initial_d, initial_f, e = growth(first, omega)
    k = math.tau / length
    mass = total_mass / n**3
    by_x = []
    for i in range(n):
        x = length * (i + 0.5) / n
        move = -case["density_amplitude"] * math.sin(k * x) / k
        by_x.append((x + move, first * hubble * e * initial_f * move))
    with Path("initial.csv").open("x", newline="") as stream:
        rows = csv.writer(stream)
        rows.writerow(("id", "mass", "x", "y", "z", "vx", "vy", "vz"))
        for i, (x, velocity) in enumerate(by_x):
            for j in range(n):
                for k_at in range(n):
                    rows.writerow((i * n**2 + j * n + k_at, mass, x, length * (j + 0.5) / n,
                                   length * (k_at + 0.5) / n, velocity, 0, 0))
    return initial_d, total_mass


def read_modes(path, case):
    n, length = case["side"], case["box_length"]
    wave_number = math.tau / length
    weighted_cosine, weighted_sine, masses = [], [], []
    with path.open(newline="") as stream:
        for expected, row in enumerate(csv.DictReader(stream)):
            require(int(row["id"]) == expected, "canonical persistent IDs")
            position = [float(row[axis]) for axis in ("x", "y", "z")]
            require(all(0 <= value < length for value in position)
                    and all(math.isfinite(float(value)) for value in row.values()),
                    "finite periodic snapshot")
            m = float(row["mass"])
            require(m > 0, "positive particle mass")
            masses.append(m)
            weighted_cosine.append(m * math.cos(wave_number * position[0]))
            weighted_sine.append(m * math.sin(wave_number * position[0]))
    require(len(masses) == n**3, "all requested particles in the snapshot")
    total = math.fsum(masses)
    return 2 * math.fsum(weighted_cosine) / total, 2 * math.fsum(weighted_sine) / total, total


def run():
    case = json.loads(Path("case.json").read_bytes())
    code = Path(__file__).read_bytes()
    exe = Path("program").resolve()
    binary = gzip.decompress(Path("program.gz").read_bytes())
    require(pin(binary)["sha256"] == case["binary_sha256"]
            and pin(code)["sha256"] == case["script_sha256"], "pinned source and program")
    exe.write_bytes(binary)
    exe.chmod(0o755)
    first_growth, mass = write_initial(case)
    epochs = case["output_scale_factors"]
    Path("epochs.txt").write_text("".join(f"{a}\n" for a in epochs))
    cmd = [str(exe), "--threads", str(case["threads"]), "initial.csv",
           *[str(case[k]) for k in ("box_length", "side", "omega_m", "h0", "G",
                                    "initial_scale_factor", "max_log_step")], "epochs.txt", "snapshots"]
    begin = time.monotonic()
    with Path("native.stdout").open("xb") as stdout, Path("native.stderr").open("xb") as stderr:
        child = subprocess.run(cmd, stdout=stdout, stderr=stderr, timeout=case["native_timeout"])
    duration = time.monotonic() - begin
    rows = []
    passed = False
    archive_members = [Path("initial.csv"), Path("epochs.txt")]
    if child.returncode == 0:
        snapshot_dir = Path("snapshots")
        archive_members.extend(sorted(snapshot_dir.glob("*.csv")))
        archive_members.append(snapshot_dir / "configuration.txt")
        with (snapshot_dir / "snapshots.csv").open(newline="") as stream:
            index = list(csv.DictReader(stream))
        require([float(row["scale_factor"]) for row in index] == [case["initial_scale_factor"], *epochs],
                "exact requested scale factor output")
        initial_mode, _, _ = read_modes(snapshot_dir / "particles-0000.csv", case)
        require(abs(initial_mode / case["density_amplitude"] - 1) < 1e-5, "intended initial density mode")
        for entry in index:
            a = float(entry["scale_factor"])
            number = int(entry["snapshot"])
            delta, orthogonal, total_mass = read_modes(snapshot_dir / f"particles-{number:04}.csv", case)
            expected = initial_mode * growth(a, case["omega_m"])[0] / first_growth
            rows.append(dict(scale_factor=a, step=int(entry["step"]), mode=delta,
                             expected=expected, relative_growth_error=abs(delta / expected - 1),
                             sine_over_initial_mode=abs(orthogonal / initial_mode),
                             relative_mass_error=abs(total_mass / mass - 1)))
        passed = all(row["relative_growth_error"] <= case["growth_limit"]
                     and row["sine_over_initial_mode"] <= case["phase_limit"]
                     and row["relative_mass_error"] <= case["mass_limit"] for row in rows)
    manifest = {}
    with Path("snapshots.tar.gz").open("xb") as out:
        with gzip.GzipFile(fileobj=out, mode="wb", mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w") as archive:
                for path in archive_members:
                    archive.add(path, recursive=False)
                    manifest[str(path)] = pin(path.read_bytes())
    report = dict(case=case, rows=rows, returncode=child.returncode, seconds=duration,
                  snapshot_files=manifest, archive=pin(Path("snapshots.tar.gz").read_bytes()),
                  passed=passed, matched_gadget_reference=False)
    Path("pilot.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


def release():
    from launch_f02 import pinned, read, write_once
    from run_c02_wave_calibration import stage
    from run_quadratic_tetrahedra_probe import acquire
    from toolchain import encode
    from run_c1_reana import TESTS
    import fcntl

    parent = ROOT / ("build-" + REVISION[:10])
    build = read(parent / "verified.json")
    controls = read(parent / "controls/summary.json")
    require(controls["passed"] is True and not controls["unresolved"]
            and controls["build"] == build["workflow"]["uuid"]
            and controls["source"] == build["build"]["source"] == REVISION
            and set(controls["results"]) == set(TESTS), "all separate C1 controls passed")
    for label, recorded in controls["results"].items():
        require(recorded["passed"] is True
                and recorded == read(parent / "controls" / label / "verified.json"), "original control " + label)
    name = "outputs/cosmology/cosmology-box.gz"
    compressed = pinned(parent / "state/outputs" / name, build["workflow"]["outputs"][name])
    binary = build["build"]["programs"]["cosmology-box"]["sha256"]
    require(pin(gzip.decompress(compressed))["sha256"] == binary, "same compiled driver")
    code = Path(__file__).read_bytes()
    case = dict(source=REVISION, build=controls["build"], binary_sha256=binary,
                controls_sha256=pin((parent / "controls/summary.json").read_bytes())["sha256"],
                script_sha256=pin(code)["sha256"], side=32, box_length=1.0,
                omega_m=0.3, h0=1.0, G=1.0, initial_scale_factor=0.2, density_amplitude=1e-5,
                max_log_step=0.02, output_scale_factors=[0.35, 0.6],
                growth_limit=0.01, phase_limit=1e-5, mass_limit=1e-12, threads=4, native_timeout=240)
    directory = ROOT / ("linear-box-" + REVISION[:10])
    directory.mkdir(exist_ok=True)
    with (directory / "supervisor.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        args = stage(directory, "openmhd-c1-linear-box32-" + REVISION[:10],
                     {"case.json": encode(case), "program.gz": compressed, "run_c1_linear_box.py": code},
                     "python3 -B run_c1_linear_box.py run", OUTPUTS, 4, "2Gi", 360)
        print("C1 linear box released after nine controls", args[0] + ".1", flush=True)
        witness = acquire(args)
        out = args[3] / "outputs"
        report = json.loads(pinned(out / "pilot.json", witness["outputs"]["pilot.json"]))
        pinned(out / "native.stdout", witness["outputs"]["native.stdout"])
        pinned(out / "native.stderr", witness["outputs"]["native.stderr"])
        packed = out / "snapshots.tar.gz"
        require(witness["outputs"]["snapshots.tar.gz"] == report["archive"], "original snapshot manifest")
        pinned(packed, report["archive"])
        with tarfile.open(packed) as archive:
            members = archive.getmembers()
            require(len(members) == len(report["snapshot_files"])
                    and all(member.isfile() for member in members)
                    and {member.name: pin(archive.extractfile(member).read()) for member in members}
                    == report["snapshot_files"], "actual complete snapshot archive")
        require(report["case"] == case, "same released case")
        write_once(directory / "verified.json", encode(dict(workflow=witness, report=report)))
        print("C1 pilot", witness["uuid"], report["passed"], report["rows"], flush=True)
        return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(run() if sys.argv[1:] == ["run"] else release())
