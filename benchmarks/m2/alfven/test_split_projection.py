"""Positive and damaged controls for the projected split-step comparison."""

import copy
from itertools import product
import math
import struct
import unittest

from oblique_wave import AMPLITUDE, GUIDE
from review_split_boost_step import PROFILES, SCHEMA
from split_projection import (MODES, OPERATORS, ORIGINAL_L1, compare_arms, cube_field, endpoint,
                              matched_trace, reduce_cases)


def word(x):
    return struct.pack(">d", x).hex()


def synthetic(arm, size):
    rows = []
    volume = 1/512
    for i, centre in enumerate(product([j/16 for j in range(1, 16, 2)], repeat=3)):
        field = cube_field(centre, 1)
        scale = AMPLITUDE*size/math.dist(field, GUIDE)
        b = [x+scale*(x-y) for x, y in zip(field, GUIDE)]
        gas = [volume, 0., 0., 0., volume]
        z = [*centre, 0., 0., 0., volume, *gas, 0., 0., 0., 0., *b, 1., .1,
             *gas, *field, 0., 0., 0., .1, -.2, .3]
        rows.append(f"CELL {i:032x} 0 0 0 " + " ".join(map(word, z)))
    state = dict(cells=512, volume_mean_B=GUIDE, gas=[1., 0., 0., 0., 1.], B_L1_over_amplitude=size,
                 divergence_rms=dict(zip(OPERATORS, (.1, .2, .3))))
    return dict(case=dict(args=[MODES[arm], "standing"], wave="standing"),
                boost_endpoints=[rows, rows.copy()], initial=dict(state, time=0.), final=dict(state, time=.01),
                workflow="slurm/1", raw_sha256="a"*64, native_bytes=1, motion_clock="b"*64,
                schema=SCHEMA, physical_steps=1, passed=True, whole_C02=False, geometry="c"*64, first_tick=1)


class ProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = synthetic("original", ORIGINAL_L1)
        cls.new = synthetic("projected", .125)

    def test_matched_pair(self):
        row = compare_arms(self.old, self.new)
        self.assertAlmostEqual(row["initial_change"]["fractional_L1_reduction"], 1-.125/ORIGINAL_L1)
        self.assertEqual(row["final_change"]["divergence_rms"], dict.fromkeys(OPERATORS, 0.))
        self.assertNotEqual(*[PROFILES[mode] for mode in MODES.values()])

    def test_geometry_and_interval_are_compulsory(self):
        for k in ("geometry", "motion_clock", "first_tick"):
            with self.subTest(k=k), self.assertRaisesRegex(ValueError, "geometry and clock"):
                compare_arms(self.old, dict(self.new, **{k: None}))

    def test_only_cfl_may_differ_in_clock(self):
        trace = b"POLYGON 123\nCLOCK 20 1048576 start cfl cap end\nEVENT_LEVEL 8 257\n"
        self.assertEqual(matched_trace(trace), matched_trace(trace.replace(b"cfl", b"new")))
        for key in (b"257", b"123", b"cap", b"1048576"):
            self.assertNotEqual(matched_trace(trace), matched_trace(trace.replace(key, b"0")))

    def test_corrupt_field_and_divergence_fail(self):
        for index in (16, 26, 32, 33, 34):
            rows = self.new["boost_endpoints"][0].copy()
            words = rows[0].split()
            words[index+5] = word(1.5)
            rows[0] = " ".join(words)
            with self.subTest(index=index), self.assertRaises(ValueError):
                endpoint(rows, self.new["initial"], 1, True)

    def test_conservative_gas_swap_is_not_unchanged(self):
        damaged = copy.deepcopy(self.new)
        rows = damaged["boost_endpoints"][0]
        for i, momentum in enumerate((.0001, -.0001)):
            words = rows[i].split()
            words[5+8] = word(momentum)
            rows[i] = " ".join(words)
        with self.assertRaisesRegex(ValueError, "initial gas"):
            compare_arms(self.old, damaged)

    def test_improvement_required_after_step(self):
        damaged = copy.deepcopy(self.new)
        damaged["boost_endpoints"][1] = self.old["boost_endpoints"][1]
        damaged["final"] = self.old["final"]
        with self.assertRaisesRegex(ValueError, "smaller projected"):
            compare_arms(self.old, damaged)

    def test_incomplete_or_irregular_input(self):
        with self.assertRaisesRegex(ValueError, "three frames"):
            reduce_cases({})
        with self.assertRaisesRegex(ValueError, "cube centre"):
            cube_field((.1, .5, .2), 0)


if __name__ == "__main__":
    unittest.main()
