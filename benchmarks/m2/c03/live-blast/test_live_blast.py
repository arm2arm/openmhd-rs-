"""Small standard-library controls for the gas-driven C03 blast audit."""

import gzip
from hashlib import sha256
import io
import math
import struct
import unittest

import live_blast as b


def line(prefix, values):
    return (prefix + " " + " ".join(struct.pack(">d", x).hex() for x in values) + "\n").encode()


class LiveBlast(unittest.TestCase):
    def test_hex_clock(self):
        dt = .02/128
        data = line("STEP 1", [0., dt, dt, dt*2, 0.])
        self.assertEqual(b.timing(io.BytesIO(data), 8, 1), (dt, dt*2, 0.))
        for bad in (line("STEP 1", [0., dt*2, dt*2, dt*4, 0.]),
                    line("STEP 1", [0., dt, dt, math.nan, 0.]), data.replace(b"STEP 1", b"STEP 2")):
            with self.assertRaises(ValueError):
                b.timing(io.BytesIO(bad), 8, 1)
        with self.assertRaises(ValueError):
            b.number(b"3FF0000000000000")

    def test_planes_and_wrap(self):
        old = b.origin(4)
        rows = []
        for axis in range(3):
            for i, x in enumerate(old[axis]):
                w = 1. if axis == 0 else 0.
                y = x + w/8
                rows.append(line(f"PLANE 2 {axis} {i} {math.floor(y)}", [x, y, w, .25, w/4]))
        raw = b"".join(rows)
        moved, _, error = b.motion_step(io.BytesIO(raw), "planes", old, 2, .125, 0.)
        self.assertEqual(moved[0][-1], 1.)
        self.assertEqual(error, 0.)
        wrong = raw.replace(b"PLANE 2 0 3 1", b"PLANE 2 0 3 0")
        with self.assertRaises(ValueError):
            b.motion_step(io.BytesIO(wrong), "planes", old, 2, .125, 0.)
        rows[0] = line("PLANE 2 0 0 0", [.125, .25, 1., .25, .20])
        _, _, error = b.motion_step(io.BytesIO(b"".join(rows)), "planes", old, 2, .125, 0.)
        self.assertGreater(error, b.LOCAL)
        with self.assertRaises(ValueError):
            b.bounds([.2, .2, .6, .8], 1)

    def test_polygon_pairs(self):
        h = 1/16
        box = [(-h, h)]*3
        seen, pending = bytearray(1), {}
        for i, other, sign in ((0, 7, 1), (7, 0, -1)):
            tag = f"POLYGON {b.owner(i)} 0 {sign} {b.owner(other)} {-sign} 0 0 4"
            # Shared periodic x face, each side in its generator's chart.
            points = [(-h*sign, y*h, z*h*sign) for y, z in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
            words = line(tag, [x for point in points for x in point]).split()
            error = b.polygon(words, b.owner(i).encode(), b.faces(i, 8, box), pending, seen)
            self.assertEqual(error, 0.)
        self.assertEqual(list(seen), [2])
        self.assertFalse(pending)
        with self.assertRaises(ValueError):
            b.polygon(words, b.owner(7).encode(), b.faces(7, 8, box), pending, seen)

    def test_stage_budgets(self):
        baseline = [1., 0., 0., 0., 50.]
        source = [0.125, -0.5, 0.25]

        def record(shift, dm):
            state = [1.+shift, *baseline[1:]]
            values = [1., 1e-9, 1e-12, 0., 0.1, 0.2, *state, dm, *([0.]*4), *b.MEAN, *source]
            raw = line("STAGE 1 predictor 5 1 1536", values)
            return b.stage(io.BytesIO(raw), 1, "predictor", 8, baseline, baseline)

        stage = record(0., 0.)
        summary = b.stage_summary([stage, stage])
        self.assertEqual(summary["failed"], [])
        self.assertEqual(summary["s21"], [2*x for x in source])
        bad = record(2**-30, 2**-30)
        self.assertIn("stage budget", b.stage_summary([bad])["failed"])
        with self.assertRaises(ValueError):
            record(2**-30, 0.)
        for field in ("projection", "mean_error", "gcl", "pressure"):
            wrong = dict(stage)
            wrong[field] = 0. if field == "pressure" else 1e-5
            self.assertTrue(b.stage_summary([wrong])["failed"])

    def test_restart(self):
        first, mid, last = (c*64 for c in "abc")
        data = f"RESTART 64 64 {mid} {last}\n".encode()
        b.replay(io.BytesIO(data), 128, first, mid, last)
        for args in ((128, first, mid, mid), (128, first, last, mid), (256, first, mid, last)):
            with self.assertRaises(ValueError):
                b.replay(io.BytesIO(data), *args)
        with self.assertRaises(ValueError):
            b.checkpoint(io.BytesIO(b"MID 64 abcd\n"), "MID 64")

    def test_receipt(self):
        raw = b"END 128\n"
        blob = gzip.compress(raw, mtime=0)
        binary = "a"*64
        run = dict(args=["timeout", "5400", "./solver", "live-blast", "planes", "8", "4"],
                   inputs={"solver": binary}, group="lbl27a", name="om26-lbl27a-planes-8.1",
                   cpu=4, threads=4, memory="8Gi", resources=["x86_64", "4", "max 100000", "8589934592"],
                   command_sha256="b"*64, image_sha256="c"*64, compression="gzip", return_code=0,
                   archived_sha256=sha256(blob).hexdigest(), output_sha256=sha256(raw+b"\n").hexdigest(),
                   trailing_lfs_removed=1)
        b.receipt("planes", 8, run, binary)
        self.assertEqual(b.packet(blob, run).read(), raw)
        for wrong in (dict(run, group="lbl27b"), dict(run, threads=1), dict(run, inputs={})):
            with self.assertRaises(ValueError):
                b.receipt("planes", 8, wrong, binary)
        with self.assertRaises(ValueError):
            b.packet(blob, dict(run, trailing_lfs_removed=0))
        with self.assertRaises(ValueError):
            b.packet(blob+b"x", run)

    def test_divergence(self):
        def cell(v, d):
            q = [v, 0., 0., 0., 51.5*v]
            rho, pressure = b.primitive(v, q, b.MEAN)
            return dict(volume=v, conserved=q, density=rho, pressure=pressure, magnetic=b.MEAN,
                        div=[d, 0., -d])
        stats = b.diagnostics({"a": cell(0.25, 2.), "b": cell(0.75, 0.)})
        self.assertAlmostEqual(stats["min_pressure"], 1.)
        self.assertAlmostEqual(stats["magnetic_energy"], 50.)
        self.assertEqual(stats["divergence_rms"]["cell_ls"], 1.)
        self.assertEqual(stats["dimensionless_divergence_rms"]["face_mean"], 0.)
        expected = (3/(16*math.pi))**(1/3)/(10.+1e-11)
        self.assertAlmostEqual(stats["dimensionless_divergence_rms"]["face_limited"], expected)


if __name__ == "__main__":
    unittest.main()
