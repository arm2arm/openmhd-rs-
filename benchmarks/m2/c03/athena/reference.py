"""Build the pinned Cartesian CT reference and record its cycle-zero outputs."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tarfile
import time


REVISION = "209a9258ee158d1965557f1a5c4193101b704dd9"
FIXTURES = {"periodic-blast-v1": "0.02", "periodic-orszag-tang-v1": "1"}
BUILD = "openmhd-c03-athena-build-v1"
RUN = "openmhd-c03-athena-initial-v1"


def pin(data):
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def verified(path, recorded):
    data = path.read_bytes()
    if pin(data) != recorded:
        raise ValueError(f"{path} differs from the frozen source or executable")
    return data


def record(path, value):
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


def invoke(argv, cwd, out, seconds):
    start = time.monotonic()
    try:
        result = subprocess.run(argv, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, timeout=seconds)
        status = dict(returncode=result.returncode, timed_out=False)
    except subprocess.TimeoutExpired:
        status = dict(returncode=None, timed_out=True)
    return dict(argv=argv, seconds=time.monotonic() - start, **status)


def build(inputs, threads):
    provenance = json.loads((inputs / "source.json").read_bytes())
    prefix = "athena-" + REVISION
    package = inputs / "athena.tar.gz"
    verified(package, provenance["archive"])
    if provenance["revision"] != REVISION or provenance["url"] != (
        "https://codeload.github.com/PrincetonUniversity/athena/tar.gz/" + REVISION
    ):
        raise ValueError("unexpected Athena++ source origin")
    parent = Path("build").resolve()
    parent.mkdir()
    with tarfile.open(package, "r:gz") as archive:
        members = archive.getmembers()
        names = {m.name for m in members}
        if len(names) != len(members) or len(members) != provenance["members"] or any(
            (m.name != prefix and not m.name.startswith(prefix + "/"))
            or ".." in PurePosixPath(m.name).parts
            or not (m.isfile() or m.isdir())
            for m in members
        ):
            raise ValueError("unexpected Athena++ archive inventory")
        archive.extractall(parent, members)
    source = parent / prefix
    license_text = verified(source / "LICENSE", provenance["license"])
    if pin(license_text)["sha256"] != "31194975612df51ccb646ed5d43d3eeb5f7996e8a1725b409fb3e34f93059d32":
        raise ValueError("upstream license differs from the existing reference pin")
    fixture = (inputs / "c03.cpp").read_bytes()
    with (source / "src/pgen/c03.cpp").open("xb") as file:
        file.write(fixture)
    commands = [
        (["g++", "--version"], 60),
        ([sys.executable, "configure.py", "--prob=c03", "--coord=cartesian", "--eos=adiabatic",
          "-b", "--flux=hlld", "--cxx=g++"], 120),
        (["make", "-j", str(threads)], 1500),
    ]
    results = []
    with Path("build.log").open("xb") as log:
        for argv, timeout in commands:
            result = invoke(argv, source, log, timeout)
            results.append(result)
            if result["returncode"] != 0:
                break
    raw_log = Path("build.log").read_bytes()
    output_log = gzip.compress(raw_log, mtime=0)
    Path("build.log.gz").write_bytes(output_log)
    Path("license.txt").write_bytes(license_text)
    success = len(results) == len(commands) and all(result["returncode"] == 0 for result in results)
    binary = None
    if success:
        plain = (source / "bin/athena").read_bytes()
        compressed = gzip.compress(plain, mtime=0)
        Path("program.gz").write_bytes(compressed)
        binary = dict(program=pin(plain), compressed=pin(compressed))
    record(Path("build.json"), dict(schema=BUILD, upstream=provenance, fixture=pin(fixture),
                                    commands=results, log=pin(output_log), binary=binary))
    if not success:
        raise RuntimeError("Athena++ build returned a nonzero status")


def initial(inputs):
    selected = json.loads((inputs / "case.json").read_bytes())
    name, n = selected["fixture"], selected["n"]
    if name not in FIXTURES or type(n) is not int or n not in (8, 16, 32):
        raise ValueError("expected one registered C03 Cartesian initialization")
    build_receipt = json.loads(verified(inputs / "build.json", selected["build"]))
    if build_receipt["schema"] != BUILD or build_receipt["upstream"]["revision"] != REVISION:
        raise ValueError("unexpected CT reference build")
    binary = build_receipt["binary"]
    program = verified(inputs / "program.gz", binary["compressed"])
    plain = gzip.decompress(program)
    if pin(plain) != binary["program"]:
        raise ValueError("unexpected uncompressed reference executable")
    target = Path("initial").resolve()
    target.mkdir()
    executable = target / "athena"
    executable.write_bytes(plain)
    executable.chmod(0o755)
    cfg = verified(inputs / "athinput.initial", selected["input"])
    (target / "athinput.initial").write_bytes(cfg)
    argv = ["./athena", "-i", "athinput.initial", f"problem/fixture={name}",
            f"time/tlim={FIXTURES[name]}", "time/nlim=0"]
    if n != 8:
        argv.extend(f"mesh/nx{axis}={n}" for axis in (1, 2, 3))
    with Path("run.log").open("xb") as out:
        result = invoke(argv, target, out, 120)
    snapshots = sorted(target.glob("c03.block*.initial.*.tab"))
    if not snapshots or result["returncode"] != 0 or result["timed_out"]:
        raise RuntimeError("CT reference initialization did not produce its table")
    tables = {file.name: file.read_bytes() for file in snapshots}
    table = next(iter(tables.values()))
    if table.splitlines()[0].split()[4:6] != [b"time=0.000000e+00", b"cycle=0"] or any(
        not filename.startswith("c03.block0.") or content != table for filename, content in tables.items()
    ):
        raise ValueError("expected the single-block cycle-zero table")
    report = dict(schema=RUN, case=selected, command=result,
                  tables={filename: pin(data) for filename, data in tables.items()},
                  table=pin(table), log=pin(Path("run.log").read_bytes()))
    if n == 8:
        Path("initial.tab").write_bytes(table)
    else:
        compressed = gzip.compress(table, mtime=0)
        Path("initial.tab.gz").write_bytes(compressed)
        report["compressed_table"] = pin(compressed)
    record(Path("result.json"), report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=("build", "initial"))
    parser.add_argument("inputs", type=Path)
    parser.add_argument("--threads", type=int, default=4, choices=(1, 2, 4))
    args = parser.parse_args()
    if args.task == "build":
        build(args.inputs, args.threads)
    else:
        initial(args.inputs)


if __name__ == "__main__":
    main()
