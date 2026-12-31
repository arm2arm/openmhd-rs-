"""REANA-only release build for the cold-plane example and its test executable."""
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from compile_linux import remote, need, unpack, vendor


def main(checksum):
    need(sys.platform == "linux", "run the build on a Linux REANA worker")
    plan = Path("build-input.json")
    need(remote.sha(plan) == checksum, "build plan mismatch")
    spec = json.loads(plan.read_bytes())
    for name, digest in spec["drivers"].items():
        need(remote.sha(Path(name)) == digest, name)
    audit = dict(plan=checksum, revision=spec["source_revision"], commands=[],
                 nproc=int(subprocess.check_output(["nproc"])), status="setup")
    for key in ("cpu.max", "memory.max"):
        path = Path("/sys/fs/cgroup")/key
        if path.is_file():
            audit[key] = path.read_text().strip()

    def save():
        Path("build.json").write_text(json.dumps(audit, indent=2, sort_keys=True)+"\n")

    save()
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="inertia-") as work:
        remote.SOURCE = Path(work)/"source"
        remote.RUNTIME = Path(work)/"runtime"
        unpack(spec, "source.tar", remote.SOURCE)
        unpack(spec, "registry.tar", Path("registry"))
        audit["toolchain"] = remote.install_rust()
        audit["crates"] = vendor(remote.SOURCE/"Cargo.lock")
        profile = dict(CARGO_BUILD_JOBS=str(min(4, audit["nproc"])), CARGO_INCREMENTAL="0",
                       CARGO_NET_OFFLINE="true", CARGO_PROFILE_RELEASE_LTO="off",
                       CARGO_PROFILE_RELEASE_CODEGEN_UNITS="16", MKL_NUM_THREADS="1")
        env = dict(remote.environment(), **profile)
        audit.update(profile=profile, status="compiling")
        save()

        def run(*cmd):
            print(" ".join(cmd), flush=True)
            result = subprocess.run(cmd, cwd=remote.SOURCE, env=env, capture_output=True)
            with Path("build.log").open("ab") as log:
                log.write(result.stderr)
                if result.returncode:
                    log.write(result.stdout)
            audit["commands"].append(dict(argv=cmd, status=result.returncode))
            save()
            if result.returncode:
                print(Path("build.log").read_text()[-2400:])
                raise SystemExit(result.returncode)
            return result.stdout.decode()

        audit["rustc"] = run("rustc", "-Vv")
        folder = Path("crates/cosmology/examples")
        run("rustfmt", "--edition", "2024", str(folder/"plane-work.rs"))
        files = [folder/"plane-work.rs", folder/"plane_work/inertia.rs"]
        for file in files:
            Path(file.name).write_bytes((remote.SOURCE/file).read_bytes())
        audit["files"] = {str(f):remote.sha(remote.SOURCE/f) for f in files}
        run("cargo", "fmt", "--all", "--", "--check")
        args = ["--locked", "--offline", "-p", "cosmology", "--example", "plane-work"]
        run("cargo", "clippy", *args, "--all-features", "--", "-D", "warnings")
        run("cargo", "build", *args, "--release")
        stream = run("cargo", "test", *args, "--release", "--no-run", "--message-format=json")
        tests, = [Path(row["executable"]) for row in map(json.loads, stream.splitlines())
                  if row.get("executable") and row["profile"]["test"]]
        names = run(str(tests), "--list", "--format", "terse")
        audit["tests"] = sorted(row[:-6] for row in names.splitlines() if row.endswith(": test"))
        need(len(audit["tests"]) == 8, "method count")
        audit["programs"] = {}
        for role, exe in (("unit", tests), ("solver", remote.SOURCE/"target/release/examples/plane-work")):
            packed = Path(role+".gz")
            packed.write_bytes(gzip.compress(exe.read_bytes(), compresslevel=3, mtime=0))
            audit["programs"][role] = dict(raw=remote.sha(exe), gzip=remote.sha(packed))
        audit.update(status="finished", log=remote.sha(Path("build.log")))
        save()
    print("Build verified", remote.sha(Path("build.json")), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
