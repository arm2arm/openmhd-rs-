import math
import struct
import unittest

from oblique_wave import END
from review_boost import compare_snapshot, deforming_pair, undo_boost


BOOST = (10., 7., -3.)


def cells(time=END):
    a = [0.]*35
    a[:3] = [.875,.30,.125]
    a[3:7] = [.01,-.02,.03,.125]
    a[7:12] = [.125,.0125,.025,.0375,.1]
    a[16:21] = [.22,.50,.61,1.,.1]
    q = a[7:12]
    b = a.copy()
    b[8:11] = [p+q[0]*u for p,u in zip(q[1:4],BOOST)]
    b[11] = q[4] + sum(p*u for p,u in zip(q[1:4],BOOST)) + q[0]*sum(u*u for u in BOOST)/2
    lift = [x+u*time for x,u in zip(a[:3],BOOST)]
    b[:3] = [v%1. for v in lift]
    return {"id": ((0,0,0),a)}, {"id": (tuple(map(math.floor,lift)),b)}


class BoostPairTests(unittest.TestCase):
    def test_deboosts_moving_cells_pressure_and_conserved_energy(self):
        base, shifted = cells()
        self.assertNotEqual(base["id"][0], shifted["id"][0])
        for x,y in zip(undo_boost(shifted["id"][1][7:12],BOOST),base["id"][1][7:12]):
            self.assertAlmostEqual(x,y,places=14)
        result = compare_snapshot(base,shifted,END,BOOST,1)
        self.assertTrue(result["geometry_passed"])
        self.assertTrue(result["state_passed"])
        self.assertLess(result["maximum_normalized_L1"],1e-13)

    def test_correct_geometry_does_not_hide_pressure_or_magnetic_changes(self):
        for index in (20,17):
            with self.subTest(index=index):
                base, shifted = cells()
                shifted["id"][1][index] += 1e-5
                result = compare_snapshot(base,shifted,END,BOOST,1)
                self.assertTrue(result["geometry_passed"])
                self.assertFalse(result["state_passed"])

    def test_wrong_winding_keeps_state_comparison_but_fails_geometry(self):
        base, shifted = cells()
        winding, values = shifted["id"]
        shifted["id"] = ((winding[0]-1,*winding[1:]),values)
        result = compare_snapshot(base,shifted,END,BOOST,1)
        self.assertTrue(result["state_passed"])
        self.assertFalse(result["geometry_passed"])

    def test_deforming_window_matches_only_complete_physical_endpoints(self):
        case = dict(wave="standing", mesh="regular", motion="deforming", n=8, window=1,
                    event_level=8, cap_count=128, source="source", binary="binary", catalog_sha256="catalog")
        stop = END / case["cap_count"]
        end = dict(time=stop, volume_mean_B=[1., 0., 0.])
        report = dict(schema="m2c-oblique-metric-checkpoint-review-v1", passed=True,
                      initial=dict(end, time=0.), final=end, checkpoint=dict(time=stop),
                      intervals=256, ledgers=[{"ledger": {"born": 1}}] * 256,
                      compulsory_face_samples=1, raw_sha256="raw")

        def endpoint(time, shifted):
            winding, values = cells(time)[shifted]["id"]
            return [" ".join(["CELL", f"{owner:032x}", *map(str, winding),
                              *(struct.pack(">d", v).hex() for v in values)])
                    for owner in range(512)]

        base = dict(report, case=case, workflow="c72cd99e-2d19-4a14-9f62-2cb09a58b0f1",
                    boost_endpoints=[endpoint(0., 0), endpoint(stop, 0)])
        boost = dict(report, case=dict(case, boost=2), workflow="69ae473a-16a7-42ba-bfbb-9291ac02e13b",
                     boost_endpoints=[endpoint(0., 1), endpoint(stop, 1)])
        self.assertTrue(deforming_pair(base, boost)["passed"])
        with self.assertRaisesRegex(ValueError, "complete independently reviewed"):
            deforming_pair(base, dict(boost, checkpoint=dict(time=stop / 2)))
        with self.assertRaisesRegex(ValueError, "complete endpoint owner inventory"):
            deforming_pair(base, dict(boost, boost_endpoints=[endpoint(0., 1), endpoint(stop, 1)[:-1]]))

        def split(report, index, mode="metric-event-split-boost-checkpoint"):
            args = [mode, "standing", "catalog.txt", "4", "128", "8",
                    str(index), "checkpoint.bin"]
            return dict(report, case=dict(report["case"], threads=4, boost=index, args=args))

        self.assertTrue(deforming_pair(split(base, 0), split(boost, 2))["passed"])
        with self.assertRaisesRegex(ValueError, "same split B01 profile"):
            deforming_pair(split(base, 1), split(boost, 2))
        with self.assertRaisesRegex(ValueError, "same original first-window profile"):
            deforming_pair(base, split(boost, 2))
        resolved = "metric-event-split-resolved-face-checkpoint"
        self.assertTrue(deforming_pair(split(base, 0, resolved), split(boost, 2, resolved))["passed"])
        with self.assertRaisesRegex(ValueError, "same split B01 profile"):
            deforming_pair(split(base, 0), split(boost, 2, resolved))

        def resume(report, index, parent, endpoint_sha, mode="metric-event-split-resolved-face-resume"):
            args = [mode, "standing", "catalog.txt",
                    "4", "128", "8", str(index), "parent.bin", "checkpoint.bin"]
            return dict(
                report,
                case=dict(report["case"], threads=4, window=2, boost=index, args=args, parent_sha256=parent),
                parent_sha256=parent, initial=dict(end, time=stop), final=dict(end, time=2 * stop),
                checkpoint=dict(window=2, level=8, time=2 * stop, sha256=endpoint_sha),
                clock=dict(start=stop, end=2 * stop), boost_endpoints=[endpoint(stop, index != 0),
                                                                     endpoint(2 * stop, index != 0)],
                ledgers=[{"ledger": {"born": 0}}] * 256, compulsory_face_samples=0,
            )

        resumed_base = resume(base, 0, "a" * 64, "b" * 64)
        resumed_boost = resume(boost, 2, "c" * 64, "d" * 64)
        paired = deforming_pair(resumed_base, resumed_boost)
        self.assertTrue(paired["passed"])
        self.assertEqual([row["time"] for row in paired["snapshots"]], [stop, 2 * stop])
        self.assertEqual(paired["parent_sha256"], ["a" * 64, "c" * 64])
        limiters_mode = "metric-event-split-resolved-limiters-resume"
        limiters_base = resume(base, 0, "a" * 64, "b" * 64, limiters_mode)
        limiters_boost = resume(boost, 2, "c" * 64, "d" * 64, limiters_mode)
        self.assertEqual(deforming_pair(limiters_base, limiters_boost), paired)
        with self.assertRaisesRegex(ValueError, "same split B01 profile"):
            deforming_pair(limiters_base, resumed_boost)
        slurm_base = dict(resumed_base, workflow="slurm/910001")
        slurm_boost = dict(resumed_boost, workflow="slurm/910009")
        slurm_pair = deforming_pair(slurm_base, slurm_boost)
        self.assertEqual(slurm_pair, dict(paired, native_workflows=["slurm/910001", "slurm/910009"]))
        with self.assertRaisesRegex(ValueError, "same deforming wave"):
            deforming_pair(slurm_base, dict(slurm_boost, workflow=slurm_base["workflow"]))
        for invalid in ("slurm/0", "slurm/0910009", "slurm/+910009", "slurm/５２９", "slurm/910009.1"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                deforming_pair(slurm_base, dict(slurm_boost, workflow=invalid))
        with self.assertRaisesRegex(ValueError, "same reviewed parent, clock"):
            deforming_pair(resumed_base, dict(resumed_boost, parent_sha256="a" * 64))
