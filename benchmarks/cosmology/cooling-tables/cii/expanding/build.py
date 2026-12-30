"""REANA-only release from the preserved atomic-line build and a source overlay."""
from hashlib import sha256
import json
import lzma
from pathlib import Path
import subprocess as sp
import sys
import tempfile

from compile_linux import remote, need, vendor

BASE = "0ea06ee2455bd71c5daedd65e4d65f8aac2868b883de21a35512995d6533a02f"
PATHS = {"crates/galaxy-sim/" + p for p in [
    "src/cosmic.rs", "src/cosmic/thermal.rs", "src/cosmic/stars.rs",
    "src/cosmic/stars/stellar_mpi.rs", "tests/cosmic_carbon.rs"]} | {"crates/galaxy-ism/src/lib.rs"}


def build(stem, expected):
    plan = Path("build-input.json")
    need(remote.sha(plan) == BASE, "source plan mismatch")
    data = json.loads(plan.read_bytes())
    for name, digest in data["drivers"].items():
        need(remote.sha(Path(name)) == digest, name)
    for name, entry in data["archives"].items():
        need(remote.sha(Path(name)) == entry["sha256"], name)
    inputs = Path(stem + "-source.json")
    need(remote.sha(inputs) == expected, "source overlay mismatch")
    patch = json.loads(inputs.read_bytes())
    need(set(patch["files"]) == PATHS, "overlay inventory")
    report = Path(stem + "-report.json")
    need(not report.exists(), "preserve old results")
    result = dict(plan=expected, base_plan=BASE, base_revision=data["source_revision"],
                  revision=patch["revision"], driver=remote.sha(Path(__file__)),
                  archives={k: v["sha256"] for k, v in data["archives"].items()},
                  nproc=int(sp.check_output(["nproc"])), commands=[], status="preparing")
    for key in ["cpu.max", "memory.max"]:
        result[key] = (Path("/sys/fs/cgroup") / key).read_text().strip()

    def save():
        report.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")

    save()
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="atomic-box-") as work:
        remote.SOURCE = Path(work) / "source"
        remote.RUNTIME = Path(work) / "runtime"
        remote.SOURCE.mkdir()
        remote.extract("source.tar", remote.SOURCE)
        for name, content in patch["files"].items():
            file = remote.SOURCE / name
            before = remote.sha(file) if file.exists() else None
            need(before == patch["base"][name], "base mismatch " + name)
            file.write_text(content)
        result["toolchain"] = remote.install_rust()
        result["crates"] = vendor(remote.SOURCE / "Cargo.lock")
        threads = min(result["nproc"], 4)
        profile = {"CARGO_PROFILE_RELEASE_LTO": "off", "CARGO_PROFILE_RELEASE_CODEGEN_UNITS": "16",
                   "CARGO_PROFILE_RELEASE_STRIP": "symbols"}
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
                tail = (out.stdout + out.stderr).decode(errors="replace")[-4500:]
                result.update(status="failed", diagnostic=tail)
                save()
                print(tail)
                sys.exit(out.returncode)
            return out.stdout

        if patch["format"]:
            run("cargo", "fmt", "-p", "galaxy-sim", "-p", "galaxy-ism")
            formatted = {name: (remote.SOURCE / name).read_text() for name in PATHS}
            output = Path(stem + "-formatted.json")
            output.write_text(json.dumps(formatted, sort_keys=True))
            result["formatted"] = remote.sha(output)
        result["files"] = {name: remote.sha(remote.SOURCE / name) for name in PATHS}
        save()
        run("cargo", "fmt", "--all", "--", "--check")
        flags = ["--locked", "--offline", "-p", "galaxy-sim", "--test", "cosmic_carbon",
                 "--test", "cosmic_cooling"]
        run("cargo", "clippy", *flags, "--", "-D", "warnings")
        if not patch["format"]:
            out = run("cargo", "test", "--release", *flags, "--no-run", "--message-format=json")
            rows = [json.loads(line) for line in out.splitlines() if line.startswith(b"{")]
            result["programs"] = {}
            for name in ("cosmic_carbon", "cosmic_cooling"):
                binary, = [Path(row["executable"]) for row in rows
                           if row.get("executable") and row["profile"]["test"] and row["target"]["name"] == name]
                listing = run(str(binary), "--list", "--format", "terse")
                tests = sorted(line[:-6] for line in listing.decode().splitlines() if line.endswith(": test"))
                need(tests == patch["tests"][name], "test inventory " + name)
                packed = Path(stem + "-" + name + ".xz")
                packed.write_bytes(lzma.compress(binary.read_bytes(), preset=6))
                result["programs"][name] = dict(tests=tests, executable=remote.sha(binary),
                                                 packed=remote.sha(packed), bytes=packed.stat().st_size)
        result["status"] = "finished"
        save()
    print("Verified", remote.sha(report), flush=True)


if __name__ == "__main__":
    build(*sys.argv[1:])
