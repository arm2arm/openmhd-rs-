"""Check the signed flux digests against the earlier 15-case MPI campaign."""
from copy import deepcopy
import unittest

from close_archive import Archive, OwnerComparison, PAIRS, ROOT, rows
from close_tensors import audit
import test_close_tensors as baseline

SOURCE = "f4fd13b94225109d8169d94f65f31810b6e42cd1"
BINARY = "ee22da3a360f4772c7c653fca88ff339c9986966dd885d5dad7868054db6e56d"
FAULT = "3aa5c840c9a33511de10b23a57efd29f85d438b6a4922fecbd2b44b8717279ab"
RUNNER = "41ff80c1cc0563bfabda272ec4af95e1310409ca1d0a438cf05644beb13e51fc"
ARCHIVE = "aebd22d603b28efbae08c340508fce6b4fd7e595f75103823382d0bd6ba6b74d"
DATA = ROOT / "m3_flux_delivery" / SOURCE[:10]


class FluxDelivery(OwnerComparison, unittest.TestCase):
    current = Archive(DATA, BINARY, ARCHIVE)
    previous = Archive(baseline.DATA, baseline.BINARY, baseline.ARCHIVE)
    source = SOURCE
    runner = RUNNER
    runner_name = "tensor_case.py.txt"
    fault_binary = FAULT

    def history_pairs(self):
        # Both routes, the serial controls and the changed-rank restart
        # should retain every work count and ordered physical diagnostic.
        for label in sorted(self.cases):
            if self.cases[label]["case"]["mode"] != "fault":
                yield label, label

    def test_flux_rejection_and_recovery(self):
        label = "fault-n4-r4-t1"
        expected = deepcopy(self.earlier[label]["faults"])
        self.assertEqual(len(expected), 4)
        for i, events in enumerate(expected):
            self.assertEqual(events[2], f"TENSORFAULTS {i} finite missing rollback retry common")
            events[2] += " flux"
        self.assertEqual(self.cases[label]["faults"], expected)
        restart = self.cases["restart-n4-r4-t2"]
        self.assertEqual(restart["case"]["parent"], self.cases["prefix-n4-r2-t1"]["checkpoint"])
        resume = [row for rank in restart["ranks"] for row in rows(rank, "trace", "RESUME")]
        self.assertEqual([int(x[1]) for x in resume], list(range(4)))
        self.assertEqual(sum(int(x[2]) for x in resume), 64)
        self.assertEqual(sum(int(x[3]) for x in resume), 32)

    def test_unchanged_application_traffic(self):
        self.assertEqual(len(list(self.history_pairs())), 14)
        for n, r, w in PAIRS:
            with self.subTest(side=n, ranks=r, workers=w):
                def report(cases):
                    return audit(cases[f"prior-n{n}-r{r}-t{w}"], cases[f"trial-n{n}-r{r}-t{w}"])

                self.assertEqual(report(self.cases), report(self.earlier))


if __name__ == "__main__":
    unittest.main()
