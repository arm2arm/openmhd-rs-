"""Exercise the published moving-cover comparison and its failure checks."""
from copy import deepcopy
import unittest

import verify_cover as v


class SweptCover(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.images = v.replay.load(v.DATA/"mpich.zip","reana.json")

    def test_registered_comparison(self):
        rows = v.verify()
        report = (v.HERE/"README.md").read_text()
        self.assertIn("\n".join(v.tables(rows)), report)
        self.assertIn("\n".join(v.paired_table()), report)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[1][2:5], rows[2][2:5])

    def change(self, name, tag, change, reason):
        d = deepcopy(self.doc)
        rows = d["cases"][name]["ranks"][-1]["diagnostics"]
        i = next(i for i,s in enumerate(rows) if s.startswith(tag+" 3 3 "))
        row = rows.pop(i).split()
        if change is not None:
            change(row)
            rows.insert(i," ".join(row))
        with self.assertRaisesRegex(ValueError,reason):
            v.compare(d,self.images)

    def test_missing_path(self):
        self.change("restart8","PATHSITES",None,"PATHSITES coverage")

    def test_wrong_rank(self):
        self.change("restart8","PATHSITES",lambda r:r.__setitem__(1,"2"),"PATHSITES coverage")

    def test_timing_without_stencil(self):
        self.change("restart8","WINDOW",None,"WINDOW coverage")

    def test_skipped_owners(self):
        self.change("restart4","PATHSITES",lambda r:r.__setitem__(3,"0"),"swept site counts")

    def test_more_than_broad(self):
        self.change("restart8","PATHSITES",lambda r:r.__setitem__(5,str(int(r[4])+1)),
                    "swept site counts")

    def test_bad_path_population(self):
        self.change("control4","WINDOW",lambda r:r.__setitem__(7,"0"),"proof population")

    def test_bad_timer(self):
        self.change("restart8","WINDOW",lambda r:r.__setitem__(-1,"nan"),"path times")

    def test_altered_slope_count(self):
        self.change("restart4","LIMITED",lambda r:r.__setitem__(5,str(int(r[5])+1)),
                    "global limiter delivery")

    def test_edit_checkpoint(self):
        b = self.images.copy()
        b["restart8r8"] = b["serial4"]
        with self.assertRaisesRegex(ValueError,"stored bytes"):
            v.compare(self.doc,b)

    def test_claimed_rollback(self):
        d = deepcopy(self.doc)
        d["cases"]["fault4"]["faults"][0].pop()
        with self.assertRaisesRegex(ValueError,"rollback"):
            v.compare(d,self.images)

    def test_repeated_allocation(self):
        d = deepcopy(self.doc)
        d["workflows"]["control4"] = d["workflows"]["restart4"]
        with self.assertRaisesRegex(ValueError,"unique allocation"):
            v.compare(d,self.images)


if __name__ == "__main__":
    unittest.main()
