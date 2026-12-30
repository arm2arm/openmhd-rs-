"""Linux/Open MPI capture for PLAN.md. No scheduler submission or resource discovery."""
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import socket
import subprocess
import sys
import time

BASE = "a0bf966983b82d04b23be664dd34d7952eaf9d73"
FLAGS = "-C target-cpu=x86-64-v3"
LAYOUTS = [(16, p) for p in (1, 2, 3)] + [(n, p) for n in (64, 128) for p in (16, 32)]
THREADS = dict.fromkeys(("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"), "1")
SCRIPT = Path(__file__).resolve()


def inputs(n):
    return f"standing {n} jitter sampled reuse 128 3 1 {2 if n == 16 else 11}"


def order(n):
    return ["AB"] if n == 16 else ["AB", "BA", "AB", "BA"]


def launcher(n, p):
    layout = [f"ppr:{p}:node:pe=3", "--mca", "pml", "ob1", "--mca", "btl", "vader,self"]
    if n != 16:
        layout = ["ppr:4:node:pe=12", "--mca", "pml", "ucx",
                  "-x", "UCX_TLS=self,sysv,rc_v", "-x", "UCX_RNDV_THRESH=inf"]
    return ["mpirun", "-np", str(p), "--map-by", *layout, "--bind-to", "core"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def version(*cmd):
    return subprocess.check_output(cmd, text=True).strip()


def save(path, data):
    with path.open("x") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)


def build(root, role, revision):
    """Build from exported, pinned sources. Keep each binary for verification."""
    if role not in ("A", "B"):
        raise ValueError("unknown build role")
    dest = root / role
    dest.mkdir(parents=True)
    source = dest / "src"
    source.mkdir()
    commit = version("git", "rev-parse", "--verify", revision + "^{commit}")
    if (commit == BASE) != (role == "A"):
        raise ValueError("wrong source revision")
    archive = dest / "source.tar"
    subprocess.run(["git", "archive", "-o", archive, commit, "apps", "crates",
                    "Cargo.lock", "Cargo.toml", "rust-toolchain.toml"], check=True)
    subprocess.run(["tar", "-xf", archive, "-C", source], check=True)
    features = "large-geometry-budget" + (",wave-profile" if role == "B" else "")
    target = dest / "target"
    env = dict(os.environ, RUSTFLAGS=FLAGS, CARGO_TARGET_DIR=str(target))
    for key in ("CARGO_ENCODED_RUSTFLAGS", "CARGO_PROFILE_RELEASE_LTO",
                "CARGO_PROFILE_RELEASE_CODEGEN_UNITS", "CARGO_PROFILE_RELEASE_OPT_LEVEL"):
        env.pop(key, None)
    cmd = ["cargo", "build", "--release", "--locked", "--manifest-path",
           "apps/openmhd-mpi/Cargo.toml", "--example", "moving-wave-mpi", "--features", features]
    subprocess.run(cmd, check=True, cwd=source, env=env)
    binary = dest / "moving-wave-mpi"
    shutil.copy2(target / "release/examples/moving-wave-mpi", binary)
    save(dest / "build.json", dict(revision=commit, binary=sha(binary.read_bytes()),
         flags=FLAGS, features=features, rustc=version("rustc", "-Vv"),
         mpi=version("mpirun", "--version"), command=cmd))


def rank(binary, *args):
    """Open one stdout per rank so ordinary multi-print STATE rows stay intact."""
    r = int(os.environ["OMPI_COMM_WORLD_RANK"])
    cpus = sorted(os.sched_getaffinity(0))
    model = next(s.split(":", 1)[1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
                 if s.startswith("model name"))
    topo = Path("/sys/devices/system/cpu")
    cores = {}
    for cpu in topo.glob("cpu[0-9]*"):
        k = int(cpu.name[3:])
        if (cpu / "online").exists() and (cpu / "online").read_text().strip() == "0":
            continue
        cores[k] = [int((cpu / "topology" / f).read_text()) for f in ("physical_package_id", "core_id")]
    with Path(f"{r}.log").open("xb") as log:
        subprocess.run([binary, *args], stdout=log, check=True)
    rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * 1024
    save(Path(f"{r}.json"), dict(rank=r, host=socket.gethostname(), model=model, cpus=cpus,
         physical=[cores[i] for i in cpus], online=list(cores.values()), rss=rss,
         threads={k: os.environ[k] for k in THREADS}, log=sha(Path(f"{r}.log").read_bytes())))


def capture(root, n, p):
    if (n, p) not in LAYOUTS:
        raise ValueError("unregistered layout")
    if n != 16:
        # Keep the cheap gate independent of the later layout directories.
        from reduce import reduce
        revision = json.loads((root / "B/build.json").read_text())["revision"]
        reduce(root, revision, parity=True)
    for number, pair in enumerate(order(n)):
        for role in pair:
            dest = root / f"{n}-{p}" / str(number) / role
            dest.mkdir(parents=True)
            binary = root / role / "moving-wave-mpi"
            build_id = sha(binary.read_bytes())
            cmd = launcher(n, p)
            env = dict(os.environ, **THREADS)
            env.pop("OPENMHD_WAVE_PROFILE", None)
            if role == "B":
                env["OPENMHD_WAVE_PROFILE"] = "1"
            args = [sys.executable, SCRIPT, "rank", binary, *inputs(n).split(), "state.bin"]
            start = time.monotonic_ns()
            subprocess.run(cmd + args, cwd=dest, env=env, check=True)
            stop = time.monotonic_ns()
            save(dest / "run.json", dict(role=role, repeat=number, ranks=p, n=n,
                 start=start, stop=stop, launcher=cmd, threads=THREADS, binary=build_id,
                 mpi=version("mpirun", "--version"), input=sha(inputs(n).encode())))


if __name__ == "__main__":
    if sys.argv[1] == "rank":
        rank(*sys.argv[2:])
    elif sys.argv[1] == "build":
        build(Path(sys.argv[2]).resolve(), *sys.argv[3:])
    elif sys.argv[1] == "capture":
        capture(Path(sys.argv[2]).resolve(), *map(int, sys.argv[3:]))
    else:
        sys.exit("build ROOT A|B SHA or capture ROOT N RANKS")
