"""Resume a driver time stop in a fresh REANA directory, preserving each segment."""
from csv import DictReader
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
from struct import unpack_from
import subprocess as sp
import sys
import time


def require(value, label):
    if not value:
        raise ValueError(label)


def sha(raw):
    return sha256(raw).hexdigest()


def encoded(data):
    return (json.dumps(data, sort_keys=True, indent=2, allow_nan=False)+"\n").encode()


def copy_inputs(previous, identity):
    config = (previous/"plan.json").read_bytes()
    require(sha(config) == identity and not (previous/"result.json").exists(), "original unfinished run")
    plan = json.loads(config)
    require(plan["revision"] == "854d6ffe27fcbd0396327680b526f232f0494408"
            and plan["case"] in ("direct", "gridfine", "zero") and plan["ranks"] in (8, 16)
            and plan["magnetic_seed"] == 1.e-14, "registered solver and settings")
    Path("plan.json").write_bytes(config)
    inputs = dict(plan["inputs"], solver=plan["binary"]["raw"], **{"parent.bin": plan["parent.bin"]["sha256"]})
    for name, digest in inputs.items():
        require(Path(name).name == name and sha((previous/name).read_bytes()) == digest, name)
        shutil.copyfile(previous/name, name)
    Path("solver").chmod(0o700)
    return plan


def rank_check(raw, ranks, stopped):
    text = raw.decode()
    peers = re.findall(rf"^SOURCE rank=(\d+) size={ranks} pid=(\d+)", text, re.M)
    require(sorted(int(r) for r, _ in peers) == list(range(ranks)) and
            len({pid for _, pid in peers}) == ranks, "MPI process inventory")
    expected = "STOPPED" if stopped else "COMPLETE"
    unexpected = "COMPLETE" if stopped else "STOPPED"
    require(text.count(expected) == ranks and unexpected not in text, "segment state")


def prefix(previous, plan, workflow, original_digest):
    import volume
    history = previous/"segments.json"
    segments = json.loads(history.read_bytes()) if history.exists() else []
    raw = (previous/"progress").read_bytes()
    require(sha(raw) == original_digest, "saved progress identity")
    pos = 0
    for entry in segments:
        end = pos+entry["bytes"]
        require(sha(raw[pos:end]) == entry["digest"], "previous segment")
        pos = end
    last = raw[pos:]
    rank_check(last, plan["ranks"], True)
    folder = previous/"box"
    state = (folder/"restart.bin").read_bytes()
    require(sha256(state[:2016]).digest() == state[2016:2048] and state[:8] == b"C3part04",
            "timed header")
    tag = volume.identity(plan["case"], folder)
    start = 40+len(tag)
    a, = unpack_from("<d", state, start+240)
    steps, = unpack_from("<Q", state, start+336)
    with (folder/"sources.tsv").open() as stream:
        rows = list(DictReader(stream, delimiter="\t"))
    require(.2 < a < .205 and steps == len(rows) == raw.count(b"particle-blocks step=")
            and float(rows[-1]["a"]) == a, "same accepted boundary")
    require(last.count(f"after {steps} steps".encode()) == plan["ranks"], "stop step")
    segments.append(dict(workflow=workflow, digest=sha(last), bytes=len(last), checkpoint=sha(state),
                         steps=steps, a=a, reason="driver time allowance"))
    Path("segments.json").write_bytes(encoded(segments))
    # Keep the completed segments unchanged even on a failed collective restart.
    shutil.copytree(folder, "box")
    require(sha(Path("box/restart.bin").read_bytes()) == sha(state), "copied restart")
    return segments, raw


