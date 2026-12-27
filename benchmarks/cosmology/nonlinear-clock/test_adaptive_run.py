"""Small, self-contained checks for the adaptive-history inventory and clock."""

import io
import math
import unittest

import adaptive_run as a


class AdaptiveRun(unittest.TestCase):
    def test_registered_matrix(self):
        for key, selection in dict(coarse=(512, .0025, .0025), fine=(512, .00125, .0025),
                                   local=(512, .0025, .000625), joint=(512, .00125, .000625),
                                   mesh=(256, .00125, .000625)).items():
            mesh, cap, eta = selection
            command = a.arguments(key)
            self.assertEqual(command[1:8], ["--threads", "8", "--gaussian-split-tsc",
                                           "0.01", "--block-step", str(eta), "12"])
            self.assertEqual(command[10], str(mesh))
            self.assertEqual(command[-4:], ["0.015625", str(cap), "epochs", "native"])
            for early, epochs in ((False, a.EPOCHS), (True, a.EARLY)):
                n, start = 0, a.START
                stops = []
                for end in epochs:
                    n += math.ceil(math.log(end/start) / cap)
                    start = end
                    stops.append(n)
                self.assertEqual(tuple(stops), a.expected_counts(cap, early))

    def test_bin_ledger(self):
        first = a.START * math.exp(.00125)
        end = a.EARLY[0]
        rows = [a.CLOCK, f"1,{a.START},{first},0,3,2,1,2",
                f"2,{first},{end},0,1,0,2,1", f"2,{first},{end},1,2,8,2,1"]
        def review(lines):
            return a.audit_clock(io.StringIO("\n".join(lines)), .00125, True, 3)
        report = review(rows)
        self.assertEqual((report["steps"], report["mixed_steps"], report["first_mixed"]), (2, 1, 2))
        self.assertEqual(report["pm_evaluations"], 3)
        self.assertEqual(report["particles_per_bin"][:2], [4, 2])
        self.assertEqual(report["total_pair_kicks"], 10)
        for index, field, bad in [(1, 2, first-1e-8), (1, 7, 1), (2, 1, first+1e-8),
                                  (2, 5, -1), (3, 0, 3), (3, 3, 2), (3, 4, 1),
                                  (3, 6, 4), (3, 2, end+1e-10)]:
            copy = rows[:]
            cols = copy[index].split(",")
            cols[field] = str(bad)
            copy[index] = ",".join(cols)
            with self.assertRaises(ValueError):
                review(copy)
        for broken in (rows[:2], rows[:-1], [*rows, rows[-1]]):
            with self.assertRaises(ValueError):
                review(broken)

    def test_particle_inventory(self):
        text = a.NATIVE + "\n1,2,1,2,3,4,0,0,2,0,0\n3,2,0,0,0,0,-6,0,0,-3,0\n"
        self.assertEqual(a.snapshot(io.StringIO(text), .5, 2),
                         (([1, 3], 2.), (4., -6., 0.), 10.))
        for old, new in [("qx", "extra"), ("\n3,", "\n1,"), ("\n3,2,", "\n3,1,"),
                         ("1,2,3,4", "1,2,100,4"), ("0,-6,", "0,6,"), ("0,-3,", "0,nan,")]:
            with self.assertRaises(ValueError):
                a.snapshot(io.StringIO(text.replace(old, new)), .5, 2)

    def test_selections_are_distinct(self):
        config = """model=flat-lambda-cdm-gaussian-split-tsc-v1
softening_comoving=0.01
box_length=100
mesh_side=512
particles=262144
omega_m=0.308
hubble_today=100
g=43.0187083681447
max_log_step=0.00125
timestep=gaussian-split-adaptive-block-v1
acceleration_step_eta=0.000625
maximum_bin=12
"""
        a.check_config(config, "joint")
        for key in ("coarse", "fine", "mesh", "local"):
            with self.assertRaises(ValueError):
                a.check_config(config, key)
        for extra in ("maximum_bin=12\n", "another=0\n"):
            with self.assertRaises(ValueError):
                a.check_config(config+extra, "joint")


if __name__ == "__main__":
    unittest.main()
