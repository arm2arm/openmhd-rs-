"""Independently verify REANA face covariance routing on irregular moving meshes."""
from copy import deepcopy
import unittest

from close_archive import Archive, OwnerComparison, PAIRS, ROOT, rows
from close_tensors import audit
from stencil_open import cost
import test_close_curl as baseline


SOURCE = "ddccbb3f8a2278d144b9b8a7e915b50c9308d580"
BINARY = "79e6c95a00b773d92ab485f939350fa0da2c37c8d271187959f7bf1d1643ffe3"
FAULT = "4d46a50cfb3a92d40be73a0c6e7d06d057c755649f11facb239e370315ca229a"
RUNNER = "993ac47dfca82e4107831f0ca1019c30559bf1a3adcd92d6631e7d0deea37cd1"
ARCHIVE = "049f592386f1fd5cba296eecbfafa4dd7edd06f306f2e4b1a8619525d9cde07c"
DATA = ROOT / "m3_owner_close_tensors" / SOURCE[:10]


class CloseTensors(OwnerComparison, unittest.TestCase):
    current = Archive(DATA, BINARY, ARCHIVE)
    previous = Archive(baseline.DATA, baseline.BINARY, baseline.ARCHIVE)
    source = SOURCE
    runner = RUNNER
    runner_name = "tensor_case.py.txt"
    fault_binary = FAULT

    def test_all_closures_and_bytes(self):
        # Expected values from the previous build's interior subscriptions.
        # Full, incident, retained, imported, publication and transfer bytes
        # at one close, then the total reduction over all sixteen ticks.
        expected = {
            (4, 3): (1611, 747, 813, 66, 95088, 4178, 193792),
            (4, 4): (2148, 809, 896, 87, 142632, 5631, 293232),
            (4, 8): (4296, 903, 1118, 215, 332808, 14431, 679040),
            (8, 4): (16244, 5240, 6147, 907, 1101576, 52371, 2178384),
            (8, 8): (32488, 5732, 7663, 1931, 2570344, 112243, 5122720),
        }

        def traffic(case):
            return sum(cost(r["diagnostics"], i) for i, r in enumerate(case["ranks"]))

        for n, r, w in PAIRS:
            with self.subTest(cells=n**3, ranks=r):
                prior, trial = [self.cases[f"{m}-n{n}-r{r}-t{w}"] for m in ("prior", "trial")]
                result = audit(prior, trial)
                self.assertEqual(list(result), [4, 8, 12, 16])
                self.assertEqual(traffic(prior)-traffic(trial), expected[n, r][-1])
                for group in result.values():
                    self.assertEqual(group, expected[n, r][:-1])
                restored = [x for rank in trial["ranks"]
                            for x in rows(rank, "diagnostics", "RESTORED")]
                if n == 4 and r in (3, 8):
                    self.assertEqual([int(x[1]) for x in restored], list(range(r)))
                    pending, sent, got, moved = map(sum, zip(
                        *(list(map(int, x[2:])) for x in restored), strict=True))
                    self.assertEqual((pending, sent, moved), (32, got, 11 if r == 3 else 20))
                else:
                    self.assertEqual(restored, [])

    def test_restart_and_fault_recovery(self):
        restart = self.cases["restart-n4-r4-t2"]
        self.assertEqual(restart["case"]["parent"], self.cases["prefix-n4-r2-t1"]["checkpoint"])
        resume = [row for rank in restart["ranks"] for row in rows(rank, "trace", "RESUME")]
        self.assertEqual([int(x[1]) for x in resume], list(range(4)))
        self.assertEqual(sum(int(x[2]) for x in resume), 64)
        self.assertEqual(sum(int(x[3]) for x in resume), 32)
        faults = self.cases["fault-n4-r4-t1"]["faults"]
        expected = deepcopy(self.earlier["fault-n4-r4-t1"]["faults"])
        for i in range(4):
            expected[i].insert(2, f"TENSORFAULTS {i} finite missing rollback retry common")
        self.assertEqual(faults, expected)

    def test_reject_inconsistent_receipts(self):
        old = self.cases["prior-n4-r4-t2"]
        for tag, column, why in [
                ("TENSORS 0 4", 3, "previous drift"),
                ("TENSORS 0 8", 4, "previous drift"),
                ("TENSORS 0 12", 5, "previous drift"),
                ("TENSORS 0 16", 6, "previous drift"),
                ("TENSORS 0 3", 3, "interior delivery"),
                ("PAIRING 0 4", 4, "clipping or ownership"),
                ("PAIRING 0 8", 9, "publication bytes"),
                ("PAIRING 0 12", 10, "publication bytes"),
                ("POLYGONS 0 16", 3, "face coverage"),
                ("PLANES 0 4", 3, "face coverage"),
                ("CLOSECURL 0 4", 3, "face coverage"),
                ("CLOSEMATRIX 0 4", 8, "divergence, work or exchanges changed"),
                ("ROUTE 0 4", -2, "step receive delta"),
                ("ROUTE 0 5", -2, "step receive delta"),
                ("COST 0", -1, "total receive delta"),
                ("COST 0", -2, "divergence, work or exchanges changed")]:
            with self.subTest(tag=tag, column=column):
                trial = deepcopy(self.cases["trial-n4-r4-t2"])
                lines = trial["ranks"][0]["diagnostics"]
                j = next(i for i, s in enumerate(lines) if s.startswith(tag+" "))
                fields = lines[j].split()
                fields[column] = str(int(fields[column])+1)
                lines[j] = " ".join(fields)
                with self.assertRaisesRegex(ValueError, why):
                    audit(old, trial)
        trial = deepcopy(self.cases["trial-n4-r4-t2"])
        lines = trial["ranks"][0]["diagnostics"]
        lines.remove(next(s for s in lines if s.startswith("TENSORS 0 8 ")))
        with self.assertRaisesRegex(ValueError, "TENSORS clock"):
            audit(old, trial)


if __name__ == "__main__":
    unittest.main()
