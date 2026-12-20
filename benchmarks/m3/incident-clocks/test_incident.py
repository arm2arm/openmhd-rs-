"""Replay stored counts and reject damaged or inconsistent clock reports."""
from copy import deepcopy
import unittest

import verify_incident as v


class IncidentClocks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def read(root):
            return v.replay.load(root/"mpich.zip", "reana.json")[0]
        cls.old = read(v.faces.SECOND)["cases"]["restart8r8"]["ranks"][2]
        cls.doc = read(v.DATA)
        cls.new = cls.doc["cases"]["restart8r8"]["ranks"][2]

    def test_published_results(self):
        peaks = v.verify()
        self.assertEqual(set(peaks), {(4,4),(8,4),(8,8)})
        self.assertIn("\n".join(v.table(peaks)), (v.HERE/"README.md").read_text())
        article = v.replay.ROOT/"docs/paper/AI_NATIVE_METHODS_DRAFT.md"
        self.assertIn(v.manuscript(peaks), article.read_text())
        rechecked, magnetic = v.verify_magnetic()
        self.assertEqual(rechecked,peaks)
        self.assertIn("\n".join(v.magnetic_table(magnetic)), (v.HERE/"README.md").read_text())
        self.assertIn(v.magnetic_sentence(magnetic), article.read_text())

    def test_corrupted_potential_list(self):
        doc, _ = v.replay.load(v.FINAL/"mpich.zip","reana.json")
        row = doc["cases"]["restart8r8"]["ranks"][2]
        log = row["diagnostics"]
        i = next(i for i,s in enumerate(log) if s.startswith("POTROUTE 2 7 "))
        words = log[i].split()
        words[8] = "0"
        log[i] = " ".join(words)
        with self.assertRaisesRegex(ValueError,"storage"):
            list(v.potentials(row,2,8,8,2,14))
        del log[i]
        with self.assertRaisesRegex(ValueError,"coverage"):
            list(v.potentials(row,2,8,8,2,14))

    def test_damaged_clock(self):
        for field, failure in ((None,"coverage"), (1,"rank"), (2,"tick"),
                               (3,"global"), (4,"swept")):
            item = deepcopy(self.new)
            log = item["diagnostics"]
            i = next(i for i,s in enumerate(log) if s.startswith("FACECLOCK 2 7 "))
            if field is None:
                del log[i]
            else:
                words = log[i].split()
                words[field] = str(int(words[field])+1)
                log[i] = " ".join(words)
            with self.assertRaisesRegex(ValueError, failure):
                list(v.records(item, self.old, 2, 14))

    def test_retirement_and_receivers(self):
        for field, failure in ((3,"retained"), (7,"deliveries")):
            item = deepcopy(self.new)
            log = item["diagnostics"]
            i = next(i for i,s in enumerate(log) if s.startswith("ROUTE 2 14 "))
            words = log[i].split()
            words[field] = str(int(words[field])+1)
            log[i] = " ".join(words)
            with self.assertRaisesRegex(ValueError, failure):
                list(v.records(item, self.old, 2, 14))

    def test_missing_rollback(self):
        doc = deepcopy(self.doc)
        doc["migration"]["receipt"]["faults"][1].pop()
        with self.assertRaisesRegex(ValueError, "rollback"):
            v.migration(doc)


if __name__ == "__main__":
    unittest.main()
