"""Verify the stored moving geometry, physical histories and migration costs."""
import copy
import gzip
import json
from pathlib import Path
import unittest

from compact_run import require, sha
from rollback_rows import backup
from test_opening_support import compare_builds
import test_stencil_keys as previous

SOURCE = "57df87e8c0edc8dd6feeaef574a90a1d0e78e425"
BINARY = "9cdeef40c5e18ec3156aef86bafd210a524c13daa887b376cf1707b759384442"
DATA = (Path(__file__).resolve().parent / "../../../../../../tests/reference/m3_window_geometry").resolve() / SOURCE[:10]

# Extra application bytes received at each forced migration of this 4³
# fixture. Includes a u64 length from each other rank. These are measured
# differences by rank, not constants in the solver or network wire sizes.
PER_CUT = {
    "trial-n4-r3-t2": [16, 29552, 58056],
    "trial-n4-r8-t1": [56, 18576, 37120, 50880, 50296, 75728, 60456, 34080],
}
CUTS = (2, 6, 10, 14)


def cost(record):
    index, = (i for i, line in enumerate(record["diagnostics"]) if line.startswith("COST "))
    fields = record["diagnostics"][index].split()
    require(len(fields) == 6 and int(fields[5]) >= 0, "missing rank cost")
    return index, fields


def replay(old, new):
    # All fields except this independently measured increment must still
    # compare exactly. Never change the original evidence or the comparator.
    baseline = copy.deepcopy(new)
    for name, charges in PER_CUT.items():
        trial = baseline[name]
        for doc in (old[name], trial):
            backup(doc)
            moved = [sum(int(r["trace"][i].split()[5]) for r in doc["ranks"]) for i in range(16)]
            require(tuple(t for t, n in enumerate(moved, 1) if n) == CUTS, "changed cuts")
        for a, b, delta in zip(old[name]["ranks"], trial["ranks"], charges, strict=True):
            _, before = cost(a)
            i, after = cost(b)
            # One rejected attempt followed by all four committed windows.
            require(int(after[5])-int(before[5]) == (1+len(CUTS))*delta, "proof transfer cost")
            after[5] = before[5]
            b["diagnostics"][i] = " ".join(after)
    compare_builds(old, baseline, previous, SOURCE, BINARY, DATA)


class OpeningGeometry(unittest.TestCase):
    def setUp(self):
        old = previous.DATA/"reana.json.gz"
        new = DATA/"reana.json.gz"
        self.assertEqual(sha(old), "111b5b887b346bfdd71c366ea823802eef32d2c844638e593a97459f8d18b69d")
        self.assertEqual(sha(new), "9d7881472f1d45e64c08455f4b095f637133edc485cf880cf479867b8c5cf2fc")
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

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
        with self.assertRaisesRegex(ValueError, "proof transfer cost"):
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
