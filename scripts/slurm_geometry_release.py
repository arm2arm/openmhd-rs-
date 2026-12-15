"""Schedule the ten ignored M01 tests from a committed, portable source snapshot."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import zipfile

CASES = ("rigid_4_cubed_multiple_wraps", "rigid_8_cubed_multiple_wraps") + tuple(
    f"{boundary}_h{steps}" for boundary in ("bounded", "periodic") for steps in (128, 256, 512, 1024)
)
TARGET = "dynamic_tessellation3"
FILES = ("Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "crates", "apps", "docs/galaxy/fixtures")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(name, value):
    with Path(name).open("x") as f:
        json.dump(value, f, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")


def read(name):
    return json.loads(Path(name).read_bytes())


def prepare(destination):
    code = Path(__file__).resolve()
    root = code.parents[1]

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root)

    revision = git("rev-parse", "HEAD").decode().strip()
    require(git("show", revision+":"+code.relative_to(root).as_posix()) == code.read_bytes(),
            "commit the launcher before preparing a run")
    destination.mkdir(parents=True)
    data = git("archive", "--format=zip", revision, "--", *FILES)
    (destination/"source.zip").write_bytes(data)
    shutil.copyfile(code, destination/"release.py")
    os.chdir(destination)
    write("inputs.json", dict(revision=revision, cases=CASES, source=digest("source.zip"),
                              launcher=digest("release.py")))
    print(revision, digest("inputs.json"))


def inputs(pin):
    require(digest("inputs.json") == pin, "changed release manifest")
    data = read("inputs.json")
    require(data["cases"] == list(CASES) and re.fullmatch("[0-9a-f]{40}", data["revision"])
            and data["source"] == digest("source.zip")
            and data["launcher"] == digest("release.py"), "changed release inputs")
    return data


def submit(pin, begin, limit, after):
    inputs(pin)
    require(1 <= limit <= len(CASES) and (after is None or after > 0), "invalid Slurm settings")
    # Reserve once before contacting Slurm. A partial submission keeps its ledger.
    with Path("jobs.jsonl").open("x") as book:
        def queue(stage, cpus, memory, *extra):
            cmd = ["sbatch", "--parsable", "--nodes=1", "--ntasks=1", "--time=00:28:00",
                   "--kill-on-invalid-dep=yes", f"--cpus-per-task={cpus}", f"--mem={memory}G",
                   f"--job-name=m01-{stage}", f"--output={stage}-%A-%a.log", *extra,
                   "--wrap", shlex.join([sys.executable, "-B", "release.py", stage, pin])]
            job = int(subprocess.check_output(cmd, text=True).strip().split(";")[0])
            require(job > 0, "missing Slurm job")
            print(json.dumps(dict(stage=stage, job=job)), file=book, flush=True)
            print(stage, job, flush=True)
            return job

        when = [f"--begin={begin}"]
        if after is not None:
            when.append(f"--dependency=afterok:{after}")
        build = queue("build", 4, 16, *when)
        cases = queue("case", 1, 3, f"--array=0-{len(CASES)-1}%{limit}", f"--dependency=afterok:{build}")
        queue("review", 1, 2, f"--dependency=afterok:{cases}")


def inventory(raw):
    names = [s.removesuffix(": test") for s in raw.splitlines() if s.endswith(": test")]
    require(sorted(names) == sorted(CASES), "changed ignored case list")


def build(pin):
    data = inputs(pin)
    source = Path("source")
    source.mkdir()
    with zipfile.ZipFile("source.zip") as files:
        require(files.comment == data["revision"].encode(), "source revision")
        files.extractall(source)
    env = dict(os.environ, CARGO_BUILD_JOBS="4", CARGO_TARGET_DIR=str(Path("target").resolve()))
    raw = subprocess.check_output(["cargo", "test", "--release", "--locked", "--offline",
                                   "-p", "moving-mesh", "--test", TARGET, "--no-run",
                                   "--message-format=json"], env=env, cwd=source, text=True)
    exe, = [j["executable"] for j in map(json.loads, raw.splitlines())
            if j.get("executable") and j["target"]["name"] == TARGET]
    shutil.copy(exe, "dynamic")
    inventory(subprocess.check_output(["./dynamic", "--ignored", "--list"], text=True))
    write("build.json", dict(inputs=pin, job=int(os.environ["SLURM_JOB_ID"]),
                             rustc=subprocess.check_output(["rustc", "--version"], cwd=source, text=True).strip(),
                             binary=digest("dynamic")))


def binary(pin):
    inputs(pin)
    record = read("build.json")
    require(record["inputs"] == pin and digest("dynamic") == record["binary"], "release executable")
    return record


def passed(name, raw):
    require(raw.count("test result:") == 1
            and "test result: ok. 1 passed; 0 failed; 0 ignored;" in raw
            and [line for line in raw.splitlines() if line.startswith("test ") and " ... " in line]
            == [f"test {name} ... ok"], "wrong release test or result")


def run_case(pin):
    record = binary(pin)
    i = int(os.environ["SLURM_ARRAY_TASK_ID"])
    require(0 <= i < len(CASES), "array index")
    name = CASES[i]
    path = Path(name+".txt")
    with path.open("xb") as out:
        subprocess.run(["./dynamic", "--ignored", "--exact", name, "--test-threads=1", "--color=never"],
                       check=True, stdout=out)
    passed(name, path.read_text())
    write(name+".json", dict(index=i, case=name, array=int(os.environ["SLURM_ARRAY_JOB_ID"]),
                             job=int(os.environ["SLURM_JOB_ID"]), build=record,
                             output=digest(path)))


def review(pin, *, scheduled=False):
    record = binary(pin)
    jobs = [json.loads(s) for s in Path("jobs.jsonl").read_text().splitlines()]
    require([j["stage"] for j in jobs] == ["build", "case", "review"]
            and record["job"] == jobs[0]["job"]
            and len({j["job"] for j in jobs}) == 3, "release job ledger")
    if scheduled:
        require(jobs[2]["job"] == int(os.environ["SLURM_JOB_ID"]), "review job")
    cases = []
    for i, name in enumerate(CASES):
        row = read(name+".json")
        path = Path(name+".txt")
        require(row["index"] == i and row["case"] == name and row["build"] == record
                and row["array"] == jobs[1]["job"] and row["output"] == digest(path), "release case")
        passed(name, path.read_text())
        cases.append({k: row[k] for k in ("case", "job", "output")})
    require(len({c["job"] for c in cases}) == len(CASES) and all(c["job"] > 0 for c in cases),
            "duplicate or invalid case job")
    return dict(inputs=read("inputs.json"), build=record, jobs=jobs, cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="action", required=True)
    modes.add_parser("prepare").add_argument("directory", type=Path)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("pin", help="SHA-256 of inputs.json printed by prepare")
    for name in ("build", "case", "review", "verify"):
        modes.add_parser(name, parents=[common])
    mode = modes.add_parser("submit", parents=[common])
    mode.add_argument("--begin", default="now", help="Slurm start date or relative delay")
    mode.add_argument("--after", type=int, help="Require a successful site preflight job")
    mode.add_argument("--limit", type=int, choices=range(1, len(CASES)+1), default=len(CASES))
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.directory)
        return
    os.chdir(Path(__file__).resolve().parent)
    for key in ("RUST_TEST_THREADS", "RAYON_NUM_THREADS", "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS",
                "MKL_NUM_THREADS"):
        os.environ[key] = "1"
    if args.action == "submit":
        submit(args.pin, args.begin, args.limit, args.after)
    elif args.action == "verify":
        require(read("summary.json") == review(args.pin), "release summary")
    elif args.action == "review":
        write("summary.json", review(args.pin, scheduled=True))
    else:
        {"build": build, "case": run_case}[args.action](args.pin)
    print("COMPLETE", args.action)


if __name__ == "__main__":
    main()
