"""Independent controls for the Cartesian B01 opening analysis."""

import json
import math
import struct
import unittest

from cartesian_opening import (
    AMPLITUDE, ARCHIVE, DIGEST, K, LIMIT, OPS, ROOT, SIZES, SUMMARY,
    dot, pilot, predictions, review, sha, symbol,
)


def reference():
    table = predictions(8)
    rows = [b"cartesian-opening-v1 8 travelling 0"]
    for i in range(512):
        point = (i//64, (i//8) % 8, i % 8)
        a, t, b, d = table[(dot(K, point)+3) % 8]
        v = [x-k/math.sqrt(14) for x, k in zip(t, K)]
        pressure = (.66-(dot(v, v)+dot(b, b))/2)*2/3
        z = [x/512 for x in (1., *v, .66)] + [*a, *t, *b, 1., pressure, d, d, 0.]
        row = [f"{73:016x}{i:016x}".encode()] + [struct.pack(">d", x).hex().encode() for x in z]
        rows.append(b" ".join(row))
    return rows


class CartesianControls(unittest.TestCase):
    def test_constant_permutation_and_sign(self):
        for n in (8, 16, 32):
            self.assertEqual(symbol(n, (0, 0, 0)), (0., 0., 0.))
            a, b, c = symbol(n)
            self.assertLess(math.dist(symbol(n, (3, -1, 2)), (c, -a, b)), LIMIT)
            self.assertLess(math.dist(symbol(n, (n//2, 0, 0)), (0., 0., 0.)), LIMIT)

    def test_reader_rejects_offset_or_damaged_field(self):
        rows = reference()
        self.assertEqual(review(b"\n".join(rows), 8, "travelling", 0)[0]["cells"], 512)
        with self.assertRaisesRegex(ValueError, "ordered owner"):
            review(b"\n".join([rows[0], *reversed(rows[1:])]), 8, "travelling", 0)
        damaged = rows[-1].split()
        damaged[12] = b"0000000000000000"
        rows[-1] = b" ".join(damaged)
        with self.assertRaisesRegex(ValueError, "independent cell comparison"):
            review(b"\n".join(rows), 8, "travelling", 0)

    def test_native_archive_against_harmonic(self):
        raw = (ROOT / "curl-control-20261220/diagnosis.json").read_bytes()
        self.assertEqual(sha(raw), "07988fb42d5da3f6a2b02ca63ce886d2116bcc5da588bba17d7947f4301d11a4")
        data = json.loads(raw)
        self.assertEqual(data["controls"], [SUMMARY, DIGEST])
        self.assertIs(data["whole_C02"], False)
        self.assertEqual(data["stage"], "initial")
        self.assertLessEqual(data["max_field_frame"], 1e-8)
        compact = pilot(ARCHIVE, DIGEST)
        cases = data["cases"]
        self.assertEqual(set(cases), {"n8-"+k for k in compact} |
                         {"n16-travelling-0", "n32-travelling-0"})
        self.assertEqual([x["n"] for x in data["ladder"]], list(SIZES))
        for row in data["ladder"]:
            n = row["n"]
            values = predictions(n)
            l1 = math.fsum(math.dist(t, b) for _, t, b, _ in values)/(n*AMPLITUDE)
            centered = math.sqrt(math.fsum(d*d for _, _, _, d in values)/n)
            self.assertAlmostEqual(row["candidate"], l1, delta=LIMIT)
            self.assertLess(l1, min(row["compact"], row["original"]))
            for name in compact if n == 8 else ("travelling-0",):
                case = cases[f"n{n}-{name}"]
                self.assertEqual(case["cells"], n**3)
                self.assertAlmostEqual(case["L1_over_amplitude"], l1, delta=LIMIT)
                self.assertLessEqual(case["gas_budget"], 1e-10)
                self.assertLessEqual(case["scaled_mean_drift"], 1e-9)
                self.assertLessEqual(case["max_cell_error"], LIMIT)
                self.assertGreater(case["minimum_pressure"], 0.)
                for op in OPS:
                    value = case["divergence_rms"][op]
                    if op != "face_limited":
                        self.assertAlmostEqual(value, centered, delta=LIMIT)
                    if n == 8:
                        self.assertGreater(value, compact[name]["compact"]["initial"]["divergence_rms"][op])


if __name__ == "__main__":
    unittest.main()
