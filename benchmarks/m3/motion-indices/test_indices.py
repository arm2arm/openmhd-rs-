"""Regression and damaged-receipt controls for the motion index."""
from copy import deepcopy
import unittest

import verify_indices as v


class MotionIndices(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def read(path):
            data, _ = v.clocks.replay.load(path/"mpich.zip", "reana.json")
            return data["cases"]["restart8r8"]["ranks"][2]
        cls.old = read(v.clocks.OTHER)
        cls.new = read(v.DATA)

    def test_published_comparison(self):
        results = v.verify()
        self.assertEqual(set(results), {(4,4),(8,4),(8,8)})
        self.assertIn("\n".join(v.table(results)), (v.HERE/"README.md").read_text())

    def test_half_open_word(self):
        self.assertEqual([v.payload(k,33) for k in (0,1,3,4,5,32,33)], [0,4,12,16,16,16,0])
        with self.assertRaisesRegex(ValueError, "range"):
            v.payload(34,33)

    def test_wrong_rank_or_size(self):
        for field, failure in ((1,"rank"),(2,"tick"),(3,"shape"),(4,"shape"),
                               (5,"cell index"),(6,"face index")):
            row = deepcopy(self.new)
            log = row["diagnostics"]
            i = next(i for i,s in enumerate(log) if s.startswith("ORDINALS 2 7 "))
            words = log[i].split()
            words[field] = str(int(words[field])+1)
            log[i] = " ".join(words)
            with self.assertRaisesRegex(ValueError,failure):
                list(v.indices(row,self.old,2,8,14))

    def test_duplicate_or_missing(self):
        for tag, reason in (("ORDINALS","coverage"),("SCALAR","SCALAR"),
                            ("FLUXJOBS","FLUXJOBS"),("SAMPLES","SAMPLES")):
            for repeat in (False,True):
                row = deepcopy(self.new)
                log = row["diagnostics"]
                i = next(i for i,s in enumerate(log) if s.startswith(tag+" "))
                if repeat:
                    log.append(log[i])
                else:
                    log.pop(i)
                with self.assertRaisesRegex(ValueError,reason):
                    list(v.indices(row,self.old,2,8,14))


if __name__ == "__main__":
    unittest.main()
