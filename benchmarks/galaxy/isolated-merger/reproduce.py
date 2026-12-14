"""Reproduce the two-rank isolated encounter or check and render existing frames."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REFERENCE = ROOT / "tests/reference/isolated_merger/40499f827a"
MANIFEST = ROOT / "apps/openmhd-mpi/Cargo.toml"
FRAME_BYTES = 16 + (27 + 40000 * 6 + 20000) * 8 + 32


def require(ok, message):
    if not ok:
        raise ValueError(message)


def reference():
    first, follow = [json.loads((REFERENCE / name).read_bytes())["frame_sha256"]
                     for name in ("review.json", "continuation.json")]
    require(len(first) == 386 and len(follow) == 116 and first[-1] == follow[0],
            "inconsistent reference digests")
    return first + follow[1:]


def verify(folder, start, end, hashes):
    names = [f"frame-{step:06}.bin" for step in range(start, end + 1, 10)]
    require(sorted(p.name for p in folder.glob("frame-*.bin")) == names,
            f"{folder} needs exactly {len(names)} frames, steps {start} through {end} every 10")
    for step, name in zip(range(start, end + 1, 10), names):
        path = folder / name
        raw = path.read_bytes()
        require(len(raw) == FRAME_BYTES and struct.unpack_from("<QQd", raw) == (step, 2, step * 2.0),
                f"{path} has the wrong length, step, galaxy count or time")
        digest = hashlib.sha256(raw[:-32]).digest()
        require(digest == raw[-32:], f"{path} is corrupt")
        require(digest.hex() == hashes[step // 10],
                f"{path} is internally consistent but differs from the published run. "
                "Check the build, floating-point environment and MPI layout.")
    print(f"Verified {len(names)} frames in {folder}", flush=True)


def build(out):
    target = out / "target"
    for action in ("test", "build"):
        subprocess.run(["cargo", action, "--release", "--locked", "--manifest-path", MANIFEST,
                        "--target-dir", target, "--example", "isolated-merger"], check=True, cwd=ROOT)
    return target / "release/examples/isolated-merger"


def evolve(out, binary, workers, slurm, end, parent=None):
    out.mkdir()
    launch = (["srun", "--exact", "--mpi=pmix_v4", "--cpu-bind=cores", "--kill-on-bad-exit=1",
               "--ntasks=2", f"--cpus-per-task={workers}"] if slurm else ["mpiexec", "-n", "2"])
    args = [str(binary), str(workers), "2", str(end), "2", "10", "0.4"]
    if parent is not None:
        args += ["--follow-remnant", str(parent)]
    log = out / "solver.log"
    print(f"Starting two ranks with {workers} worker(s) each. Log at {log}", flush=True)
    env = dict(os.environ, RAYON_NUM_THREADS=str(workers), OMP_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    with log.open("x") as stream:
        subprocess.run(launch + args, cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT,
                       check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="new directory for this replay")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--smoke", action="store_true", help="20 steps and a restart at step 10")
    mode.add_argument("--frames", type=Path, nargs=2, metavar=("PRIMARY", "CONTINUATION"),
                      help="verify two existing directories instead of running the example")
    parser.add_argument("--binary", type=Path, help="already built release example")
    parser.add_argument("--workers", type=int, default=1, help="Rayon workers per rank")
    parser.add_argument("--slurm", action="store_true", help="inside a two-task Newton allocation")
    parser.add_argument("--render", action="store_true", help="render the verified 501 snapshots")
    args = parser.parse_args()
    if args.workers < 1 or (args.smoke and args.render):
        parser.error("use positive worker counts and render only the full trajectory")
    if args.frames and (args.slurm or args.binary):
        parser.error("--frames reads existing data and needs no MPI launcher or binary")
    if args.slurm and not os.getenv("SLURM_JOB_ID"):
        parser.error("--slurm requires a Slurm allocation")
    hashes = reference()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    if args.frames:
        primary, follow = [p.resolve(strict=True) for p in args.frames]
        verify(primary, 0, 3850, hashes)
    else:
        binary = args.binary.resolve(strict=True) if args.binary else build(out)
        primary, follow = out / "primary", out / "continuation"
        end = 20 if args.smoke else 3850
        evolve(primary, binary, args.workers, args.slurm, 20 if args.smoke else 6000)
        verify(primary, 0, end, hashes)
        # Reproduce the final ten steps from the preceding output before continuing.
        again = out / "restart"
        evolve(again, binary, args.workers, args.slurm, end, primary / f"frame-{end - 10:06}.bin")
        verify(again, end - 10, end, hashes)
        for path in again.glob("frame-*.bin"):
            require(path.read_bytes() == (primary / path.name).read_bytes(), "restart mismatch")
        if args.smoke:
            print("Opening and restart matched the reference through 40 Myr.")
            return
        evolve(follow, binary, args.workers, args.slurm, 5000, primary / "frame-003850.bin")
    verify(follow, 3850, 5000, hashes)
    seam = "frame-003850.bin"
    require((primary / seam).read_bytes() == (follow / seam).read_bytes(), "restart seam differs")
    print("501 unique outputs matched the published digests through 10 Gyr.", flush=True)
    if args.render:
        subprocess.run([sys.executable, "-B", HERE / "render.py", primary, out / "media",
                        "--continuation", follow], check=True)


if __name__ == "__main__":
    main()
