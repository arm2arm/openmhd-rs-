"""Audit scalar energy on disjoint grids without launching MPI."""
from hashlib import sha256
import json
from math import ceil, isfinite
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "benchmarks/cosmology/treepm/slurm"))
from slab_report import check_matches, require

FILE = ROOT / "tests/reference/m4_adaptation/bf99c44576/binding.json"
SHA = "4f5813d41f8559103acb9aab2a0abb5325594e8142dd68d9a54328b76d460080"
BINARY = "4c4d864c6e3ed2699b9ccf6faeb2524a8825fff46694a7d86666238794365f6e"
SOURCE = "bf99c445761509a3565e36d36ad0b3cc1a228397"
CASES = [(7348, 1, 1, 1), (7349, 3, 2, 2), (7350, 4, 1, 2), (7351, 9, 1, 2)]


EDGE = ROOT / "tests/reference/m4_adaptation/f0cee0014d/binding.json"
EDGE_SHA = "953272e668d7d0e46124dd3cf555c248c9cb7ff246215f57d5a83d1bf2b0a288"
EDGE_EXE = "bd24d609dbd742c940a97abb8c4aa1a9aa95694f7b51b3a2fe41b1c29d496113"
EDGE_SOURCE = "f0cee0014d312e3f3f16b8617f2e17c33f57ea05"
EDGE_CASES = [(7367, 1, 1, 1), (7368, 3, 2, 2), (7369, 4, 1, 2), (7370, 9, 1, 2)]


def read(edge=False):
    path, pin = (EDGE, EDGE_SHA) if edge else (FILE, SHA)
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == pin, "binding archive")
    return json.loads(raw)


def affinity(lines, p, threads, nodes):
    cpus, placement = set(), set()
    rss, elapsed = [], []
    require(len(lines) == p, "rank inventory")
    for r, line in enumerate(lines):
        tag, wall, peak, node, rank, *cores = line.split()
        require(tag == "COST" and int(rank) == r, "rank costs")
        require(isfinite(float(wall)) and float(wall) > 0 and int(peak) > 0, "wall time or RSS")
        require(len(cores) == threads, "thread allocation")
        for cpu in cores:
            key = int(node), int(cpu)
            require(key not in cpus and key[1] >= 0, "oversubscription")
            cpus.add(key)
            placement.add(key[0])
        rss.append(int(peak))
        elapsed.append(float(wall))
    require(placement == set(range(nodes)), "node inventory")
    return max(elapsed), max(rss)


def audit(data, edge=False):
    binary, source, cases = (EDGE_EXE, EDGE_SOURCE, EDGE_CASES) if edge else (BINARY, SOURCE, CASES)
    require(data["binary"] == binary and data["source"] == source, "executable or source")
    require(len(data["runs"]) == len(cases), "case inventory")
    reference = {}
    report = []
    for case, run in zip(cases, data["runs"]):
        job, p, threads, nodes = case
        require(tuple(run[k] for k in ("job", "ranks", "threads", "nodes")) == case, "layout")
        seconds, peak = affinity(run["records"], p, threads, nodes)
        lines = run["stdout"]
        special = ("BIND ", "REJECTBIND ", "OVERFLOW ")
        check_matches([s for s in lines if not s.startswith(special)], p, threads)
        overflow = [s for s in lines if s.startswith("OVERFLOW ")]
        require(overflow == (["OVERFLOW 5 unpaired", "OVERFLOW 8 unpaired"] if edge else []),
                "collective overflow rejection")
        failures = [s for s in lines if s.startswith("REJECTBIND ")]
        require(failures == ([f"REJECTBIND {n} 2 5 5" for n in (5, 8)] if p > 1 else []), "faults")
        samples = {}
        for line in lines:
            if not line.startswith("BIND "):
                continue
            _, law, n, count, ranks, full, diag, real, spectral, lags, work, traffic, wall = line.split()
            n = int(n)
            require((law, n) not in samples and n in (5, 8), "coverage")
            require(int(count) == (8 if law == "gas-only" else 11) and int(ranks) == p, "sources")
            # Force and energy use identical rank cuts. The force checker
            # independently reconstructs these from the conjugate groups.
            match, = [s.split() for s in lines if s.startswith(f"MATCH {law} {n} ")]
            require(match[6:8] == [real, spectral] and int(real) == ceil(n/p)*n*n, "slab geometry")
            require(int(lags) == min(5, n)**3 and int(work) == 6*n*n, "kernel size or FFT count")
            require(0 < float(wall) <= seconds and int(traffic) >= 0
                    and (int(traffic) > 0) == (p > 1), "solver time or traffic")
            a, b = [struct.unpack(">d", bytes.fromhex(bits))[0] for bits in (full, diag)]
            require(all(map(isfinite, (a, b, a-b))) and a < 0 and
                    (b == 0 if law == "gas-only" else b < 0), "binding terms")
            key = law, n
            if p == 1:
                reference[key] = full, diag
            require(reference.get(key) == (full, diag), "rank-dependent energy")
            samples[key] = (int(real), int(spectral), int(traffic), float(wall))
        require(set(samples) == {(law, n) for n in (5, 8) for law in
                ("volume", "compensated", "interlaced", "gas-only")}, "missing comparison")
        # Peer counters include sealed data exchanges. Lag and scalar
        # broadcasts have separate, analytically fixed logical payloads.
        lag_bytes = 16*(p-1)*min(5, 8)**3
        ordered_bytes = 16*(p-1)*p
        report.append((job, seconds, peak, *samples["interlaced", 8], lag_bytes, ordered_bytes))
    return report


class BindingTest(unittest.TestCase):
    def test_exact_paired_energies(self):
        self.assertEqual(len(audit(read())), 4)

    def test_overflow_retry(self):
        old, new = read(), read(True)
        self.assertEqual(len(audit(new, True)), 4)
        for a, b in zip(old["runs"], new["runs"]):
            def values(run):
                return [line.split()[1:11] for line in run["stdout"] if line.startswith("BIND ")]
            self.assertEqual(values(a), values(b))
        new["runs"][0]["stdout"].remove("OVERFLOW 5 unpaired")
        with self.assertRaisesRegex(ValueError, "overflow rejection"):
            audit(new, True)

    def test_mutated_same_sign_energy(self):
        data = read()
        lines = data["runs"][-1]["stdout"]
        i = next(i for i, line in enumerate(lines) if line.startswith("BIND interlaced 8 "))
        values = lines[i].split()
        values[6] = f"{int(values[6], 16)^1:016x}"
        lines[i] = " ".join(values)
        with self.assertRaisesRegex(ValueError, "rank-dependent energy"):
            audit(data)

    def test_dropped_fault_control(self):
        data = read()
        data["runs"][1]["stdout"].remove("REJECTBIND 5 2 5 5")
        with self.assertRaisesRegex(ValueError, "faults"):
            audit(data)


if __name__ == "__main__":
    if sys.argv[1:] == ["--report"]:
        for row in audit(read()) + audit(read(True), True):
            print(*row)
    else:
        unittest.main()
