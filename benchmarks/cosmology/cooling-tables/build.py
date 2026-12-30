"""REANA build step, using the same staged registry as prepare_linux_build.py."""

from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

from compile_linux import remote, need, unpack, vendor


def build(expected):
    plan = Path("build-input.json")
    need(remote.sha(plan) == expected, "source plan mismatch")
    data = json.loads(plan.read_bytes())
    for name, digest in data["drivers"].items():
        need(remote.sha(Path(name)) == digest, name)
    result = dict(plan=expected, revision=data["source_revision"], status="preparing",
                  nproc=int(sp.check_output(["nproc"])), commands=[])
    for key in ["cpu.max", "memory.max"]:
        result[key] = (Path("/sys/fs/cgroup") / key).read_text().strip()

    def save():
        Path("build.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")

    save()
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="gas-cooling-") as work:
        remote.SOURCE = Path(work) / "source"
        remote.RUNTIME = Path(work) / "runtime"
        unpack(data, "source.tar", remote.SOURCE)
        unpack(data, "registry.tar", Path("registry"))
        result["toolchain"] = remote.install_rust()
        result["crates"] = vendor(remote.SOURCE / "Cargo.lock")
        threads = min(result["nproc"], 4)
        profile = {"CARGO_PROFILE_RELEASE_LTO": "off", "CARGO_PROFILE_RELEASE_CODEGEN_UNITS": "16"}
        env = dict(remote.environment(), CARGO_BUILD_JOBS=str(threads), CARGO_INCREMENTAL="0",
                   CARGO_NET_OFFLINE="true", MKL_NUM_THREADS="1", **profile)
        result.update(status="compiling", threads=threads, profile=profile,
                      rustc=sp.check_output(["rustc", "-Vv"], text=True, env=env))
        save()

        def run(*cmd):
            print("Running", *cmd, flush=True)
            out = sp.run(cmd, env=env, cwd=remote.SOURCE, capture_output=True)
            result["commands"].append(dict(argv=cmd, status=out.returncode,
                                           stdout=sha256(out.stdout).hexdigest(),
                                           stderr=sha256(out.stderr).hexdigest()))
            save()
            if out.returncode:
                result.update(status="failed", diagnostic=out.stderr.decode()[-3500:])
                save()
                print(result["diagnostic"])
                sys.exit(out.returncode)
            return out.stdout

        # On the very first editing pass only, return rustfmt output from
        # the worker. The final build requires the exact committed bytes.
        if data.get("format_first"):
            run("cargo", "fmt", "-p", "galaxy-ism")
        hashes = {}
        for name in data["files"]:
            src = remote.SOURCE / name
            hashes[name] = remote.sha(src)
            if data.get("format_first"):
                shutil.copyfile(src, Path(name).name)
        result["files"] = hashes
        if not data.get("format_first"):
            need(data["files"] == hashes, "changed compilation source")
        run("cargo", "fmt", "--all", "--", "--check")
        flags = ["--locked", "--offline", "-p", "galaxy-ism"]
        run("cargo", "clippy", *flags, "--all-targets", "--all-features", "--", "-D", "warnings")
        output = run("cargo", "test", "--release", *flags, "--lib", "--no-run", "--message-format=json")
        rows = [json.loads(line) for line in output.splitlines() if line.startswith(b"{")]
        binary, = [Path(row["executable"]) for row in rows
                   if row.get("executable") and row["profile"]["test"] and row["target"]["name"] == "galaxy_ism"]
        result["executable"] = remote.sha(binary)
        shutil.copyfile(binary, "unit.bin")
        listing = run(str(binary), "cooling_table::", "--list", "--format", "terse")
        tests = sorted(line[:-6] for line in listing.decode().splitlines() if line.endswith(": test"))
        need(tests == data["tests"], "test inventory")
        result.update(tests=tests, status="finished")
        save()
    print("Verified", remote.sha(Path("build.json")), flush=True)


if __name__ == "__main__":
    build(sys.argv[1])
