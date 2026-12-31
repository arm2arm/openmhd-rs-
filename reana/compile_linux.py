"""REANA build job. Compile on the Linux worker, never execute a test or simulation."""
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
import tomllib

from locked_dependencies import crate_members, REGISTRY, need, sha
import mpi_runtime
import remote

WHEELS = dict(mpi_runtime.WHEELS, mpich=(
    "https://files.pythonhosted.org/packages/37/08/1db028ca5a84ce9413c7ff6d9cf7f55b9b2d9aa2fe7caaa40a8ef20edc15/mpich-5.0.3-py3-none-manylinux_2_28_x86_64.whl",
    "6d92a4fc3783b23b661edb0237da274bf7818287c81cde6a24184113d6278b1c",
))


def unpack(plan, archive, dest):
    entry = plan["archives"][archive]
    with Path(archive).open("xb") as out:
        for part in entry["parts"]:
            with Path(part).open("rb") as src:
                shutil.copyfileobj(src, out)
    need(remote.sha(Path(archive)) == entry["sha256"], "Upload mismatch for " + archive)
    dest.mkdir()
    remote.extract(archive, dest)


def vendor(lock):
    """Expand only locked crate members. All decompression and file hashing run on REANA."""
    vendor_dir = remote.RUNTIME/"vendor"
    vendor_dir.mkdir()
    count = 0
    for dep in tomllib.loads(lock.read_text())["package"]:
        if "source" not in dep:
            continue
        need(dep["source"] == REGISTRY, "Unknown registry")
        key = dep["name"] + "-" + dep["version"]
        raw = Path("registry", key+".crate").read_bytes()
        need(sha(raw) == dep["checksum"], "Registry checksum " + key)
        root = vendor_dir/key
        root.mkdir()
        hashes = {}
        for name, (content, mode) in crate_members(raw, dep["name"], dep["version"]).items():
            path = root/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            path.chmod(mode)
            hashes[name] = sha(content)
        (root/".cargo-checksum.json").write_text(json.dumps(
            dict(package=dep["checksum"], files=hashes), sort_keys=True))
        count += 1
    cargo = remote.RUNTIME/"cargo"
    cargo.mkdir()
    (cargo/"config.toml").write_text('[source.crates-io]\nreplace-with = "locked-inputs"\n'
        '[source.locked-inputs]\ndirectory = '+json.dumps(str(vendor_dir))+'\n[net]\noffline = true\n')
    return count


def build(checksum):
    need(sys.platform == "linux" and platform.machine() == "x86_64", "Linux REANA worker required")
    data = Path("build-input.json").read_bytes()
    need(sha(data) == checksum, "Plan digest")
    plan = json.loads(data)
    for name, digest in plan["drivers"].items():
        need(remote.sha(Path(name)) == digest, "Changed driver " + name)
    report = dict(input_sha256=checksum, revision=plan["source_revision"], platform=platform.platform(),
                  nproc=int(subprocess.check_output(["nproc"])), commands=[], status="preparing")
    for key in ("cpu.max", "memory.max"):
        path = Path("/sys/fs/cgroup")/key
        if path.is_file():
            report[key] = path.read_text().strip()

    def save():
        Path("build.json").write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")

    save()
    unpack(plan, "source.tar", remote.SOURCE)
    unpack(plan, "registry.tar", Path("registry"))
    print("Installing pinned toolchain for", report["revision"], flush=True)
    report["toolchain"] = remote.install_rust()
    root = remote.SOURCE/"apps/openmhd-mpi" if plan["mpi"] else remote.SOURCE
    report["registry_archives"] = vendor(root/"Cargo.lock")
    jobs = min(plan["cpu"], report["nproc"])
    env = dict(remote.environment(), CARGO_BUILD_JOBS=str(jobs), CARGO_INCREMENTAL="0",
               CARGO_NET_OFFLINE="true", MKL_NUM_THREADS="1")
    if plan["mpi"]:
        env = mpi_runtime.environment(remote.RUNTIME/"mpi", env, build=True, wheels=WHEELS)
        report["mpi_wheels"] = WHEELS
    report["rustc"] = subprocess.check_output(["rustc", "-Vv"], text=True, env=env)
    report["jobs"] = jobs
    report["status"] = "building"
    save()

    def run(argv):
        log = Path(f"build-{len(report['commands'])}.log")
        print("Running", *argv, flush=True)
        started = time.monotonic()
        with log.open("xb") as out:
            result = subprocess.run(argv, env=env, cwd=root, stdout=out, stderr=subprocess.STDOUT)
        output = log.read_text(errors="replace")
        report["commands"].append(dict(argv=argv, status=result.returncode, log=log.name,
            sha256=remote.sha(log), seconds=time.monotonic()-started,
            warnings=sum(line.startswith("warning:") for line in output.splitlines())))
        if result.returncode:
            report["status"] = "failed"
            report["tail"] = output[-3000:]
            save()
            raise SystemExit(report["tail"])
        save()
        return output

    run(["cargo", "fmt", "--all", "--", "--check"])
    frozen = ["--locked", "--offline"]
    run(["cargo", "clippy", *frozen, "--all-targets", "--all-features"])
    if plan["example"]:
        package = ["--package", plan["package"]] if plan["package"] else []
        example = plan["example"]
        run(["cargo", "build", *frozen, "--release", *package, "--example", example])
        solver = root/"target/release/examples"/example
        shutil.copyfile(solver, "solver")
        report["solver_sha256"] = remote.sha(Path("solver"))
        if plan["mpi"]:
            linked = run(["ldd", str(solver)])
            need("libmpi" in linked and "not found" not in linked, "MPI dynamic linkage")
    else:
        output = run(["cargo", "test", "--workspace", *frozen, "--no-run"])
        report["test_programs"] = sum(row.lstrip().startswith("Executable ") for row in output.splitlines())
        need(report["test_programs"] > 0, "Workspace produced no test executables")
    report["status"] = "finished"
    save()
    print("Build verified", remote.sha(Path("build.json")), flush=True)


if __name__ == "__main__":
    build(sys.argv[1])
