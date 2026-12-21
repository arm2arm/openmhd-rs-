"""Cross-check all sixteen adaptive PM blocks with serial, direct and changed ranks."""
from hashlib import sha256
import sys
import unittest
from zipfile import ZipFile

from test_held_archive import (
    ADAPT, BASE, SMALL, baseline, check_kicks, inspect_state, ledger, load, records, require,
)

LONG = BASE / "adc73aac3a/mixed16.zip"
LONG_SHA = "e5299cf8e985737009c8dd2c1858d00b13c0021c715375093d740fd8f0d16c45"
SHAPES = {7246: ("serial", 1, 0), 7247: ("slabs", 4, 0), 7248: ("slabs", 8, 1)}


def open_pinned(path, pin):
    require(sha256(path.read_bytes()).hexdigest() == pin, "archive identity")
    with ZipFile(path) as z:
        names = z.namelist()
        require(len(names) == len(set(names)), "duplicate entry")
        return {key: z.read(key) for key in names}


def audit(data, ref, job):
    mode, ranks, begin = SHAPES[job]
    blocks, truth = ref["mixed"]
    source = " 7192" if begin else ""
    lines, errors, wall, rss = records(data, job, mode+" mixed end"+source, ranks, 1)
    trace = [s for s in lines if s.startswith(("DENSITY ", "FIT "))]
    owners = [s for s in lines if s.startswith("OWNER ")]
    require(trace == truth[2*begin:] and len(lines) == len(owners)+len(trace), "trajectory")
    native = data[f"{job}/end.bin"]
    state = inspect_state(native, 8, True, False, blocks, ADAPT, band=(3, True))
    traffic = gathered = peak = moved = 0
    if mode == "serial":
        require(not owners and errors == [[]], "serial diagnostics")
    else:
        stats = ledger(owners, ranks, {i: blocks[i//4]["cells"] for i in range(4*begin, 64)})
        require(min(stats["commits"]) > 0, "inactive owner")
        moved = sum(w["sent_pending"] for w in stats["windows"])
        for rank, rows in enumerate(errors):
            kept, rx, assembly = check_kicks(rows, rank, ranks, blocks, False, begin, 16)
            peak = max(peak, kept)
            traffic += rx
            gathered += assembly
    return dict(job=job, seconds=wall, rss=rss, retained=peak, solve=traffic, gather=gathered,
                pending=moved, state=state)


class Trajectory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = open_pinned(LONG, LONG_SHA)
        cls.reference = baseline()
        cls.runs = {j: audit(cls.data, cls.reference, j) for j in SHAPES}

    def test_restarts(self):
        self.assertEqual(self.data["executables.sha256"].decode().splitlines(),
                         [f"{SMALL}  pm-slabs", f"{ADAPT}  adaptive-mpi"])
        self.assertEqual(self.data["7248/bad.err"], b'Error: "wrong gravity assignment or PM grid"\n')
        prefix = load()
        self.assertEqual(prefix["7192/end.bin"], prefix["7191/end.bin"])
        first = prefix["7192/out-0.log"].decode().splitlines()
        self.assertEqual([x for x in first if not x.startswith("OWNER ")],
                         self.reference["mixed"][1][:2])
        for j in (7247, 7248):
            self.assertEqual(self.data[f"{j}/end.bin"], self.data["7246/end.bin"])
            self.assertEqual(self.runs[j]["state"]["cells"], 72)
            self.assertGreater(self.runs[j]["pending"], 0)

    def test_repeated_edits_and_unresolved_divergence(self):
        blocks, _ = self.reference["mixed"]
        actions = [b["action"] for b in blocks]
        self.assertEqual([actions.count(x) for x in ("Merge", "Split", "Keep")], [3, 11, 2])
        for j in range(3):
            self.assertGreater(max(r[j] for b in blocks for r in b["divergence"]), 1e-10)

    def test_bad_owner_and_lost_closing_kick(self):
        for file, prefix, message in (("7248/out-0.log", b"OWNER ", "tick identity"),
                                      ("7248/rank-0.log", b"KICK ", "boundary count")):
            lines = self.data[file].splitlines(keepends=True)
            index = max(i for i, line in enumerate(lines) if line.startswith(prefix))
            if prefix == b"OWNER ":
                lines.insert(index, lines[index])
            else:
                del lines[index]
            with self.assertRaisesRegex(ValueError, message):
                audit({**self.data, file: b"".join(lines)}, self.reference, 7248)


if __name__ == "__main__":
    if sys.argv[1:] == ["--report"]:
        archive, ref = open_pinned(LONG, LONG_SHA), baseline()
        for job in SHAPES:
            print(audit(archive, ref, job))
    else:
        unittest.main()
