"""One MPICH action in a fresh REANA pod. Decode the native rows independently."""
from hashlib import sha256
import json
import lzma
from math import isfinite
import os
from pathlib import Path
from struct import pack, unpack_from
import subprocess as sp
import sys
import tempfile
from time import perf_counter

from mpi_runtime import environment

MPICH = ("https://files.pythonhosted.org/packages/37/08/1db028ca5a84ce9413c7ff6d9cf7f55b9b2d9aa2fe7caaa40a8ef20edc15/"
         "mpich-5.0.3-py3-none-manylinux_2_28_x86_64.whl",
         "6d92a4fc3783b23b661edb0237da274bf7818287c81cde6a24184113d6278b1c")
N = 4096


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(content):
    return sha256(content).hexdigest()


def checkpoint(raw, size, state, model):
    """The two- and four-writer runs each have complete 256-row pages."""
    key = raw[2016:2048]
    require(raw[:8] == b"C3part01" and sha256(raw[:2016]).digest() == key, "header")
    pos = 24
    if model != "direct":
        require(raw[pos:pos+8] == b"C3tab001", "schema")
        require(raw[pos+8:pos+40].hex() == model.split()[4], "policy")
        pos += 40
    require(raw[pos:pos+8] == b"C3star01", "stars")
    pos += 8 + 13*8 + 2*8 + 32
    require(unpack_from("<4Q", raw, pos) == (size, N, N, 0), "catalogues")
    pos += 32
    a, start, threshold = unpack_from("<3d", raw, pos)
    require(a == state["a"] and start <= a and threshold > 0, "source epoch")
    pos += 11*8
    require(unpack_from("<3Q", raw, pos) == (1, state["step"], state["repeated"]), "clock")
    pos += 3*8
    for name in ("last", "total"):
        row = state[name]
        expected = tuple(row[i] for i in (0, 4, 5, 6, 7, 8, 9, 1, 2, 10, 11, 12, 3, 13, 15, 16, 17))
        require(unpack_from("<17d", raw, pos) == expected and row[14] == 0, "source budget")
        pos += 17*8
    result = dict(sha256=digest(raw), length=len(raw), header=key.hex(), threshold=threshold)
    pos = 2048
    for name, width in [("gas", 14), ("dark", 7)]:
        records = sha256()
        for _ in range(N // 256):
            last = pos + 256*width*8
            page = raw[pos:last]
            actual = sha256(key + pack("<Q", pos) + page).digest()
            require(raw[last:last+32] == actual, "page digest")
            records.update(page)
            pos = last + 32
        result[name] = records.hexdigest()
    require(len(raw) == pos, "unexpected trailing data")
    return result


def parse(text, name, size):
    states = []
    rejected = []
    model = ""
    for line in text.splitlines():
        if line.startswith("MODEL "):
            require(not model, "one model")
            model = line[6:]
        if line.startswith("REJECT "):
            rejected.append(line.split()[1:])
        if line.startswith("SNAP "):
            _, step, repeated, a, gas, volume, dark, pull, items = line.split(maxsplit=8)
            states.append(dict(step=int(step), repeated=int(repeated), a=float(a),
                               gas=gas, volume=volume, dark=dark, pull=pull, totals=json.loads(items)))
        for key in ("LAST", "TOTAL"):
            if line.startswith(key + " "):
                values = json.loads(line[len(key)+1:])
                require(len(values) == 18 and all(map(isfinite, values)), "budget")
                states[-1][key.lower()] = values
    expected = [[name, str(size)]] if name.startswith(("start-", "read-")) else []
    require(rejected == expected and model and states, "rank zero summary")
    return dict(model=model, rejected=bool(rejected), states=states)


def run(name, size, program, incoming):
    require(size in (2, 4), "rank count")
    result = dict(case=name, ranks=size, mpich=MPICH[1], executable=program)
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="mpi-line-") as work:
        root = Path(work)
        mpich = root / "mpich"
        env = environment(mpich, dict(os.environ, UCX_TLS="self,sysv,tcp"), wheels={"mpich": MPICH})
        env["LD_LIBRARY_PATH"] += ":" + str(mpich / "lib/mpich")
        raw = lzma.decompress(Path("unit.xz").read_bytes())
        require(digest(raw) == program, "executable hash")
        binary = root / "solver"
        binary.write_bytes(raw)
        binary.chmod(0o755)
        previous = root / "incoming.bin"
        if incoming != "none":
            parent = lzma.decompress(Path("input.xz").read_bytes())
            require(digest(parent) == incoming, "parent")
            previous.write_bytes(parent)
            previous.chmod(0o444)
            result["input"] = incoming
            if name == "read-damage":
                copy = bytearray(parent)
                require(copy[24:32] == b"C3tab001", "missing identity")
                copy[32] ^= 1
                (root / "damaged.bin").write_bytes(copy)
                result["damage"] = digest(copy)
        command = ["mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(size),
                   "-outfile-pattern", "out-%r", "-errfile-pattern", "err-%r", "./solver", name]
        start = perf_counter()
        job = sp.run(command, env=env, cwd=root, capture_output=True, timeout=220)
        result["launcher_s"] = perf_counter() - start
        result["command"] = command
        errors = [file.read_text(errors="replace")[-1400:] for file in sorted(root.glob("err-*"))]
        if job.returncode:
            print(job.returncode, job.stdout[-500:], job.stderr[-900:], errors, file=sys.stderr)
            raise RuntimeError("MPI failure")
        require(not any(errors), "MPI stderr " + str(errors))
        if incoming != "none":
            require(digest(previous.read_bytes()) == incoming, "changed input")
        result["owners"] = []
        for rank in range(size):
            text = (root / f"owner-{rank}").read_text()
            who, world, pid, gas, dark, rss, model, setup, advance, save = text.split()
            require((int(who), int(world), int(gas), int(dark)) ==
                    (rank, size, N//size, N//size), "owner layout")
            require(int(rss) > 0, "peak memory")
            result["owners"].append(dict(rank=rank, pid=int(pid), gas=int(gas), dark=int(dark),
                                          peak_bytes=int(rss), model_s=float(model), setup_s=float(setup),
                                          advance_s=float(advance), write_s=float(save)))
        require(len({o["pid"] for o in result["owners"]}) == size, "rank processes")
        progress = (root / "out-0").read_text()
        result.update(parse(progress, name, size))
        raw = (root / "outgoing.bin").read_bytes()
        result["native"] = checkpoint(raw, size, result["states"][-1], result["model"])
        if incoming != "none":
            prior = json.loads(Path("parent.json").read_bytes())
            require(prior["native"]["sha256"] == incoming, "parent manifest")
            require(prior["model"] == result["model"], "changed model")
            require(prior["states"][-1] == result["states"][0], "changed opening state")
            if name.startswith("read-"):
                require(len(result["states"]) == 1, "unexpected advance")
                for key in ["gas", "dark"]:
                    require(result["native"][key] == prior["native"][key], "changed native " + key)
        packed = lzma.compress(raw, preset=4)
        Path("outgoing.xz").write_bytes(packed)
        result["packed"] = digest(packed)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    run(sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4])
