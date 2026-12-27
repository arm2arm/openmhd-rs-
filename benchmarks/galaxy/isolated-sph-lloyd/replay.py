"""Rebuild on Linux, then stage separate REANA workflows. No local evolutions."""
import argparse
import concurrent.futures
import hashlib
import json
import lzma
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess as sp
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
RECORD = json.loads((HERE/"provenance.json").read_text())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(dest):
    if sys.platform != "linux" or os.uname().machine != "x86_64":
        sys.exit("Build in a Linux x86_64 checkout or provide --binaries")
    src = dest/"source"
    src.mkdir()
    archive = sp.check_output([
        "git", "archive", "--format=tar.gz", RECORD["revision"],
        "Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "apps", "crates"], cwd=REPO)
    if sha(archive) != RECORD["source_tgz_sha256"]:
        print("Re-export of the pinned commit differs from the original compressed archive.",
              sha(archive), file=sys.stderr)
    sp.run(["tar", "xzf", "-"], input=archive, cwd=src, check=True)
    env = dict(os.environ, CARGO_PROFILE_RELEASE_LTO="off",
               CARGO_PROFILE_RELEASE_CODEGEN_UNITS="16", CARGO_BUILD_JOBS="8")
    target = ["--locked", "--offline", "-p", "galaxy-sim", "--example", "isolated-disk"]
    sp.run(["cargo", "fmt", "--all", "--", "--check"], cwd=src, check=True, env=env)
    sp.run(["cargo", "clippy", "--all-features", *target, "--", "-D", "warnings"],
           cwd=src, check=True, env=env)
    for name, args in [("isolated-disk", ["build"]), ("isolated-disk-tests", ["test", "--no-run"])]:
        output = sp.check_output(["cargo", *args, *target, "--release", "--message-format", "json"],
                                 cwd=src, env=env, text=True)
        executable, = [e["executable"] for e in map(json.loads, output.splitlines())
                       if e.get("executable") and e["target"]["name"] == "isolated-disk"]
        shutil.copyfile(executable, dest/name)
    return dest


def launch(folder, name, job, binary, image, prepare_only):
    folder.mkdir(parents=True)
    inputs = {"solver": sha(binary)}
    assert binary.startswith(b"\x7fELF")
    (folder/"solver.part000").write_bytes(lzma.compress(binary, preset=2))
    snapshots = job["args"][-1] == "snapshots"
    commands = [
        "set -eu", "cat solver.part* | xz -dc > solver",
        f"echo '{inputs['solver']}  solver' | sha256sum -c -", "chmod +x solver",
        f"export RAYON_NUM_THREADS={job['threads']} OMP_NUM_THREADS=1 RUST_TEST_THREADS=1 "
        "OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1",
        "(date -u; uname -m; nproc; cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max "
        "2>/dev/null || true; sha256sum solver) > receipt",
        "rc=0", shlex.join(job["args"])+" > progress 2>&1 || rc=$?",
    ]
    outputs = ["progress", "receipt"]
    if snapshots:
        commands.append("if test -f snapshots; then sha256sum snapshots >>receipt; fi")
        outputs.append("snapshots")
    commands += ["date -u >> receipt", 'echo "status $rc" >>receipt',
                 "sha256sum progress >>receipt", "tail -3 progress", 'exit "$rc"']
    script = ("\n".join(commands)+"\n").encode()
    if inputs == job["inputs"]:
        assert sha(script) == job["command_sha256"]
    (folder/"execute.sh").write_bytes(script)
    step = dict(name="control", environment=image, compute_backend="kubernetes",
                kubernetes_memory_limit=job["memory"], kubernetes_cpu_request=str(job["cpu"]),
                kubernetes_cpu_limit=str(job["cpu"]), commands=["bash execute.sh"])
    spec = dict(version="0.9.0", inputs=dict(files=["solver.part000", "execute.sh"]),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=outputs))
    (folder/"reana.yaml").write_text(json.dumps(spec))
    (folder/"workflow").write_text(name+"\n")
    if prepare_only:
        return

    def client(*args):
        return sp.check_output(["reana-client", *args], cwd=folder, text=True, timeout=600)

    client("run", "-w", name, "-o", "CACHE=off")
    for _ in range(120):
        status = json.loads(client("status", "-w", name+".1", "--json"))[0]["status"]
        if status in ("finished", "failed", "stopped"):
            break
        time.sleep(10)
    if status != "finished":
        raise RuntimeError(f"Inspect {name}.1 ({status})")
    out = folder/"out"
    out.mkdir()
    client("download", "-w", name+".1", "-o", str(out), *outputs)
    receipt = (out/"receipt").read_text().splitlines()
    assert "status 0" in receipt and inputs["solver"]+"  solver" in receipt
    actual = dict(name=name+".1", args=job["args"], inputs=inputs, command_sha256=sha(script))
    for file in set(outputs)-{"receipt"}:
        h = sha((out/file).read_bytes())
        assert h+"  "+file in receipt
        actual[("output" if file == "progress" else file)+"_sha256"] = h
    if not snapshots:
        assert "test result: ok. 1 passed; 0 failed" in (out/"progress").read_text()
    (folder/"verified.json").write_text(json.dumps(actual, indent=2)+"\n")
    print(name, "verified", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--binaries", type=Path, help="directory with both checked Linux binaries")
    parser.add_argument("--prepare-only", action="store_true", help="write recipes without submitting")
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True)
    binaries = args.binaries or build(root)
    image = re.search("IMAGE = '([^']+)'", (REPO/"scripts/reana_cases.py").read_text())[1]
    prefix = "disk-"+uuid.uuid4().hex[:12]
    for phase in ("test", "preview", "main"):
        binary = (binaries/("isolated-disk-tests" if phase == "test" else "isolated-disk")).read_bytes()
        jobs = RECORD["workflows"][phase]
        if args.binaries and sha(binary) != next(iter(jobs.values()))["inputs"]["solver"]:
            sys.exit("Supplied binary differs from the archived build")
        with concurrent.futures.ThreadPoolExecutor(len(jobs)) as pool:
            futures = []
            for key, job in jobs.items():
                assert image.endswith("@sha256:"+job["image_sha256"])
                name = f"{prefix}-{phase}-{key.replace('_','-')}"
                futures.append(pool.submit(launch, root/phase/key, name, job, binary, image,
                                           args.prepare_only))
            for future in futures:
                future.result()
        if phase == "main" and not args.prepare_only:
            for case in ("sph", "lloyd"):
                short = (root/"preview"/case/"out/snapshots").read_bytes()
                assert (root/"main"/case/"out/snapshots").read_bytes().startswith(short)


if __name__ == "__main__":
    main()
