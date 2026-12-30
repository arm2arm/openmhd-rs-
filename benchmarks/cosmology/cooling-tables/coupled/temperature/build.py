"""Compile the direct reader as a temporary example in the Linux REANA worker."""

import gzip
import json
from pathlib import Path
import platform
import shutil
import subprocess as sp
import sys
import tempfile

from compile_linux import remote, need, unpack, vendor
from locked_dependencies import sha


def main(checksum):
    raw = Path("plan.json").read_bytes()
    need(sha(raw) == checksum, "changed plan")
    plan = json.loads(raw)
    for name, digest in plan["drivers"].items():
        need(remote.sha(Path(name)) == digest, name)
    need(platform.system() == "Linux" and platform.machine() == "x86_64", "Linux x86_64 only")
    report = dict(plan=checksum, revision=plan["revision"], overlay=plan["overlay"], commands=[],
                  nproc=int(sp.check_output(["nproc"])), status="preparing")
    for key in ["cpu.max", "memory.max"]:
        report[key] = (Path("/sys/fs/cgroup") / key).read_text().strip()

    def save():
        Path("build.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")

    save()
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="gas-temperature-") as work:
        remote.SOURCE = Path(work) / "source"
        remote.RUNTIME = Path(work) / "runtime"
        unpack(plan, "source.tar", remote.SOURCE)
        unpack(plan, "registry.tar", Path("registry"))
        example = remote.SOURCE / "crates/galaxy-ism/examples/temperature.rs"
        example.parent.mkdir(exist_ok=True)
        need(not example.exists(), "example name already in use")
        shutil.copyfile("temperature.rs", example)
        report["toolchain"] = remote.install_rust()
        report["crates"] = vendor(remote.SOURCE / "Cargo.lock")
        threads = min(4, report["nproc"])
        profile = {"CARGO_PROFILE_RELEASE_LTO": "off", "CARGO_PROFILE_RELEASE_CODEGEN_UNITS": "16"}
        env = dict(remote.environment(), CARGO_BUILD_JOBS=str(threads), CARGO_INCREMENTAL="0",
                   CARGO_NET_OFFLINE="true", MKL_NUM_THREADS="1", **profile)
        report.update(status="compiling", threads=threads, profile=profile,
                      rustc=sp.check_output(["rustc", "-Vv"], text=True, env=env))
        save()

        def run(*cmd):
            print("Running", *cmd, flush=True)
            out = sp.run(cmd, env=env, cwd=remote.SOURCE, capture_output=True)
            report["commands"].append(dict(argv=cmd, status=out.returncode,
                                           stdout=sha(out.stdout), stderr=sha(out.stderr)))
            save()
            if out.returncode:
                report.update(status="failed", diagnostic=(out.stdout + out.stderr).decode()[-3000:])
                save()
                sys.exit(report["diagnostic"])
            return out.stdout

        run("rustfmt", "--edition", "2024", str(example))
        shutil.copyfile(example, "formatted.rs")
        report["source"] = remote.sha(example)
        run("cargo", "fmt", "-p", "galaxy-ism", "--", "--check")
        flags = ["--locked", "--offline", "-p", "galaxy-ism", "--example", "temperature"]
        run("cargo", "clippy", *flags, "--", "-D", "warnings")
        run("cargo", "build", "--release", *flags)
        binary = remote.SOURCE / "target/release/examples/temperature"
        linked = run("ldd", str(binary))
        need(b"not found" not in linked, "dynamic linking failed")
        executable = binary.read_bytes()
        archive = gzip.compress(executable, compresslevel=6, mtime=0)
        need(gzip.decompress(archive) == executable, "compressed artifact mismatch")
        Path("temperature.gz").write_bytes(archive)
        report.update(executable=sha(executable), compressed=sha(archive), size=len(executable),
                      compressed_size=len(archive), status="finished")
        save()
    print("Verified", remote.sha(Path("build.json")), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
