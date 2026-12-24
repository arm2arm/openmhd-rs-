"""Verify the comparison and demonstrate that damaged inventories fail."""
from copy import deepcopy
import unittest

import verify_gas as v


class GasChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def read(root):
            doc,_ = v.replay.load(root/"mpich.zip","reana.json")
            return doc["cases"]["restart8r8"]["ranks"][2]
        cls.old = read(v.clocks.FINAL)
        cls.new = read(v.DATA)

    def test_published_comparison(self):
        peaks = v.verify()
        self.assertEqual(set(peaks), {(4,4),(8,4),(8,8)})
        self.assertIn("\n".join(v.table(peaks)), (v.HERE/"README.md").read_text())

    def test_missing_and_damaged_routes(self):
        for kind in ("FIELD","GAS"):
            for field,failure in ((None,"coverage"), (1,"delivery"), (2,"delivery"),
                                  (6,"delivery"), (8,"capacity"), (9,"capacity")):
                new = deepcopy(self.new)
                log = new["diagnostics"]
                i = next(i for i,s in enumerate(log) if s.startswith(kind+"ROUTE 2 7 "))
                if field is None:
                    del log[i]
                else:
                    words = log[i].split()
                    words[field] = str(int(words[field])+1)
                    log[i] = " ".join(words)
                with self.assertRaisesRegex(ValueError,failure):
                    list(v.records(self.old,new,2,8,8,2,14,kind))

    def test_changed_predecessor(self):
        old = deepcopy(self.old)
        log = old["diagnostics"]
        i = next(i for i,s in enumerate(log) if s.startswith("FIELD 2 7 "))
        words = log[i].split()
        words[6] = str(int(words[6])+1)
        log[i] = " ".join(words)
        with self.assertRaisesRegex(ValueError,"predecessor"):
            list(v.records(old,self.new,2,8,8,2,14,"FIELD"))


if __name__ == "__main__":
    unittest.main()
