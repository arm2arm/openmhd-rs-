"""Build the pinned Cartesian CT reference and record its endpoint tables."""

import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tarfile
import time


REVISION = "209a9258ee158d1965557f1a5c4193101b704dd9"
FIXTURES = {"periodic-blast-v1": "0.02", "periodic-orszag-tang-v1": "1"}
BUILD = "openmhd-c03-athena-build-v1"
RUN = "openmhd-c03-athena-initial-v1"
EVOLUTION = "openmhd-c03-athena-endpoints-v1"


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


def build(inputs, threads, flux="hlld"):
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
          "-b", f"--flux={flux}", "--cxx=g++"], 120),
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


def prepare_run(inputs, selected, directory):
    build_receipt = json.loads(verified(inputs / "build.json", selected["build"]))
    if build_receipt["schema"] != BUILD or build_receipt["upstream"]["revision"] != REVISION:
        raise ValueError("unexpected CT reference build")
    if "flux" in selected:
        configure = build_receipt["commands"][1]["argv"]
        if [arg for arg in configure if arg.startswith("--flux=")] != [f"--flux={selected['flux']}"]:
            raise ValueError("the executable uses a different CT Riemann solver")
    binary = build_receipt["binary"]
    program = verified(inputs / "program.gz", binary["compressed"])
    plain = gzip.decompress(program)
    if pin(plain) != binary["program"]:
        raise ValueError("unexpected uncompressed reference executable")
    target = Path(directory).resolve()
    target.mkdir()
    executable = target / "athena"
    executable.write_bytes(plain)
    executable.chmod(0o755)
    cfg = verified(inputs / "athinput.initial", selected["input"])
    (target / "athinput.initial").write_bytes(cfg)
    return target


def initial(inputs):
    selected = json.loads((inputs / "case.json").read_bytes())
    name, n = selected["fixture"], selected["n"]
    if name not in FIXTURES or type(n) is not int or n not in (8, 16, 32, 64, 128):
        raise ValueError("expected one registered C03 Cartesian initialization")
    target = prepare_run(inputs, selected, "initial")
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
    if table_time_cycle(table) != (0., 0) or any(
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


def table_time_cycle(body):
    line_end = body.find(b"\n")
    if line_end < 0:
        raise ValueError("incomplete Athena++ endpoint header")
    header = body[:line_end].split()
    if (len(header) != 7 or header[:4] != [b"#", b"Athena++", b"data", b"at"]
            or not header[4].startswith(b"time=") or not header[5].startswith(b"cycle=")
            or header[6] != b"variables=cons,p,uov"):
        raise ValueError("unexpected Athena++ endpoint header")
    time = float(header[4][5:])
    cycle = int(header[5][6:])
    if not math.isfinite(time) or time < 0 or cycle < 0:
        raise ValueError("invalid Athena++ endpoint time or cycle")
    return time, cycle


def evolve(inputs, calibration):
    selected = json.loads((inputs / "case.json").read_bytes())
    name, n, limit = (selected[key] for key in ("fixture", "n", "seconds"))
    if (name not in FIXTURES or type(n) is not int or n < 8 or n & (n - 1) != 0
            or type(limit) is not int or limit <= 0):
        raise ValueError("expected a registered Cartesian CT endpoint selection")
    if selected["calibration"] is not calibration or (calibration and (n != 8 or limit > 120)):
        raise ValueError("the single-cycle control requires the bounded 8-cubed selection")
    target = prepare_run(inputs, selected, "evolution")
    requested = float(FIXTURES[name])
    input_name = "athinput.initial"
    input_bytes = (target / input_name).read_bytes()
    if calibration:
        prefix, separator, output = input_bytes.rpartition(b"\n<output1>\n")
        cadence = b"\ndt = 1\n"
        if not separator or b"<" in output or b"dcycle" in output or output.count(cadence) != 1:
            raise ValueError("expected the original CT output block and time cadence")
        # Athena++ accepts one of dt and dcycle in an output block.
        input_bytes = prefix + separator + output.replace(cadence, b"\ndcycle = 1\n")
        input_name = "athinput.probe"
        (target / input_name).write_bytes(input_bytes)
    argv = ["./athena", "-i", input_name, f"problem/fixture={name}",
            f"time/tlim={FIXTURES[name]}", f"time/nlim={1 if calibration else -1}",
            *(f"mesh/nx{axis}={n}" for axis in (1, 2, 3))]

    with Path("run.log").open("xb") as out:
        execution = invoke(argv, target, out, limit)
    log = Path("run.log").read_bytes()
    termination = b"Terminating on cycle limit" if calibration else b"Terminating on time limit"
    if execution["returncode"] != 0 or execution["timed_out"] or termination not in log.splitlines():
        raise RuntimeError("Cartesian CT evolution did not reach its declared stopping criterion")

    files, states = {}, {}
    for path in sorted(target.glob("c03.block*.initial.*.tab")):
        if not path.name.startswith("c03.block0."):
            raise ValueError("C03 endpoint tables require a single Cartesian block")
        body = path.read_bytes()
        files[path.name] = pin(body)
        time, cycle = table_time_cycle(body)
        if states.setdefault((time, cycle), body) != body:
            raise ValueError("different CT table bytes at the same reported time and cycle")

    start = (0., 0)
    if len(states) != 2 or start not in states:
        raise ValueError("expected cycle zero and one closed endpoint")
    endpoint, = (state for state in states if state != start)
    time, cycle = endpoint
    if not (0 < time <= requested and cycle > 0):
        raise ValueError("invalid CT endpoint relative to the selected final time")
    if (calibration and cycle != 1) or (not calibration and time != requested):
        raise ValueError("CT endpoint does not match the recorded stopping criterion")

    archives = {}
    for label, state in (("initial", start), ("endpoint", endpoint)):
        data = states[state]
        compressed = gzip.compress(data, mtime=0)
        Path(label + ".tab.gz").write_bytes(compressed)
        archives[label] = dict(time=state[0], cycle=state[1], table=pin(data), compressed_table=pin(compressed))
    record(Path("result.json"), dict(schema=EVOLUTION, case=selected, command=execution,
                                    applied_input=pin(input_bytes), tables=files, snapshots=archives, log=pin(log)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=("build", "initial", "probe", "evolve"))
    parser.add_argument("inputs", type=Path)
    parser.add_argument("--threads", type=int, default=4, choices=(1, 2, 4))
    parser.add_argument("--flux", choices=("hlld", "hlle"))
    args = parser.parse_args()
    if args.flux is not None and args.task != "build":
        parser.error("--flux selects the solver at build time")
    if args.task == "build":
        build(args.inputs, args.threads, args.flux or "hlld")
    elif args.task == "initial":
        initial(args.inputs)
    else:
        evolve(args.inputs, calibration=args.task == "probe")


if __name__ == "__main__":
    main()
