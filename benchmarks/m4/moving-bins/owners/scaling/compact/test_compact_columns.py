"""Check compressed transfers, closing-cut reuse and mixed-clock restarts."""
import gzip
import json
import unittest

from compact_columns import audit
from compact_run import require, sha
import plane_rows
import test_stencil_open as previous
from test_opening_support import compare_builds

SOURCE = "9caf39307f60b6fe57b32f9d0e306c9d47d621db"
BINARY = "3ba5da8dc4a59aae22878a567c0b220dc5045e1baffa864d4c9761bda6de9989"
RUNNER = "6e9ccbf54bf1c85b2283741c6819145b481235bb0534ffbfcfb4353f793188c8"
DATA = previous.DATA.parents[1] / "m3_compact_columns" / SOURCE[:10]


def replay(old, new):
    require(set(old) == set(new), "missing case")
    left, right = {}, {}
    for key in old:
        a, b = old[key], new[key]
        if key.startswith(("trial-n4-", "prefix-n4-", "restart-n4-")):
            offset = 2 if key.startswith("restart") else 0
            count = 2 if key.startswith("prefix") else 16 - offset
            a, b, (drift, opened, retry) = audit(a, b, offset, count)
            require(drift > 0 and (opened > 0) == (count > 2), "missing savings")
            require((retry > 0) == (count == 16 and len(a["ranks"]) in (3, 8)),
                    "rejection savings")
        left[key] = plane_rows.without_timing(a)
        right[key] = plane_rows.without_timing(b)
    compare_builds(left, right, previous, SOURCE, BINARY, DATA,
                   runner=RUNNER, control_runner=previous.RUNNER)


class CompactColumns(unittest.TestCase):
    def setUp(self):
        old = previous.DATA / "reana.json.gz"
        new = DATA / "reana.json.gz"
        self.assertEqual(sha(old), "d38d140cf0aebe21a57639c55da9044991b56571ad795a8325d0e10f671846a2")
        self.assertEqual(sha(new), "82a7433cd24abf31ae84e132e25e7e779efd2a7513a768e104f712b2884e3571")
        self.assertEqual(sha(DATA / "column_case.py.txt"), RUNNER)
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_histories_and_checkpoints(self):
        replay(self.old, self.new)

    def test_resume_reuses_after_first_close(self):
        key = "restart-n4-r4-t2"
        rows = self.new[key]["ranks"][0]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("OPENMATRIX 0 3 ")))
        with self.assertRaisesRegex(ValueError, "OPENMATRIX clock"):
            audit(self.old[key], self.new[key], 2, 14)

    def test_corrupted_records_including_retry(self):
        key = "trial-n4-r3-t2"
        rows = self.new[key]["ranks"][1]["diagnostics"]
        for tag, column, why in [
                ("OPENMATRIX 1 5", 3, "unnecessary opening"),
                ("OPENMATRIX 1 5", 4, "missing transpose"),
                ("OPENMATRIX 1 5", 6, "step receive delta"),
                ("OPENMATRIX 1 5", -1, "unnecessary opening"),
                ("OPENROWS 1 5", 4, "opening ownership"),
                ("COLUMNS 1 5", 3, "coefficient count"),
                ("COLUMNS 1 6", 4, "coefficient count"),
                ("COLUMNS 1 1", -1, "column length"),
                ("ROUTE 1 5", -1, "route or output changed"),
                ("ROUTE 1 5", -2, "step receive delta"),
                ("ROUTE 1 8", -2, "step receive delta"),
                ("COST 1", -1, "total receive delta")]:
            with self.subTest(tag=tag, column=column):
                j = next(i for i, s in enumerate(rows) if s.startswith(tag + " "))
                before = rows[j]
                words = before.split()
                words[column] = str(int(words[column])+1)
                rows[j] = " ".join(words)
                with self.assertRaisesRegex(ValueError, why):
                    audit(self.old[key], self.new[key])
                rows[j] = before

    def test_extra_opening_on_prescribed_wave(self):
        key = "trial-n8-r4-t2"
        self.new[key]["ranks"][0]["diagnostics"].append("OPENMATRIX 0 5 1 42 45 12 3 0 0 0")
        with self.assertRaisesRegex(ValueError, "work or exchanges changed"):
            replay(self.old, self.new)


class SlurmColumns(unittest.TestCase):
    def test_rejection_and_retry_over_migration(self):
        root = DATA / "slurm/5572"
        manifest = root / "verified.sha256"
        self.assertEqual(sha(manifest), "f02d8899493c8eb43f28c43f383d6ba274b4de121c7efca72cfa0c9626fa8adc")
        lines = []
        for rank, (old, new) in enumerate([(165, 206), (166, 204), (196, 191), (282, 199)]):
            p = root / f"rank-{rank}.txt"
            lines.append(f"{sha(p)}  fault-5572/{p.name}")
            self.assertEqual(p.read_text().splitlines(), [
                f"COLUMNFAULTS {rank} order clock value missing retry",
                f"STENCILFAULTS {rank} gas potential limit rank flow retry {old} {new} 20 537",
                f"LLOYDFAULTS {rank} checksum missing owner generation receipt witness rollback retry"])
        self.assertEqual(lines, manifest.read_text().splitlines())


if __name__ == "__main__":
    unittest.main()
