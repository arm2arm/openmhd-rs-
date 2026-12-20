"""Replay distributed gravity schedules, native restarts and gas commits without MPI."""
from hashlib import sha256
from math import ceil, isfinite
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "benchmarks/m4/adaptation"))
sys.path.insert(0, str(ROOT / "benchmarks/cosmology/treepm/slurm"))
from slab_report import check_matches
from live_checkpoint import inspect_state
from verify_density import history
from verify_live import fit_records
from verify_owners import ledger, require

BASE = ROOT / "tests/reference/m4_adaptation"
SOURCE = BASE / "adc73aac3a/held.zip"
PIN = "b2e09aea20d41b75b4cd7c8209e78eb279640f0bd99fc3a2ad3ba0a981fa85e8"
SMALL = "60153b27cbc0c4bc109dd5eabb43b4e8b0f6b81cabda45471597de9ead416ba9"
ADAPT = "0a1e028c8c6469156f3ea10ddfd02e3845048b08a15fb5443070dd88c23bc537"
OPENINGS = {7187: (1, 1), 7188: (3, 2), 7189: (4, 1), 7190: (9, 1)}
# Gravity clock, ranks (zero for serial), start and stop blocks.
CASES = {7191: ("mixed", 0, 0, 1), 7192: ("mixed", 2, 0, 1),
         7193: ("fine", 0, 0, 1), 7194: ("fine", 2, 0, 1),
         7200: ("mixed", 0, 0, 4), 7201: ("mixed", 4, 0, 4),
         7202: ("mixed", 4, 1, 4)}


def baseline():
    """Use the older, independently audited 16-block run for each exact prefix."""
    old = BASE / "169c7f6bf7/interlaced.zip"
    require(sha256(old.read_bytes()).hexdigest() ==
            "f52d5a1db221b5a1c4dea1f7df335833b0dd131a159a7e2f6aa38cc27d9cef77",
            "previous archive")
    reference = {}
    with ZipFile(old) as z:
        for clock, index in (("mixed", 2), ("fine", 6)):
            lines = z.read(f"full-{index}.txt").decode("ascii").splitlines()
            density = [line for line in lines if line.startswith("DENSITY ")]
            blocks = history(density)["blocks"]
            fits = [line for line in lines if line.startswith("FIT ")]
            fit_records(fits, 8, blocks)
            reference[clock] = (blocks, [s for s in lines if s.startswith(("DENSITY ", "FIT "))])
    return reference


