"""REANA-only release build for the isolated coupled step."""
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
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="node-") as work:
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
        module = Path("crates/cosmology/examples/sheet_force/material/collision.rs")
        source = remote.SOURCE/module
        audit["original_collision"] = remote.sha(source)
        observer = Path("node.rs")
        (remote.SOURCE/"node.rs").write_bytes(observer.read_bytes())
        run("rustfmt", "--edition", "2024", "node.rs")
        formatted = Path("formatted.rs")
        formatted.write_bytes((remote.SOURCE/"node.rs").read_bytes())
        audit["formatted"] = remote.sha(formatted)
        run("rustfmt", "--edition", "2024", "--check", "node.rs")
        with source.open("ab") as file:
            file.write(b"\n"+Path("coupled.rs").read_bytes())
            file.write(b"\n"+formatted.read_bytes())
        audit["instrumented_collision"] = remote.sha(source)
        audit["observer"] = remote.sha(observer)
        run("cargo", "fmt", "--all", "--", "--check")
        args = ["--locked", "--offline", "-p", "cosmology", "--example", "sheet-force"]
        run("cargo", "clippy", *args, "--all-features", "--profile", "test", "--", "-D", "warnings")
        stream = run("cargo", "test", *args, "--release", "--no-run", "--message-format=json")
        tests, = [Path(row["executable"]) for row in map(json.loads, stream.splitlines())
                  if row.get("executable") and row["profile"]["test"]]
        names = run(str(tests), "--list", "--format", "terse")
        audit["tests"] = sorted(row[:-6] for row in names.splitlines()
                                if row.startswith("material::collision::") and row.endswith(": test"))
        need("material::collision::node::one_step" in audit["tests"], "observer")
        packed = Path("unit.gz")
        packed.write_bytes(gzip.compress(tests.read_bytes(), compresslevel=3, mtime=0))
        audit["programs"] = dict(unit=dict(raw=remote.sha(tests), gzip=remote.sha(packed)))
        audit.update(status="finished", log=remote.sha(Path("build.log")))
        save()
    print("Build verified", remote.sha(Path("build.json")), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
