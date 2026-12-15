"""Replay the physical histories and predict retained sweep traffic."""
import copy
import gzip
import json
from pathlib import Path
import unittest

from compact_run import require, sha
from rollback_rows import backup
from test_opening_support import compare_builds
import test_window_geometry as previous

SOURCE = "2284f482af652273ad3be2f15b66db60154cbe14"
BINARY = "3ff52b3627e7c4581efbe05fc5bf05c959374e3baca0fd53354465f209a69d77"
DATA = (Path(__file__).resolve().parent / "../../../../../../tests/reference/m3_retained_sweeps").resolve() / SOURCE[:10]

CUTS = (2, 6, 10, 14)


def migration_cost(move, written, cells):
    # The original MOVE interval includes the digest delivered to nonwriters.
    # Subtract that separately measured charge and the 22-double ledger.
    # The remainder consists of complete 38-double face histories.
    faces, extra = divmod(move - written - cells*22*8, 38*8)
    require(min(written, cells, faces) >= 0 and not extra, "incomplete old migration")
    # Same sealed routes in this fixture. A volume row adds an ordinal,
    # length, two ID words and a volume. Each newly subscribed face adds
    # two endpoint ordinals, area, normal, flux, length and the face key.
    return cells*40 + faces*120


def charges(source):
    # Predict costs from the earlier two-node experiment and its REANA
    # writer inventory without consulting a single byte of the new runs.
    path = previous.DATA/"migration.json.gz"
    require(sha(path) == "0fe983c5c56103d04e1131a71b249e493cae5c23db8810da856bccc189546e79",
            "previous migration archive")
    observations = json.loads(gzip.decompress(path.read_bytes()))
    result = {}
    for trial in observations["runs"][1:]:
        n, t = trial["ranks"], trial["workers"]
        name = f"trial-n4-r{n}-t{t}"
        counts = []
        for rank, (record, ref) in enumerate(zip(trial["before"]["records"],
                                                  source[name]["ranks"], strict=True)):
            moves = [line.split() for line in record["diagnostics"] if line.startswith("MOVE ")]
            values = []
            for tick, move in zip(CUTS, moves, strict=True):
                require(move[1:3] == [str(rank), str(tick)], "previous migration clock")
                output, = (int(line.split()[-1]) for line in ref["diagnostics"]
                           if line.startswith(f"WRITE {rank} {tick} "))
                cells = int(record["trace"][tick-1].split()[6])
                require(cells == int(ref["trace"][tick-1].split()[6]), "old cell transfers")
                values.append(migration_cost(int(move[4]), output, cells))
            require(len(set(values)) == 1, "inconsistent subscription counts")
            counts.append(values[0])
        require(len(counts) == n, "missing rank")
        result[name] = counts
    require(result.keys() == previous.PER_CUT.keys(), "missing layout")
    return result


def cost(record):
    index, = (i for i, line in enumerate(record["diagnostics"]) if line.startswith("COST "))
    fields = record["diagnostics"][index].split()
    require(len(fields) == 6 and int(fields[5]) >= 0, "missing rank cost")
    return index, fields


def replay(old, new):
    # All fields except this independently measured increment must still
    # compare exactly. Never change the original evidence or the comparator.
    baseline = copy.deepcopy(new)
    for name, fees in charges(old).items():
        trial = baseline[name]
        for doc in (old[name], trial):
            backup(doc)
            moved = [sum(int(r["trace"][i].split()[5]) for r in doc["ranks"]) for i in range(16)]
            require(tuple(t for t, n in enumerate(moved, 1) if n) == CUTS, "changed cuts")
        for a, b, delta in zip(old[name]["ranks"], trial["ranks"], fees, strict=True):
            _, before = cost(a)
            i, after = cost(b)
            # One rejected attempt followed by all four committed windows.
            require(int(after[5])-int(before[5]) == (1+len(CUTS))*delta, "retained sweep cost")
            after[5] = before[5]
            b["diagnostics"][i] = " ".join(after)
    compare_builds(old, baseline, previous, SOURCE, BINARY, DATA)


class RetainedSweeps(unittest.TestCase):
    def setUp(self):
        old = previous.DATA/"reana.json.gz"
        new = DATA/"reana.json.gz"
        self.assertEqual(sha(old), "9d7881472f1d45e64c08455f4b095f637133edc485cf880cf479867b8c5cf2fc")
        self.assertEqual(sha(new), "142c401d7198c48a301477990325b91c278b9088c937d753678dfd89bbb32c2e")
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_partial_legacy_row_cannot_set_the_cost(self):
        with self.assertRaisesRegex(ValueError, "incomplete old migration"):
            migration_cost(13712, 65, 5)

    def test_wrong_legacy_writer(self):
        record = self.old["trial-n4-r3-t2"]["ranks"][1]["diagnostics"]
        i = next(i for i, row in enumerate(record) if row.startswith("WRITE 1 2 "))
        record[i] = record[i].rsplit(" ", 1)[0] + " 64"
        with self.assertRaisesRegex(ValueError, "incomplete old migration"):
            replay(self.old, self.new)

    def test_histories_and_images(self):
        untouched = copy.deepcopy(self.new)
        replay(self.old, self.new)
        self.assertEqual(untouched, self.new)

    def test_packet_charged_to_wrong_rank(self):
        for rank, extra in [(1, 8), (2, -8)]:
            row = self.new["trial-n4-r3-t2"]["ranks"][rank]
            i, fields = cost(row)
            fields[5] = str(int(fields[5])+extra)
            row["diagnostics"][i] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "retained sweep cost"):
            replay(self.old, self.new)

    def test_missing_opening_rejection(self):
        rows = self.new["trial-n4-r8-t1"]["ranks"][0]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("RESTORED ")))
        with self.assertRaisesRegex(ValueError, "rejection clock"):
            replay(self.old, self.new)

    def test_unrelated_wave_payload_change(self):
        row = self.new["trial-n16-r8-t1"]["ranks"][3]
        i, fields = cost(row)
        fields[5] = str(int(fields[5])+1)
        row["diagnostics"][i] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "work or exchanges changed"):
            replay(self.old, self.new)


if __name__ == "__main__":
    unittest.main()
