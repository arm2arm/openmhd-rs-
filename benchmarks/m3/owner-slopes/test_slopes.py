"""An edited or incomplete delivery must fail the independent replay."""
from copy import deepcopy
import unittest

import verify_slopes as v


class OwnerSlopes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.images = v.replay.load(v.DATA/"mpich.zip","reana.json")

    def change_pair(self, change, reason):
        import json
        rows = json.loads((v.DATA/"pairs.json").read_bytes())
        change(rows[0]["results"])
        with self.assertRaisesRegex(ValueError, reason):
            list(v.timing(self.doc, rows, v.sha((v.HERE/"pair.py").read_bytes())))

    def test_paired_comparison(self):
        self.assertIn("\n".join(v.paired_table()), (v.HERE/"README.md").read_text())

    def test_reversed_timing(self):
        self.change_pair(lambda pair: pair.reverse(), "timing order")

    def test_timing_without_science(self):
        self.change_pair(lambda pair: pair[0].update(stamp=""), "timing diagnostics")

    def test_drop_timing_rank(self):
        self.change_pair(lambda pair: pair[1]["cost"].pop(), "timing coverage")

    def test_registered_comparison(self):
        results = v.verify()
        self.assertIn("\n".join(v.tables(results)), (v.HERE/"README.md").read_text())
        self.assertLess(results["restart8r8"]["fits"], results["control8r8"]["fits"])

    def change(self, name, tag, change, reason):
        d = deepcopy(self.doc)
        rows = d["cases"][name]["ranks"][-1]["diagnostics"]
        i = next(i for i,s in enumerate(rows) if s.startswith(tag+" "))
        row = rows.pop(i).split()
        if change is not None:
            change(row)
            rows.insert(i," ".join(row))
        with self.assertRaisesRegex(ValueError,reason):
            v.compare(d,self.images)

    def test_missing_limiter_after_restart(self):
        self.change("restart4","LIMITED",None,"LIMITED rank or step")

    def test_missing_limiter_on_reopening(self):
        self.change("restart8r8","OPENLIMITED",None,"OPENLIMITED rank or step")

    def test_unreported_reuse(self):
        self.change("restart8", "REUSEFITS", None, "REUSEFITS rank or step")

    def test_wrong_row_count(self):
        self.change("restart8r8", "REUSEFITS", lambda r: r.__setitem__(3,"0"),
                    "reused fit coverage")

    def test_omitted_sample_work(self):
        self.change("restart4", "SAMPLES", None, "SAMPLES rank or step")

    def test_unmatched_surface(self):
        self.change("restart8", "SAMPLES", lambda r: r.__setitem__(3,"0"),
                    "incident rate faces")

    def test_impossible_peak(self):
        self.change("restart8r8", "SAMPLES", lambda r: r.__setitem__(8,str(int(r[7])+1)),
                    "sample work")

    def test_changed_refresh(self):
        self.change("restart4", "OPENSAMPLES", lambda r: r.__setitem__(4,"1"),
                    "refreshed sample coverage")

    def test_wrong_owner(self):
        self.change("prefix4","LIMITED",lambda r:r.__setitem__(1,"0"),"LIMITED rank or step")

    def test_unbalanced_transfers(self):
        def extra(r):
            r[5]=str(int(r[5])+1)
        self.change("restart8","LIMITED",extra,"global limiter delivery")

    def test_remote_count(self):
        def missing(r):
            r[6]=str(int(r[6])+1)
        self.change("restart4","LIMITED",missing,"limiter coverage")

    def test_second_ring(self):
        def extra(r):
            r[4]=str(int(r[4])+1)
        self.change("restart8r8","FITS",extra,"second ring retained|fit coverage")

    def test_wrong_pending_file(self):
        d = deepcopy(self.doc)
        d["cases"]["control4"]["case"]["parent"] = "0"*64
        with self.assertRaisesRegex(ValueError,"pending input"):
            v.compare(d,self.images)

    def test_shared_baseline(self):
        d = deepcopy(self.doc)
        d["cases"]["control8r8"]["ranks"][0]["diagnostics"].append("LIMITED 0 1 1 2 0 1")
        with self.assertRaisesRegex(ValueError,"LIMITED rank or step"):
            v.compare(d,self.images)

    def test_missing_collective_failure(self):
        d = deepcopy(self.doc)
        d["cases"]["fault4"]["faults"][-1].remove(
            "SLOPEFAULTS 3 finite missing close opening rollback retry")
        with self.assertRaisesRegex(ValueError,"collective failure and retry"):
            v.compare(d,self.images)

    def test_changed_checkpoint(self):
        images = self.images.copy()
        images["restart8"] = self.images["serial4"]
        with self.assertRaisesRegex(ValueError,"stored bytes"):
            v.compare(self.doc,images)

    def test_reused_workflow(self):
        d = deepcopy(self.doc)
        d["workflows"]["control8"] = d["workflows"]["restart8"]
        with self.assertRaisesRegex(ValueError,"independent allocations"):
            v.compare(d,self.images)


if __name__ == "__main__":
    unittest.main()
