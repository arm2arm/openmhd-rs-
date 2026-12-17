"""Exercise clock, ledger, source, restart and report integrity checks."""
import gzip
import json
import re
import unittest

from analyze import ARCHIVE, HERE, archive, results, sha, summarize
from replay import replay


class GravityBlocks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = archive()

    def test_build_inputs(self):
        raw = (ARCHIVE/"checks.json").read_bytes()
        self.assertEqual(sha(raw), "5becd3256d65792b008de3cc0488cd322d3d40e18fff61750efe69f98017e33b")
        m = json.loads(raw)
        self.assertEqual(m["workers"], 4)
        self.assertEqual(m["plan"], "41e7ac31a4f95198f12c0a340a1009ac9fe450fd")
        self.assertEqual(m["workspace"]["tests"], [1069, 0, 10])
        self.assertEqual(m["slurm"]["test"]["tests"], [1070, 0, 10])
        self.assertEqual(m["slurm"]["build"]["tests"], [3, 0, 0])
        self.assertEqual(len(m["workspace"]["logs"]), 3)
        for digest in m["workspace"]["logs"] + [m["workspace"]["receipt"]]:
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
        for record in m["slurm"].values():
            for field in ("log", "script"):
                self.assertRegex(record[field], r"^[0-9a-f]{64}$")

    def test_matched_histories(self):
        self.assertEqual(len(self.data), 18)
        for (name, n), (states, measurements) in self.data.items():
            contact = name.startswith("contact")
            self.assertEqual(len(states), (2 if contact else 4)*n+1)
            self.assertEqual(measurements["changed"], 40 if contact else 0)
            if contact:
                self.assertEqual(measurements["deferred"], 12)
                self.assertEqual(measurements["remap"], 0.)
            else:
                self.assertEqual([len(s.cells) for s in states[::n]], [64, 65, 64, 65, 64])
                self.assertNotEqual(measurements["remap"], 0.)
        summary = summarize(self.data)
        self.assertGreater(summary["mass"], 0)
        self.assertGreater(summary["pressure"], 0)

    def test_public_measurements(self):
        lines = (HERE/"README.md").read_text(encoding="utf-8").splitlines()
        self.assertEqual([s for s in lines if s.startswith("| ")], list(results(self.data)))

    def test_reject_damaged_record(self):
        def damage(name, pattern, column, value, reason):
            lines = gzip.decompress((ARCHIVE/(name+"-1.txt.gz")).read_bytes()).decode().splitlines()
            start = lines.index("RESUME")+1 if reason == "restart" else 0
            j = next(i for i in range(start, len(lines)) if re.match(pattern, lines[i]))
            row = lines[j].split()
            self.assertNotEqual(row[column], value)
            row[column] = value
            lines[j] = " ".join(row)
            with self.subTest(case=pattern), self.assertRaisesRegex(ValueError, reason):
                replay("\n".join(lines), name, 1)
        damage("contact", "BINS 0 G ", 3, "0", "gas bins")
        damage("contact", "BINS 0 D ", 4, "11", "particle bins")
        damage("contact", "FORCE 0 1 ", 4, "3", "masked solves")
        damage("contact", "FORCE 0 4 ", -1, "0.001", "net force")
        damage("contact", "CONTACT 0 10 ", 7, "0", "event replay")
        damage("contact", "CONTACT 0 10 ", 5, "21", "face inventory")
        damage("contact", "CONTACT 0 8 ", 3, "5.5", "event replay")
        damage("contact", "WORK 0 ", 5, "0.1", "kick work")
        damage("contact", "POTENTIAL 1 ", -1, "1.25", "potential continuity")
        damage("adaptive", "EDIT 0 ", 4, "2", "conservation during edit")
        damage("adaptive", "CELL ", 7, "-1", "cell state")
        damage("adaptive", "STATE 0 ", -1, "1", "component inventory")
        damage("boost", "FORCE ", 4, "0", "restart")


if __name__ == "__main__":
    unittest.main()
