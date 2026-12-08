"""Controls for the C03 campaign runner, segment plan and boost comparison."""

import importlib.util
import json
from pathlib import Path
import unittest

from review_c03_boost import LOOP_LIMIT, compare, scales, undo_boost
from run_c03_case import FREEZE, arguments, driver_motion

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("c03_launch", HERE / "slurm" / "launch.py")
launch = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(launch)


def cell(position, winding, volume, conserved, pressure, magnetic, offset=None):
    return dict(position=list(position), winding=tuple(winding), offset=offset, volume=volume,
                conserved=list(conserved), magnetic=list(magnetic), density=conserved[0] / volume,
                pressure=pressure)


class CampaignTests(unittest.TestCase):
    def test_every_frozen_row_maps_to_one_registered_driver_command(self):
        rows = json.loads(FREEZE.read_bytes())["matrix"]
        self.assertEqual(len(rows), 28)
        motions = {}
        for row in rows:
            command = arguments(row)
            self.assertEqual(command[1:3], [str(row["n"]), str(row["threads"])])
            self.assertEqual(float(command[4]), row["end_time"])
            self.assertEqual(int(command[5]), row["cap_count"])
            motions[row["id"]] = driver_motion(row)
            if "field" in row:
                self.assertEqual(command[0], f"c03-field-advection-v1:{row['field']}")
        self.assertEqual(motions["vortex-n64-rigid"], "rigid-rest")
        self.assertEqual(motions["blast-n16-boost-b1"], "boost-b1")
        self.assertEqual(motions["advection-tube_z-n16-boost-b2"], "boost-b2")
        self.assertEqual(motions["advection-sphere-n32-fixed"], "fixed")
        self.assertEqual(sorted(set(motions.values())), ["boost-b1", "boost-b2", "fixed", "rigid-rest"])

    def test_only_the_day_long_vortex_rows_are_split_into_eight_hour_segments(self):
        freeze = json.loads(FREEZE.read_bytes())
        phase1, phase2 = (launch.phase_rows(freeze, name) for name in ("phase1", "phase2"))
        self.assertEqual((len(phase1), len(phase2)), (24, 4))
        plans = {row["id"]: launch.plan(row) for row in phase1 + phase2}
        self.assertEqual(plans["vortex-n64-fixed"], dict(segments=3, steps=2049, time="16:21:00"))
        self.assertEqual(plans["blast-n64-rigid"]["segments"], 1)
        self.assertEqual(plans["blast-n64-rigid"]["steps"], 1025)
        self.assertTrue(all(plan["segments"] == 1 for name, plan in plans.items() if "vortex-n64" not in name))


    def test_phase2_launch_follows_the_phase1_stop_decision(self):
        rows = launch.phase_rows(json.loads(FREEZE.read_bytes()), "phase2")
        decision = dict(schema="openmhd-c03-phase1-review-v1", staging_margins_passed=True,
                        phase2_may_start=dict(blast=True, vortex=False))
        allowed, stopped = launch.allowed_phase2(rows, decision)
        self.assertEqual([row["id"] for row in allowed], ["blast-n64-fixed", "blast-n64-rigid"])
        self.assertEqual(stopped, ["vortex-n64-fixed", "vortex-n64-rigid"])
        decision.update(staging_margins_passed=False, phase2_may_start=dict(blast=True, vortex=True))
        self.assertEqual(launch.allowed_phase2(rows, decision)[0], [])


class BoostTests(unittest.TestCase):
    def test_undo_boost_inverts_the_joint_galilean_transform(self):
        mass, momentum, energy, boost = 2., [1., -2., .5], 7., (10., 7., -3.)
        moved = [mass, *(p + mass * b for p, b in zip(momentum, boost)),
                 energy + sum(p * b for p, b in zip(momentum, boost)) + .5 * mass * sum(b * b for b in boost)]
        self.assertEqual(undo_boost(moved, boost), [mass, *momentum, energy])

    def test_compare_removes_bt_with_windings_and_scales_each_group(self):
        boost, time = (2., -1., .5), .25
        base = {"a": cell((.25, .75, .5), (0, 0, 0), .5, (.5, .1, 0., 0., 2.), 1.5, (1., 0., 0.), (0., 0., 0.)),
                "b": cell((.75, .75, .5), (0, 0, 0), .5, (1., 0., 0., 0., 3.), 2.5, (1., 0., 0.), (0., 0., 0.))}
        moved = {}
        for owner, old in base.items():
            lifted = [x + b * time for x, b in zip(old["position"], boost)]
            winding = [int(x // 1) for x in lifted]
            mass, *momentum, energy = old["conserved"]
            q = [mass, *(p + mass * b for p, b in zip(momentum, boost)),
                 energy + sum(p * b for p, b in zip(momentum, boost)) + .5 * mass * sum(b * b for b in boost)]
            moved[owner] = cell([x - w for x, w in zip(lifted, winding)], winding, old["volume"], q,
                                old["pressure"], old["magnetic"], (0., 0., 0.))
        scale = scales(base, 5 / 3, 10.)
        self.assertEqual(scale["mass_density"], 1.5)
        self.assertEqual(scale["pressure"], 2.)
        exact = compare(base, moved, time, boost, scale)
        self.assertTrue(exact["geometry_passed"])
        self.assertLess(max(row["maximum"] for row in exact["measures"].values()), 1e-15)
        moved["a"]["magnetic"] = [1., 1e-3, 0.]
        perturbed = compare(base, moved, time, boost, scale)
        # Volume 1/2 of the box differs by 1e-3 in B_y, against a field scale of 10.
        self.assertAlmostEqual(perturbed["measures"]["magnetic"]["vector_L1_over_scale"], 5e-5, places=18)
        moved["a"]["position"][0] += 1e-9
        self.assertFalse(compare(base, moved, time, boost, scale)["geometry_passed"])
        self.assertEqual(LOOP_LIMIT, 1e-3)


if __name__ == "__main__":
    unittest.main()
