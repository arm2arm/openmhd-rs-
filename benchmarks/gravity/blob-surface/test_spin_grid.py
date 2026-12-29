"""Small independent controls for the fixed-volume spin grid reader."""

from hashlib import sha256
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import check_surface as audit
import spin
from spin_grid import NativeLedger, RUNS, experiment, fluid_digest


class SpinGrid(unittest.TestCase):
    def test_fixed_volumes_and_sphere(self):
        for n, steps in RUNS:
            grid = experiment("plus-gravity", n, steps)
            self.assertEqual(len(set(grid.faces)), 3 * n**3)
            self.assertEqual(sum(any(face[2:]) for face in grid.faces), 3 * n*n)
            self.assertEqual(len(grid.sphere), 8 if n == 8 else 136)
            for name, bounds, volume, area in [
                ("core", [(3/8, 5/8)] * 3, 1/64, 3/8),
                ("offset", [(1/2, 3/4), (3/8, 3/4), (1/2, 3/4)], 3/128, 1/2),
            ]:
                region = grid.regions[name]
                expected = {i for i in range(n**3)
                            if all(lo <= x < hi for x, (lo, hi) in zip(audit.centre(i, n), bounds))}
                self.assertEqual(region, expected)
                self.assertEqual(len(region) * grid.volume, volume)
                cut = [image for lo, hi, *image in grid.faces if (lo in region) != (hi in region)]
                self.assertEqual(len(cut) / n**2, area)
                self.assertFalse(any(any(image) for image in cut))
            self.assertEqual(grid.sphere == grid.regions["core"], n == 8)

        # The 16³ reporting sphere and fixed volume enclose different masses
        # even at uniform density. Linking the cube to stdout must fail.
        cube = dict(conserved=[64/4096])
        sphere = dict(initial_mass=136/4096, final_mass=136/4096)
        result = dict(regions=dict(core=dict(initial=cube, final=cube)), sphere=sphere,
                      relative_field_rms=0.)
        with TemporaryDirectory() as folder:
            log = Path(folder) / "solver.txt"
            log.write_text(f"case spin-plus-control\ninitial_core_mass {136/4096}\n"
                           f"core_mass {136/4096}\nrelative_field_rms 0\n")
            audit.link_stdout(log, "plus-control", result, prefix="spin")
            del result["sphere"]
            with self.assertRaisesRegex(ValueError, "stdout mismatch"):
                audit.link_stdout(log, "plus-control", result, prefix="spin")

    def test_clock_and_kick_scaling(self):
        for n, steps in RUNS:
            grid = experiment("minus-control", n, steps)
            dt = grid.dt
            self.assertEqual(steps * dt, 1/8)
            a = audit.Cell((1, 2, 0, 0, 3), audit.ZERO, (2/dt, 0, 0))
            b = audit.Cell((1, 4, 0, 0, 9), audit.ZERO, (2/dt, 0, 0))
            self.assertEqual(audit.kick_sources(a, b, dt), (0, 2, 0, 0, 6))
            values = (3, 0, 0, 0, 0, -1, 0, 0, 0, 0, dt, 0, 0, 0, 0, 1.25*dt)
            self.assertEqual(audit.transfer(values, dt), ((dt, 0, 0, 0, 0), 9*dt/8, dt/8))
            with self.assertRaises(ValueError):
                audit.transfer(values, 2*dt)
            row = f"BLOB_SPIN_V1 minus-control {n} {steps} {2*dt}\n"
            with self.assertRaisesRegex(ValueError, "dt"):
                audit.read_case(io.StringIO(row), "control", spin="minus", seed_check=spin.seed, grid=grid)

    def test_legacy_default_geometry_and_seed(self):
        fine = experiment("minus-gravity", 16, 32)
        grid = experiment("plus-gravity", 8, 16)
        self.assertEqual((audit.N, audit.STEPS, audit.DT), (8, 16, 1/128))
        self.assertEqual((grid.arms, grid.regions, grid.faces), (audit.ARMS, audit.REGIONS, audit.FACES))
        for sign in (-1, 1):
            for i in range(512):
                self.assertEqual(spin.initial(i, sign), spin.initial(i, sign, grid))
        i = 7 + 16 * (7 + 16*7)
        cell = audit.Cell(spin.initial(i, -1, fine), (0., 0., audit.GUIDE), audit.ZERO)
        spin.seed(i, cell, -1, fine)
        with self.assertRaises(ValueError):
            spin.seed(i, cell, 1, fine)
        self.assertNotEqual(fluid_digest([(cell.q, cell.b)]),
                            fluid_digest([(spin.initial(i, 1, fine), cell.b)]))

    def test_grid_control_rejections(self):
        for name, n, steps in [("plus", 8, 16), ("minus-gravity", 16, 16),
                               ("plus-control", 8, 0), ("plus-control", 32, 32)]:
            with self.assertRaises(ValueError):
                experiment(name, n, steps)
        grid = experiment("plus-control", 16, 32)
        raw = b"BLOB_SPIN_V1 plus-control 8 32 0.00390625\r\n"
        stream = NativeLedger(io.BytesIO(raw))
        with self.assertRaises(ValueError):
            audit.read_case(stream, "control", spin="plus", seed_check=spin.seed, grid=grid)
        self.assertEqual(stream.digest.hexdigest(), sha256(raw).hexdigest())
        with self.assertRaisesRegex(ValueError, "clock"):
            audit.frame(io.StringIO("FRAME 2 0.015625\n"), 2, "control", grid=grid)

    def test_signed_torque_on_fine_grid(self):
        grid = experiment("plus-gravity", 16, 32)
        lo = 9 + 16 * (7 + 16*7)
        hi = lo + 1
        q = (1, 0, 0, 0, 2)
        before = {i: audit.Cell(q, audit.ZERO, audit.ZERO) for i in (lo, hi)}
        sources = {i: (0,) * 5 for i in before}
        for sign in (-1, 1):
            shift = (0, 0, sign, 0, 0)
            after = {lo: before[lo]._replace(q=audit.diff(q, shift)),
                     hi: before[hi]._replace(q=audit.add(q, shift))}
            face = {(lo, hi): (shift, 0., 0.)}
            for region, flux, arm in [({lo}, -sign/8, sign/32), ({lo, hi}, 0, sign/16)]:
                row = audit.balance(region, before, after, sources, face, audit.scales(q), grid)
                self.assertEqual(row["face_torque"][2], flux)
                self.assertEqual(row["arm_torque"][2], arm)
                self.assertEqual(max(row["error"].values()), 0.)


if __name__ == "__main__":
    unittest.main()
