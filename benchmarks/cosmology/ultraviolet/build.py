"""Build the UV examples and test program on a REANA Linux worker."""
import difflib
import gzip
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time

from compile_linux import remote, need, unpack, vendor, WHEELS, mpi_runtime
from locked_dependencies import sha

# The ID integration fixture imports the driver, including its options test.
IDENTITY_TESTS = {
    "clock_flags_do_not_request_labels",
    "driver::options::tests::wind_flags_are_required_together_and_preserve_positional_arguments",
    "invalid_label_count_preserves_carried_field",
    "prepare_before_scheduled_sort",
    "reject_bad_mapping",
    "reject_incompatible_modes",
    "three_ranks_match_serial",
    "two_serial_permutations",
}


def main(checksum, tmp):
    raw = Path("build-input.json").read_bytes()
    need(sha(raw) == checksum and sys.platform == "linux", "plan or platform")
    plan = json.loads(raw)
    for path, digest in plan["drivers"].items():
        need(remote.sha(Path(path)) == digest, path)
    remote.SOURCE = tmp/"source"
    remote.RUNTIME = tmp/"runtime"
    record = dict(plan=checksum, revision=plan["source_revision"], commands=[],
                  mpi=plan["mpi"], cpu=plan["cpu"], memory=plan["memory"],
                  status="preparing")

    def save():
        Path("build.json").write_text(json.dumps(record, indent=2, sort_keys=True)+"\n")

    save()
    unpack(plan, "source.tar", remote.SOURCE)
    if "delta" in plan:
        need(remote.sha(Path("changes.tar")) == plan["delta"]["sha256"], "source changes")
        remote.extract("changes.tar", remote.SOURCE)
        record["delta"] = plan["delta"]
    unpack(plan, "registry.tar", Path("registry"))
    record["rust"] = remote.install_rust()
    root = remote.SOURCE/"apps/openmhd-mpi" if plan["mpi"] else remote.SOURCE
    record["crates"] = vendor(root/"Cargo.lock")
    profile = dict(CARGO_PROFILE_RELEASE_LTO="off", CARGO_PROFILE_RELEASE_CODEGEN_UNITS="16")
    env = dict(remote.environment(), CARGO_BUILD_JOBS=str(plan["cpu"]), CARGO_INCREMENTAL="0",
               CARGO_NET_OFFLINE="true", MKL_NUM_THREADS="1", **profile)
    if plan["mpi"]:
        env = mpi_runtime.environment(remote.RUNTIME/"mpi", env, build=True, wheels=WHEELS)
        record["wheels"] = WHEELS
    if plan.get("identity"):
        env.update(CARGO_PROFILE_DEV_DEBUG="0", CARGO_PROFILE_TEST_DEBUG="0")
    record.update(profile=profile, status="building", rustc=sp.check_output(
        ["rustc", "-Vv"], text=True, env=env))
    save()

    def run(label, command, optional=False):
        print(label, *command, flush=True)
        started = time.monotonic()
        path = Path(label+".log")
        with path.open("wb") as file:
            task = sp.run(command, cwd=root, env=env, stdout=file, stderr=sp.STDOUT)
        output = path.read_text(errors="replace")
        record["commands"].append(dict(name=label, argv=command, status=task.returncode,
                                       sha256=remote.sha(path), seconds=time.monotonic()-started,
                                       warnings=sum(s.startswith("warning:") for s in output.splitlines())))
        save()
        if task.returncode and not optional:
            raise SystemExit(output[-3000:])
        return output

    run("fmt", ["cargo", "fmt", "--all", "--", "--check"], optional=True)
    diff = []
    for path in plan["format"]:
        original = (remote.SOURCE/path).read_text()
        formatted = sp.check_output(["rustfmt", "--edition", "2024", "--config",
                                     "skip_children=true", "--emit", "stdout"],
                                    input=original, cwd=root, env=env, text=True)
        diff.extend(difflib.unified_diff(original.splitlines(True), formatted.splitlines(True),
                                        "a/"+path, "b/"+path))
    Path("fmt.diff").write_text("".join(diff))
    record["format_diff"] = remote.sha(Path("fmt.diff"))
    frozen = ["--locked", "--offline"]
    packages = [] if plan["mpi"] else ["-p", "galaxy-ism"]
    if not plan["mpi"] and plan["package"] == "galaxy-sim":
        packages.extend(["-p", "galaxy-sim"])
    if plan.get("identity"):
        packages = ["--workspace"]
    run("clippy", ["cargo", "clippy", *frozen, *packages, "--all-targets", "--all-features"])
    if plan.get("identity"):
        programs = run("workspace", ["cargo", "test", "--workspace", *frozen, "--no-run"])
        record["test_programs"] = sum(row.lstrip().startswith("Executable ")
                                      for row in programs.splitlines())
        need(record["test_programs"] > 0, "test compilation")
    package = [] if plan["mpi"] else ["-p", plan["package"]]
    run("solver", ["cargo", "build", "--release", *frozen, *package, "--example", plan["example"]])
    files = {"solver": root/"target/release/examples"/plan["example"]}
    if plan["mpi"]:
        linked = run("linked", ["ldd", str(files["solver"])])
        need("libmpi" in linked and "not found" not in linked, "MPI dynamic linkage")
    else:
        targets = ({"tests": ("onset", 6)} if plan["example"] == "uv-onset" else
                   {"tests": ("cosmic_uv", 5), "cooling": ("cosmic_cooling", 6)})
        if plan.get("identity"):
            targets = {"tests": ("cosmic_ids", len(IDENTITY_TESTS))}
        if plan.get("magnetic"):
            targets.update(blocks=("cosmic_blocks", 6), magnetic=("cosmic_magnetic", 5))
        selection = [arg for test, _ in targets.values() for arg in ("--test", test)]
        output = run("compile", ["cargo", "test", "--release", *frozen, *package,
                                 *selection, "--no-run", "--message-format=json"])
        rows = [json.loads(row) for row in output.splitlines() if row.startswith("{")]
        record["methods"] = {}
        for label, (test, expected) in targets.items():
            binary, = [Path(row["executable"]) for row in rows
                       if row.get("executable") and row["target"]["name"] == test]
            files[label] = binary
            names = sp.check_output([str(binary), "--list", "--format", "terse"],
                                    cwd=root, env=env, text=True)
            selected = sorted(row[:-6] for row in names.splitlines() if row.endswith(": test"))
            if test == "cosmic_ids":
                need(set(selected) == IDENTITY_TESTS, f"unexpected {test} methods: {selected}")
            need(len(selected) == expected, f"unexpected {test} suite: {selected}")
            record["methods"][label] = selected
    for key, path in files.items():
        data = path.read_bytes()
        encoded = gzip.compress(data, compresslevel=3, mtime=0)
        Path(key+".gz").write_bytes(encoded)
        record[key] = dict(raw=sha(data), gz=sha(encoded))
    record.update(status="finished")
    save()
    print("Verified", remote.sha(Path("build.json")), flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="uv-") as work:
        main(sys.argv[1], Path(work))
