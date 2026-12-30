"""One REANA job per MPI invocation, transferring only the shared restart file."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys


OLD = {"active4": ["--active-mixed"], "stellar4": [], "live4": ["--live-k08"]}
GUARDS = ("key", "clock", "rank", "corrupt")
CHAINS = {
    "mixed": ("mixed-start4", "mixed-middle3", "mixed-finish2"),
    "thermal": ("thermal-start1", "thermal-middle4", "thermal-finish1"),
}
READS = {f"mixed-{guard}3": CHAINS["mixed"][0] for guard in GUARDS}
WRITES = set()
CASES = set(OLD) | set(READS)
for model, (start, middle, finish) in CHAINS.items():
    CASES.update([f"{model}-reference4", start, middle, finish])
    WRITES.update([start, middle])
    READS.update({middle: start, finish: middle})


def arguments(case):
    if case not in CASES:
        raise ValueError(f"unknown case {case}")
    if case in OLD:
        return ["divided", *OLD[case]]
    model, action = case[:-1].split("-")
    return [model, "--restart-" + action]


def require(ok, label):
    if not ok:
        raise ValueError(label)


def records(case, output):
    n = int(case[-1])
    mode = arguments(case)[0]
    # MPICH can put another rank's completion inside a JSON line. Check
    # every marker before removing exactly those bytes and parsing records.
    marker = re.compile(rf"COMPLETE mode={mode} rank=(\d+) size={n} pid=(\d+)\n")
    done = marker.findall(output)
    require(sorted(int(i) for i, _ in done) == list(range(n)) and
            len({pid for _, pid in done}) == n and output.count("COMPLETE ") == n,
            f"{case} missing MPI process")
    lines = marker.sub("", output).splitlines()
    action = "reference" if case in OLD else case[:-1].split("-")[1]
    first, end = {"reference": (0, 3), "start": (0, 1),
                  "middle": (1, 2), "finish": (2, 3)}.get(action, (1, 1))
    rejected = [s for s in lines if s.startswith("REJECT ")]
    require(rejected == ([f"REJECT {action} ranks={n}"] if action in GUARDS else []),
            f"{case} rejection")
    mixed = mode == "mixed" or case == "active4"
    steps = list(range(first, end + 1))
    expected = {
        "BOX": steps,
        "TOTAL": [] if case in OLD else steps,
        "HOLE": [i for i in steps if i and (mixed or case == "live4")],
        "BINS": steps[1:] if mixed else [],
    }
    result = {}
    for kind, wanted in expected.items():
        rows = [json.loads(s[len(kind)+1:]) for s in lines if s.startswith(kind + " ")]
        require([r["step"] for r in rows] == wanted, f"{case} missing {kind} steps")
        result[kind] = {r["step"]: r for r in rows}
    return result


def file_record(name):
    data = Path(name).read_bytes()
    require(len(data) > 0, "empty checkpoint")
    return {"file": name, "bytes": len(data), "sha256": sha256(data).hexdigest()}


def run(case):
    command = arguments(case)
    files = []
    if case in READS:
        files.append(file_record("previous.bin"))
        if case == "mixed-corrupt3":
            data = bytearray(Path("previous.bin").read_bytes())
            offset = 3 * len(data) // 4
            data[offset] ^= 1
            Path("corrupt.bin").write_bytes(data)
            files.append(dict(file_record("corrupt.bin"), offset=offset))
    subprocess.run(["tar", "xf", "mpi.tar"], check=True)
    lib = Path("lib").resolve()
    os.environ.update(LD_LIBRARY_PATH=f"{lib}:{lib}/mpich", UCX_TLS="self,sysv,tcp")
    args = ["./bin/mpiexec", "-launcher", "fork", "-iface", "lo", "-n", case[-1],
            "./solver", *command]
    job = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    output = job.stdout.decode()
    print(output, end="", flush=True)
    job.check_returncode()
    records(case, output)
    if case in READS:
        require(file_record("previous.bin") == files[0], "reader changed its input")
    if case in WRITES:
        files.append(file_record("next.bin"))
    print("FILES", json.dumps(files, sort_keys=True))
    print("verified", case)


if __name__ == "__main__":
    run(*sys.argv[1:])