def check_kicks(rows, rank, ranks, blocks, fine, begin, end):
    """Count samples, local targets, retained rows and gather payload."""
    require(len(rows) == 5*(end-begin), "boundary count")
    solves = (1,)*5 if fine else (3, 2, 3, 2, 3)
    peak = traffic = gathered = 0
    for i, row in enumerate(rows):
        tag, *items = row.split()
        owner, b, tick, count, local, held, rx, assembly = map(int, items)
        require(tag == "KICK" and (owner, b, tick, count) ==
                (rank, begin+i//5, i % 5, solves[i % 5]), "kick order")
        gas = blocks[b]["cells"]
        size = sum(n//ranks + (rank < n % ranks) for n in (gas, 64))
        require(local == size and held == (0 if fine else 2*size), "held force ownership")
        # Each other sender contributes one sealed packet with 64 bytes
        # of envelope, 83 of metadata and 25 of framing, then three doubles per target.
        require(rx > 0 and assembly == (ranks-1)*172 + (gas+64-size)*24, "traffic")
        peak = max(peak, held)
        traffic += rx
        gathered += assembly
    return peak, traffic, gathered


def records(data, job, mode, ranks, threads):
    count = max(1, ranks)
    key = f"{job}/"
    require(data[key+"layout"].decode().strip() ==
            f"{mode} {count} {threads} {min(2, count)}", "command or layout")
    output, errors, wall, rss = [], [], [], []
    for r in range(count):
        raw = data[key+f"out-{r}.log"].decode("ascii").splitlines()
        for row in raw:
            if row.startswith("OWNER "):
                require(int(row.split()[1]) == r, "wrong reporting rank")
            else:
                require(r == 0, "nonroot trace")
        output.extend(raw)
        lines = data[key+f"rank-{r}.log"].decode("ascii").splitlines()
        tag, elapsed, kib = lines.pop().split()
        require(tag == "COST" and 0 < float(elapsed) and isfinite(float(elapsed))
                and int(kib) > 0, "resource report")
        wall.append(float(elapsed))
        rss.append(int(kib))
        errors.append(lines)
    return output, errors, max(wall), max(rss)


def measure(data, reference, job):
    clock, ranks, begin, end = CASES[job]
    mode = "slabs" if ranks else "serial"
    label = "one" if end == 1 else "four"
    source = " 7192" if begin else ""
    lines, errors, wall, rss = records(data, job, f"{mode} {clock} {label}{source}", ranks, 1)
    blocks, previous = reference[clock]
    owners = [s for s in lines if s.startswith("OWNER ")]
    trace = [s for s in lines if not s.startswith("OWNER ")]
    require(trace == previous[2*begin:2*end], "independent trace")
    check = inspect_state(data[f"{job}/end.bin"], 8, True, clock == "fine",
                          blocks[:end], ADAPT, band=(3, True))
    traffic = gathered = peak = 0
    windows = []
    if ranks:
        audit = ledger(owners, ranks, {i: blocks[i//4]["cells"] for i in range(4*begin, 4*end)})
        windows = audit["windows"]
        require(min(audit["commits"]) > 0, "inactive owner")
        for r, rows in enumerate(errors):
            kept, received, merged = check_kicks(rows, r, ranks, blocks, clock == "fine", begin, end)
            traffic += received
            gathered += merged
            peak = max(peak, kept)
    else:
        require(not owners and errors == [[]], "serial rank records")
    return dict(wall=wall, rss=rss, peak=peak, traffic=traffic, gathered=gathered,
                windows=windows, state=check)


def load():
    require(sha256(SOURCE.read_bytes()).hexdigest() == PIN, "held archive digest")
    with ZipFile(SOURCE) as z:
        records = {name: z.read(name) for name in z.namelist()}
        require(len(records) == len(z.namelist()), "duplicate archive entry")
    require(records["executables.sha256"].decode().splitlines() ==
            [f"{SMALL}  pm-slabs", f"{ADAPT}  adaptive-mpi"], "executables")
    return records


class HeldArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load()
        cls.reference = baseline()
        cls.report = {j: measure(cls.data, cls.reference, j) for j in CASES}

    def test_idle_unequal_and_threaded_layouts(self):
        for j, (p, t) in OPENINGS.items():
            lines, errors, _, _ = records(self.data, j, "small", p, t)
            self.assertFalse(any(errors))
            check_matches([s for s in lines if not s.startswith("HELD ")], p, t)
            count = 2*(ceil(8/p)+ceil(3/p))
            held = f"HELD {p} 13 {count} {3 if p > 1 else 0}"
            self.assertEqual([s for s in lines if s.startswith("HELD ")], [held, held])
            # Both interlaced sizes must have a separate clock check.
            for n in (5, 8):
                idx, = [i for i, s in enumerate(lines) if s.startswith(f"MATCH interlaced {n} ")]
                self.assertEqual(lines[:idx][-1-int(p > 1 and n == 5)], held)

    def test_restarts(self):
        for a, b in ((7191, 7192), (7193, 7194), (7200, 7201), (7200, 7202)):
            self.assertEqual(self.data[f"{a}/end.bin"], self.data[f"{b}/end.bin"])
        self.assertNotEqual(self.data["7191/end.bin"], self.data["7193/end.bin"])
        self.assertEqual(self.data["7202/bad.err"], b'Error: "wrong gravity assignment or PM grid"\n')
        full = self.report[7201]["windows"]
        self.assertEqual(self.report[7202]["windows"], full[4:])
        self.assertGreater(sum(w["sent_pending"] for w in full), 0)

    def test_divergence_is_still_open(self):
        for blocks, _ in self.reference.values():
            self.assertTrue(all(max(r[j] for b in blocks[:4] for r in b["divergence"]) > 1e-10
                                for j in range(3)))

    def test_bad_mask_and_replicated_history(self):
        for old, new, msg in ((b"3 64 128", b"2 64 128", "kick order"),
                              (b"3 64 128", b"3 64 254", "held force ownership"),
                              (b" 1684\n", b" 1685\n", "traffic")):
            key = "7192/rank-0.log"
            changed = self.data[key].replace(old, new, 1)
            self.assertNotEqual(self.data[key], changed)
            with self.assertRaisesRegex(ValueError, msg):
                measure({**self.data, key: changed}, self.reference, 7192)

    def test_trace_and_native_corruption(self):
        for key, msg in (("7202/out-0.log", "independent trace"),
                         ("7202/end.bin", "native checksum")):
            old = self.data[key]
            if key.endswith(".log"):
                changed = old.replace(b"FIT 1 ", b"FIT 0 ", 1)
            else:
                changed = old[:-1]+bytes([old[-1] ^ 1])
            with self.assertRaisesRegex(ValueError, msg):
                measure({**self.data, key: changed}, self.reference, 7202)


if __name__ == "__main__":
    if sys.argv[1:] == ["--report"]:
        archive, ref = load(), baseline()
        for job in CASES:
            item = measure(archive, ref, job)
            windows = item.pop("windows")
            print(job, sum(w["sent_pending"] for w in windows), item)
        for key, n in (("mixed", 4), ("fine", 1)):
            path = ref[key][0][:n]
            print(key, "minimum pressure", min(b["pressure"] for b in path),
                  "max work residual", max(abs(b["residual"]) for b in path),
                  "max GCL", max(b["gcl"] for b in path),
                  "peak divergence", [max(r[j] for b in path for r in b["divergence"])
                                      for j in range(3)])
    else:
        unittest.main()
