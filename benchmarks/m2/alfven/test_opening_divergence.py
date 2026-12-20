"""Controls for the B01 opening field and independent divergence comparison."""

import hashlib
from itertools import product
import json
import math
from pathlib import Path
import struct
import unittest

from opening_divergence import (
    AMPLITUDE, K, LIMIT, OPERATORS, bounds, check_cells, divergence, dot,
    fields, limited_offset, mean, report, rms,
)


class OpeningControls(unittest.TestCase):
    def test_constant_and_signed_phase(self):
        self.assertEqual(divergence([(1., -2., 3.)]*8), {op: [0.]*8 for op in OPERATORS})
        for axis, step in enumerate(K):
            wave = [tuple(math.sin(math.tau*i/8) if k == axis else 0. for k in range(3))
                    for i in range(8)]
            signed = divergence(wave)
            for i in range(8):
                expected = 8*math.sin(math.tau*step/8)*math.cos(math.tau*i/8)
                for op in ("cell_ls", "face_mean"):
                    self.assertAlmostEqual(signed[op][i], expected, delta=LIMIT)

    def test_limiter_uses_all_six_neighbours(self):
        # The +x slope alone would fit. The large +z excursion also
        # consumes the lower margin and reduces every slope in this cell.
        q = [0., 1., 0., 7., 0., -1., 0., -1.]
        self.assertEqual(limited_offset(q, 0, 1), .25)
        self.assertEqual(limited_offset(q, 0, 3), 1.)
        self.assertEqual(limited_offset(q, 3, 1), 0.)
        shifted = [3.-2*x for x in q]
        self.assertEqual(limited_offset(shifted, 0, 1), -.5)

    def test_bound_on_nonharmonic_cubes(self):
        sample = fields(8)
        target = sample["analytic"]
        cubes = list(product(range(8), repeat=3))
        # Add a second wave along x and an isolated error. Directly
        # difference the full 3D array, without using the phase classes.
        cells = {}
        distances = []
        for x in cubes:
            i = (dot(x, K)+3) % 8
            b = list(sample["compact"][i])
            b[0] += .001*math.sin(math.tau*x[0]/8)
            b[1] += .005*(x == (0, 1, 2))
            cells[x] = b
            distances.append(math.dist(b, target[i]))

        def neighbour(x, k, shift):
            y = list(x)
            y[k] = (x[k]+shift) % 8
            return cells[tuple(y)][k]

        db = [4*sum(neighbour(x, k, 1)-neighbour(x, k, -1) for k in range(3)) for x in cubes]
        result = bounds(target, sample["compact"], rms(db))
        self.assertGreater(result["min_L1_bound_over_amplitude"], 0.)
        self.assertLessEqual(result["min_L1_bound_over_amplitude"], mean(distances)/AMPLITUDE)
        self.assertLessEqual(result["min_rms_over_amplitude"], rms(distances)/AMPLITUDE)
        self.assertEqual(bounds(target, target, 1.)["min_rms_over_amplitude"], 0.)
        with self.assertRaisesRegex(ValueError, "valid budget"):
            bounds(target, target, -1.)

    def test_native_signed_error_and_hash(self):
        # Inject equal RMS and opposite signs in the stored limited values.
        rows = [b"SNAPSHOT 0"]
        for owner, ijk in enumerate(product(range(8), repeat=3)):
            pos = [(2*j+1)/16 for j in ijk]
            z = pos + [0.]*3 + [1/512] + [0.]*27 + [(-1.)**(dot(ijk, K)+3)]
            words = b" ".join(struct.pack(">d", x).hex().encode() for x in z)
            rows.append(f"CELL {owner} 0 0 0 ".encode()+words)
        raw = b"\n".join(rows)+b"\nEND_SNAPSHOT 0\n"
        record = dict(native_bytes=len(raw), raw_sha256=hashlib.sha256(raw).hexdigest())
        field = [(0., 0., 0.)]*8
        signed = dict(cell_ls=[0.]*8, face_mean=[0.]*8, face_limited=[1., -1.]*4)
        self.assertEqual(max(check_cells(raw, record, field, field, signed).values()), 0.)
        with self.assertRaisesRegex(ValueError, "registered raw stream"):
            check_cells(raw[::-1], record, field, field, signed)
        signed["face_limited"].reverse()
        with self.assertRaisesRegex(ValueError, "signed divergence"):
            check_cells(raw, record, field, field, signed)


class OpeningArchive(unittest.TestCase):
    def compare(self, saved, fresh):
        if isinstance(saved, dict):
            self.assertEqual(set(saved), set(fresh))
            for name in saved:
                self.compare(saved[name], fresh[name])
        elif isinstance(saved, list):
            self.assertEqual(len(saved), len(fresh))
            for a, b in zip(saved, fresh):
                self.compare(a, b)
        elif isinstance(saved, float):
            self.assertAlmostEqual(saved, fresh, delta=LIMIT)
        else:
            self.assertEqual(saved, fresh)

    def test_pilots_and_bounds(self):
        root = Path(__file__).resolve().parents[3] / "tests/reference/m2c_oblique_wave"
        raw = (root / "opening-divergence-20261220/diagnosis.json").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "55ceb28faa0dc2eed94641368285dea6687c2584cbebec6c872e4398dd8d47d3")
        saved = json.loads(raw)
        # CI needs only the two original summaries. Signed native rows are
        # independently replayed by the full command in the archive README.
        signed = saved.pop("max_cell_errors")
        self.assertEqual(set(signed), set(OPERATORS))
        self.assertTrue(all(0 <= v <= LIMIT for v in signed.values()))
        fresh = report()
        self.assertIsNone(fresh.pop("max_cell_errors"))
        self.compare(saved, fresh)
        for row in fresh["grids"]:
            compact = row["methods"]["compact"]
            wide = row["methods"]["projected"]
            for op in OPERATORS:
                self.assertLess(compact["divergence_rms"][op]["difference"],
                                wide["divergence_rms"][op]["difference"])
            if row["n"] < 64:
                self.assertGreater(row["bounds"]["min_L1_bound_over_amplitude"],
                                   compact["L1_over_amplitude"])
                self.assertGreater(row["bounds"]["min_face_mean_bound_at_compact_L1"],
                                   wide["divergence_rms"]["face_mean"]["raw"])
            else:
                self.assertLess(row["bounds"]["min_rms_over_amplitude"], compact["L1_over_amplitude"])


if __name__ == "__main__":
    unittest.main()