def repeat_lost_log(previous, plan, workflow, original_digest, args, env):
    """The launcher timed out before it flushed stdout. Replay only to the saved boundary."""
    import volume
    require(not (previous/"progress").exists(), "no saved progress to reuse")
    folder = previous/"box"
    state = (folder/"restart.bin").read_bytes()
    require(sha256(state[:2016]).digest() == state[2016:2048] and state[:8] == b"C3part04",
            "timed header")
    start = 40+len(volume.identity(plan["case"], folder))
    a, = unpack_from("<d", state, start+240)
    steps, = unpack_from("<Q", state, start+336)
    source = (folder/"sources.tsv").read_bytes()
    require(sha(source) == original_digest, "original source digest")
    with (folder/"sources.tsv").open() as stream:
        rows = list(DictReader(stream, delimiter="\t"))
    require(.2 < a < .205 and steps == len(rows) and float(rows[-1]["a"]) == a,
            "original source boundary")
    # Keep the original state. Only its missing clock and profile transcript
    # will come from the independent replay below.
    shutil.copytree(folder, "box")
    require(sha(Path("box/restart.bin").read_bytes()) == sha(state), "copied restart")

    audit = args.copy()
    i = audit.index("parent.bin")
    require(audit[i+1:i+4] == ["0.205", "0.75", "box"], "run command")
    audit[i+1:i+4] = [repr(a), "1.5", "prefix-check"]
    print("Recovering profile up to", steps, a, sha(state), flush=True)
    begun = time.monotonic()
    proc = sp.run(audit, stdout=sp.PIPE, stderr=sp.STDOUT, env=env, timeout=6000)
    seconds = time.monotonic()-begun
    raw = proc.stdout
    Path("prefix.log").write_bytes(raw)
    require(proc.returncode == 0, "diagnostic prefix exit")
    rank_check(raw, plan["ranks"], False)
    require(raw.count(b"particle-blocks step=") == steps, "diagnostic prefix length")
    check = Path("prefix-check")
    require((check/"restart.bin").read_bytes() == state, "diagnostic prefix checkpoint differs")
    for name in ("sources.tsv", "holes.tsv", "winds.tsv"):
        require((check/name).read_bytes() == (folder/name).read_bytes(), "changed "+name)
    births = lambda path: {p.name: sha(p.read_bytes()) for p in path.glob("births-rank-*.tsv")}
    require(births(check) == births(folder), "changed stellar records")
    segments = [dict(workflow=workflow, digest=sha(raw), bytes=len(raw), checkpoint=sha(state),
                     steps=steps, a=a, reason="launcher timeout before progress write",
                     replay=dict(args=audit, seconds=seconds, sources=sha(source),
                                 checkpoint=sha((check/"restart.bin").read_bytes())))]
    Path("segments.json").write_bytes(encoded(segments))
    print("Verified original checkpoint and source histories", steps, flush=True)
    return segments, raw


def main(source, identity, previous, workflow, original_digest):
    require(sha(Path(__file__).read_bytes()) == source, "continuation script")
    root = Path(previous)
    plan = copy_inputs(root, identity)
    import volume
    import mpi_runtime
    case = plan["case"]
    n = plan["ranks"]
    env = dict(os.environ, RAYON_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", RUST_TEST_THREADS="1", UCX_TLS="self,sysv,tcp")
    env.pop("OPENMHD_FG20_FILE", None)
    runtime = Path("runtime").resolve()
    env = mpi_runtime.environment(runtime, env, wheels=plan["wheels"])
    env["LD_LIBRARY_PATH"] = str(runtime/"lib/mpich")+":"+env["LD_LIBRARY_PATH"]
    args = ["mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(n),
            "./solver", "--mpi-profile-single-pass", *volume.command(case),
            "--magnetic-seed", str(plan["magnetic_seed"])]
    if (root/"progress").exists():
        segments, prior = prefix(root, plan, workflow, original_digest)
    else:
        segments, prior = repeat_lost_log(root, plan, workflow, original_digest, args, env)
    start = time.monotonic()
    proc = sp.run(args, stdout=sp.PIPE, stderr=sp.STDOUT, env=env, timeout=3600)
    duration = time.monotonic()-start
    raw = prior+proc.stdout
    Path("progress").write_bytes(raw)
    print(proc.stdout.decode(errors="replace")[-1200:])
    require(proc.returncode == 0, "continuation exit")
    rank_check(proc.stdout, n, b"STOPPED" in proc.stdout)
    require(b"STOPPED" not in proc.stdout, "another time stop")
    v = volume.inspect(plan, Path("box"), raw.decode())
    require(v["steps"] == v["adaptive_updates"] > segments[-1]["steps"], "complete joined history")
    record = dict(plan=plan, plan_sha256=identity, passed=True, progress=sha(raw), volume=v,
                  continuation=source, segments=segments,
                  commands=[dict(args=args, status=proc.returncode, rejection=None, seconds=duration)])
    data = encoded(record)
    Path("result.json").write_bytes(data)
    print("Verified", sha(data), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
