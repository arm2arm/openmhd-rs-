"""One real MPI invocation, with an independent archived input per control."""
from base64 import b64decode
from hashlib import sha256
import json
import lzma
import os
from pathlib import Path
import re
import subprocess
import sys

EXTEND = {"wind3", "thermal3", "shared1"}
CHECK = {"sparse1", "retired1"}
REFUSE = {
    "sources3", "holes3", "winds3", "history3", "balance3", "missing3",
    "header3", "truncated3", "shard1", "stale1", "duplicate3", "parent3",
    "extra3", "orphan3",
}
CASES = EXTEND | CHECK | REFUSE
FOLDER = Path("run")
FIRST, SECOND = "births-rank-000000.tsv", "births-rank-000001.tsv"


def require(ok, label):
    if not ok:
        raise ValueError(label)


def fixture(key):
    if key == "shared1":
        return "source-driver-mpi/evidence/gas2.xz", "source-driver-mpi/evidence/gas1.xz"
    if key == "thermal3":
        root = "particle-blocks/driver/evidence"
    else:
        root = "wind-mpi/evidence"
    return root + ("/resume3.xz" if key == "retired1" else "/seed2.xz"), root + "/resume3.xz"


def command(key):
    size = int(key[-1])
    shared = key == "shared1"
    end = "0.0100002" if shared else ("0.0101" if key == "sparse1" else "0.010101")
    args = ["./bin/mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(size), "./solver"]
    wind = key not in {"shared1", "thermal3"}
    if wind:
        args += ["--mpi-profile-counted"]
    args += ["stars-zero-uv", "--dense", "4" if shared else "16", end, "1",
             str(FOLDER), "0.678", "1e-12", "17"]
    if not shared:
        args += ["--k08-bh", "0.0101", "4095", "245", "--particle-blocks", "6e-14", "8"]
    if wind:
        args += ["--wind-fraction", "0.25", "--wind-loading", "1e8"]
    return args


def unpack(blob):
    files = {}
    for name, encoded in json.loads(lzma.decompress(blob)).items():
        require(re.fullmatch(r"(?:births-rank-\d+|history|sources|holes|winds)\.tsv|restart\.bin", name),
                "unexpected archive file")
        files[name] = b64decode(encoded, validate=True)
    return files


def prepare(key, initial, reference):
    data = initial.copy()
    if key in {"sources3", "holes3", "winds3", "history3"}:
        name = key[:-1] + ".tsv"
        data[name] = reference[name]
    elif key == "sparse1":
        data["history.tsv"] = data["history.tsv"].splitlines(keepends=True)[0]
    elif key == "balance3":
        header, row = data["winds.tsv"].splitlines(keepends=True)
        words = row.split(b"\t")
        words[5] = b"0"
        data["winds.tsv"] = header + b"\t".join(words)
    elif key == "missing3":
        del data["holes.tsv"]
    elif key == "header3":
        data["sources.tsv"] = data["sources.tsv"].replace(b"expected_step", b"wrong_step", 1)
    elif key == "truncated3":
        data[SECOND] = data[SECOND][:-1]
    elif key == "shard1":
        del data[SECOND]
    elif key == "stale1":
        # Old rank 1 is absent in the new team. Keep all other files unchanged.
        data[SECOND] = reference[SECOND]
    elif key in {"duplicate3", "parent3"}:
        lines = data[SECOND].splitlines(keepends=True)
        if key == "duplicate3":
            # Keep each shard in order and the aggregate row count unchanged.
            lines[1] = data[FIRST].splitlines(keepends=True)[1]
        else:
            words = lines[1].split(b"\t")
            words[4] = b"0" * 32
            lines[1] = b"\t".join(words)
        data[SECOND] = b"".join(lines)
    elif key == "extra3":
        data["births.tsv"] = data[FIRST]
    elif key == "orphan3":
        del data["restart.bin"]
    require((data != initial) == (key in REFUSE or key == "sparse1"), "case setup")
    return data


def hashes(data):
    return {name: sha256(value).hexdigest() for name, value in data.items()}


def run(key):
    require(key in CASES, "unknown case")
    initial = unpack(Path("initial.xz").read_bytes())
    reference = unpack(Path("reference.xz").read_bytes())
    prepared = prepare(key, initial, reference)
    FOLDER.mkdir()
    for name, value in prepared.items():
        (FOLDER / name).write_bytes(value)
    subprocess.run(["tar", "xf", "mpi.tar"], check=True)
    lib = Path("lib").resolve()
    os.environ.update(LD_LIBRARY_PATH=f"{lib}:{lib}/mpich", UCX_TLS="self,sysv,tcp")
    print("BEFORE", json.dumps(hashes(prepared), sort_keys=True))
    print("COMMAND", json.dumps(command(key)), flush=True)
    proc = subprocess.run(command(key), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    text = proc.stdout.decode(errors="replace")
    print(text, end="", flush=True)
    after = {file.name: file.read_bytes() for file in FOLDER.iterdir()}
    print("AFTER", json.dumps(hashes(after), sort_keys=True))
    print("EXIT", proc.returncode)
    if key in REFUSE:
        require(proc.returncode and "invalid MPI source history" in text, "missing refusal")
        require(after == prepared, "modified files on failure")
    else:
        proc.check_returncode()
        n = int(key[-1])
        pids = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
        require(sorted(int(i) for i, _ in pids) == list(range(n)) and
                len({pid for _, pid in pids}) == n, "MPI process set")
        if key in CHECK:
            require(after == prepared, "changed no-op continuation")
        else:
            snapshot = "a-0.0100002.bin" if key == "shared1" else "a-0.010101.bin"
            require(set(after) == set(reference) | {snapshot}, "file list")
            require(after[snapshot] == reference["restart.bin"], "snapshot")
            for name in sorted(reference):
                if name != "history.tsv":
                    require(after[name] == reference[name], "changed " + name)
            require(after["history.tsv"].startswith(initial["history.tsv"]), "history prefix")
            require(len(after["history.tsv"].splitlines()) == len(reference["history.tsv"].splitlines()),
                    "box sample count")
    print("verified", key)


if __name__ == "__main__":
    run(*sys.argv[1:])
