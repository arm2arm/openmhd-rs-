"""Exercise clock coverage, votes, routing and scientific identity."""
from copy import deepcopy
import json
import unittest

import verify_clock as v


class ClockCaps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.images = v.replay.load(v.DATA/"mpich.zip","reana.json")

    def test_registered_matrix(self):
        results, producers, bounds = v.verify()
        self.assertEqual(len(producers), 3)
        self.assertEqual([row[0] for row in bounds], [4,8])
        report = (v.HERE/"README.md").read_text()
        self.assertIn("\n".join(v.tables(results, producers, bounds)), report)
        self.assertEqual(len(results), 3)
        for n,r,(before,_),(after,_) in results:
            self.assertEqual(before, 3*(r-1)*(8*n**3 + 112*r))
            self.assertEqual(after, 0)

    def test_bad_recovery(self):
        for field in (1, 3, 5, 7, 9):
            jobs = json.loads((v.FAULT_DATA/"faults.json").read_bytes())
            words = jobs[1]["receipt"]["rows"][3]
            words[field] = "1" if field != 5 else str(int(words[5])+8)
            with self.assertRaisesRegex(ValueError, "veto recovery|fallback coverage"):
                v.validate_faults(jobs)

    def test_missing_fault_rank(self):
        jobs = json.loads((v.FAULT_DATA/"faults.json").read_bytes())
        jobs[0]["receipt"]["rows"].pop()
        with self.assertRaisesRegex(ValueError, "fault coverage"):
            v.validate_faults(jobs)

    def test_bad_flux_assignments(self):
        doc, _ = v.replay.load(v.OTHER/"mpich.zip","reana.json")
        for field, reason in ((1,"coverage"),(2,"coverage"),(3,"producer cut"),(4,"epoch size")):
            rows = deepcopy(doc["cases"]["restart8r8"]["ranks"])
            log = rows[3]["diagnostics"]
            i = next(i for i,s in enumerate(log) if s.startswith("FLUXJOBS 3 7 "))
            words = log[i].split()
            words[field] = str(int(words[field])+1)
            log[i] = " ".join(words)
            with self.assertRaisesRegex(ValueError,reason):
                v.assignments(rows,2,14)

    def test_repeated_allocation(self):
        with self.assertRaisesRegex(ValueError,"allocation"):
            v.crosscheck(self.doc,self.doc)

    def modify(self, mode, tag, change, reason):
        rows = deepcopy(self.doc["cases"][mode+"8r8"]["ranks"])
        log = rows[3]["diagnostics"]
        i = next(i for i,s in enumerate(log) if s.startswith(tag+" 3 7 "))
        change(log,i)
        with self.assertRaisesRegex(ValueError, reason):
            v.inventory(rows,8,mode=="restart")

    def test_lost_and_duplicate_votes(self):
        for edit in (lambda log,i: log.pop(i), lambda log,i: log.append(log[i])):
            self.modify("restart","CAPCLOCK",edit,"certification")

    def test_veto_and_stale_clock(self):
        for field in (1,2,3,4,5,6):
            def damage(log,i):
                words = log[i].split()
                words[field] = str(int(words[field])+1)
                log[i] = " ".join(words)
            self.modify("restart","CAPCLOCK",damage,"certification")

    def test_missing_opening(self):
        for tag in ("OPENROWS", "OPENLIMITED"):
            self.modify("restart",tag,lambda log,i: log.pop(i),"coverage")

    def test_changed_clock_payload(self):
        def alter(log,i):
            s = log[i].split()
            s[-1] = str(int(s[-1])+8)
            log[i] = " ".join(s)
        for mode in ("control","restart"):
            self.modify(mode,"OPENROWS",alter,"payload")

    def test_substituted_owner(self):
        def alter(log,i):
            s = log[i].split()
            s[4] = "0"
            log[i] = " ".join(s)
        self.modify("restart","OPENROWS",alter,"owners")

    def test_wrong_parent(self):
        doc = deepcopy(self.doc)
        doc["cases"]["restart4"]["case"]["parent"] = self.doc["cases"]["prefix8"]["checkpoint"]
        with self.assertRaisesRegex(ValueError,"pending input"):
            v.compare(doc,self.images)

    def test_changed_endpoint(self):
        doc = deepcopy(self.doc)
        doc["cases"]["control4"]["checkpoint"] = "0"*64
        with self.assertRaisesRegex(ValueError,"stored bytes"):
            v.compare(doc,self.images)


if __name__ == "__main__":
    unittest.main()
