"""Regression and damaged-receipt controls for direct moving faces."""
from copy import deepcopy
import unittest
import json

import verify_faces as v


class PeerFaces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def read(path):
            data, _ = v.clocks.replay.load(path/"mpich.zip", "reana.json")
            return data["cases"]["restart8r8"]["ranks"][2]
        cls.old = read(v.indices.DATA)
        cls.new = read(v.DATA)

    def test_published_comparison(self):
        results = v.verify()
        self.assertEqual(set(results), {(4,4),(8,4),(8,8)})
        self.assertIn("\n".join(v.table(results)), (v.HERE/"README.md").read_text())

        article = v.clocks.replay.ROOT/"docs/paper/AI_NATIVE_METHODS_DRAFT.md"
        self.assertIn(v.manuscript(results, v.durations()), article.read_text())

    def test_published_timings(self):
        times = v.durations()
        self.assertIn("\n".join(v.timing_table(times)), (v.HERE/"README.md").read_text())

    def test_unbalanced_or_truncated_rounds(self):
        rows = json.loads((v.SECOND/"magnetic.json").read_bytes())["timings"]
        with self.assertRaisesRegex(ValueError,"coverage"):
            v.paired(rows[1:])
        rows[0],rows[1] = rows[1],rows[0]
        with self.assertRaisesRegex(ValueError,"order"):
            v.paired(rows)
        rows[0],rows[1] = rows[1],rows[0]
        rows[2][-1] = 0
        with self.assertRaisesRegex(ValueError,"elapsed"):
            v.paired(rows)

    def test_missing_and_changed_record(self):
        for field, failure in ((None,"coverage"), (1,"rank"), (2,"tick"),
                               (3,"changed"), (4,"changed"), (5,"changed"),
                               (6,"changed"), (7,"changed"), (8,"storage"), (9,"storage")):
            row = deepcopy(self.new)
            log = row["diagnostics"]
            i = next(i for i,s in enumerate(log) if s.startswith("FACEROUTE 2 7 "))
            if field is None:
                del log[i]
            else:
                words = log[i].split()
                words[field] = str(int(words[field])+1)
                log[i] = " ".join(words)
            with self.assertRaisesRegex(ValueError, failure):
                list(v.records(row, self.old, 2, 8, 14))

    def test_changed_predecessor(self):
        old = deepcopy(self.old)
        log = old["diagnostics"]
        i = next(i for i,s in enumerate(log) if s.startswith("ROUTE 2 7 "))
        words = log[i].split()
        words[5] = str(int(words[5])+1)
        log[i] = " ".join(words)
        with self.assertRaisesRegex(ValueError, "changed"):
            list(v.records(self.new, old, 2, 8, 14))

    def test_mismatched_peers(self):
        a = (2,1,1,0,1,0,0)
        b = (2,1,1,1,0,0,0)
        v.balance([a,b])
        with self.assertRaisesRegex(ValueError,"remote balance"):
            v.balance([a,a])
        with self.assertRaisesRegex(ValueError,"face coverage"):
            v.balance([a])


if __name__ == "__main__":
    unittest.main()
