"""Synthetic controls for signed rotation with the guide present or absent."""
from hashlib import sha256
import io
import math
from pathlib import Path
import struct
import tempfile
import unittest

import field as f

s = f.surface
NAME = "plus-control"


def cells(grid, guide, sign=1):
    states = []
    for i, r in enumerate(grid.arms):
        mass = f.spin.initial(i, sign, grid)[0]
        rate = sign*.5*max(0., 1-sum(x*x for x in r)/(3/8)**2)**2
        x, y = -rate*r[1], rate*r[0]
        bz = 1/8 if guide else 0.
        energy = grid.volume*(.1/(5/3-1)+bz*bz/2)+mass*(x*x+y*y)/2
        states.append(s.Cell((mass, mass*x, mass*y, 0., energy), (0., 0., bz), s.ZERO))
    return states


def body(grid, states):
    return "".join(f"C {i} "+" ".join(map(str, (*s.centre(i, grid.n), grid.volume, *c.q, *c.b, *c.g)))
                   +"\n" for i, c in enumerate(states))


def metrics(grid, states, guide=False):
    mass = math.fsum(states[i].q[0] for i in grid.sphere)
    return dict(f.FIXED, case=("spin-" if guide else "spin-zero-")+NAME, side=grid.n,
                steps=grid.steps, time=1/8, dt=grid.dt, min_density=1., min_pressure=.1,
                initial_core_mass=mass, core_mass=mass, core_inward_speed=0., energy_work=0.,
                relative_mass_error=0., relative_momentum_error=0., relative_energy_work_error=0.,
                relative_kick_work_error=0., relative_mean_drift=0., guide_bz=1/8 if guide else 0.,
                relative_field_rms=0., div_cell_ls_rms=0., div_face_mean_rms=0., div_face_limited_rms=0.)


def capture(root, grid, guide):
    """Unchanging states with synthetic zero transfers, no numerical evolution."""
    snapshot = cells(grid, guide)
    log, faces = root/"solver.txt", root/"record.faces"
    log.write_text("".join(f"{k} {v}\n" for k, v in metrics(grid, snapshot, guide).items()))
    tag = "BLOB_SPIN_V1" if guide else "BLOB_SPIN_ZERO_V1"
    records = body(grid, snapshot)
    exchanges = "".join("F "+" ".join(map(str, key))+(" 0"*16)+"\n" for key in grid.faces)
    with faces.open("w") as out:
        out.write(f"{tag} {NAME} {grid.n} 32 {grid.dt}\nFRAME 0 0\n"+records)
        for i in range(1, 33):
            out.write(f"STEP {i}\n"+exchanges+f"FRAME {i} {i*grid.dt}\n"+records)
        out.write("END 32\n")
    return log, faces


class Field(unittest.TestCase):
    def test_seed(self):
        for n in (8, 16):
            grid = f.experiment(NAME, n, 32)
            for sign in (-1, 1):
                zero, guide = (cells(grid, field, sign) for field in (False, True))
                opening = f.seed_data(zero, sign, grid, False)
                reference = f.seed_data(guide, sign, grid, True)
                expected = sha256(b"".join(struct.pack(">dddd", *c.q[:4]) for c in guide))
                self.assertEqual(opening["initial_hydro_sha256"], expected.hexdigest())
                self.assertEqual(reference["initial_hydro_sha256"], expected.hexdigest())
                self.assertLess(opening["max_initial_pressure_error"], 1e-14)
                with self.assertRaises(ValueError):
                    f.seed_data(zero, -sign, grid, False)
                with self.assertRaises(ValueError):
                    f.seed_data(guide, sign, grid, False)
                # The integrated energy perturbation is below 1e-14 yet
                # changes the primitive pressure by much more than 1e-14.
                changed = zero[0]._replace(q=(*zero[0].q[:4], zero[0].q[4]+1e-15))
                with self.assertRaises(ValueError):
                    f.seed_data([changed]+zero[1:], sign, grid, False)
        for case in ((NAME, 8, 16), (NAME, 32, 32), ("plus", 8, 32)):
            with self.assertRaises(ValueError):
                f.experiment(*case)

    def test_frames(self):
        grid = f.experiment(NAME, 8, 32)
        zero = cells(grid, False)
        native = f"FRAME 1 {grid.dt}\n"
        stream = io.StringIO(native+body(grid, zero))
        self.assertEqual(f.zero_frame(stream, 1, "control", grid), zero)
        for altered in (zero[-1]._replace(b=(0., 1e-30, 0.)), zero[-1]._replace(g=(0., 1e-30, 0.))):
            stream = io.StringIO(native+body(grid, zero[:-1]+[altered]))
            with self.assertRaises(ValueError):
                f.zero_frame(stream, 1, "control", grid)
        for header in ("BLOB_SPIN_V1 plus-control 8 32 0.00390625",
                       "BLOB_SPIN_ZERO_V1 plus-gravity 8 32 0.00390625",
                       "BLOB_SPIN_ZERO_V1 plus-control 8 32 0.0078125"):
            with self.assertRaises(ValueError):
                f.opening(io.StringIO(header+"\n"), NAME, grid, False)

    def test_budget(self):
        grid = f.experiment(NAME, 8, 32)
        lo = 4+8*(4+8*4)
        hi = lo+64
        self.assertIn(lo, grid.regions["core"])
        self.assertNotIn(hi, grid.regions["core"])
        old = s.Cell((1., 0., 0., 0., 3.), s.ZERO, s.ZERO)
        q = (.25, 0., 1., 0., .25)
        body_force = (0., 0., .5, 0., .125)
        sources = {lo: body_force, hi: (0.,)*5}
        before = {lo: old, hi: old}
        after = {lo: old._replace(q=s.diff(s.add(old.q, body_force), q)),
                 hi: old._replace(q=s.add(old.q, q))}
        faces = {(lo, hi): (q, .25, 0.)}
        row = s.balance({lo}, before, after, sources, faces, s.scales(old.q), grid)
        result = f.summarize({lo}, before, after, [row], grid)
        self.assertEqual(result["outward"], (0., 0., .25))
        self.assertEqual(result["face_torque"], (1/8, 0., -1/16))
        self.assertEqual(result["arm_torque"], (-1/16, 0., 0.))
        self.assertEqual(result["body_torque"], (-1/32, 0., 1/32))
        self.assertEqual(max(result["cumulative_residual"].values()), 0.)
        self.assertIsNone(result["magnetic_energy_ratio"])
        self.assertIsNone(result["peak_field_ratio"])

    def test_output(self):
        grid = f.experiment(NAME, 8, 32)
        values = metrics(grid, cells(grid, False))
        state = dict(mass=1., lz=.1)
        core = dict(initial=state, final=state, inward=s.ZERO, outward=s.ZERO,
                    max_step_residual=dict(mass=0.), cumulative_residual=dict(angular=0.))
        result = dict(regions=dict(core=core), max_cell_step_residual=0.)
        self.assertEqual(f.diagnostics(result, values, NAME, grid), [])
        self.assertIsNone(result["core"]["magnetic_ratio"])
        for key in ("guide_bz", "relative_field_rms", "relative_mean_drift", *f.DIV):
            with self.assertRaises(ValueError):
                f.diagnostics(result, dict(values, **{key: 1e-30}), NAME, grid)
        values["relative_kick_work_error"] = f.LIMIT
        core["cumulative_residual"]["angular"] = f.LIMIT
        self.assertEqual(f.diagnostics(result, values, NAME, grid),
                         ["relative_kick_work_error", "core.cumulative_residual.angular"])

    def test_pair(self):
        grid = f.experiment(NAME, 8, 32)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            log, faces = capture(root, grid, True)
            original = f.spin_grid.reduce_case(NAME, 8, 32, log, faces)
            guide = f.reduce_case(NAME, 8, 32, log, faces, guide=True)
            added = {"field_mode", "initial_hydro_sha256", "max_initial_pressure_error",
                     "max_initial_integral_error"}
            self.assertEqual(set(guide)-set(original), added)
            self.assertEqual({k: v for k, v in guide.items() if k not in added}, original)
            log, faces = capture(root, grid, False)
            zero = f.reduce_case(NAME, 8, 32, log, faces)
            self.assertTrue(zero["passed"] and guide["passed"])
            self.assertEqual(zero["initial_hydro_sha256"], guide["initial_hydro_sha256"])
            self.assertNotEqual(zero["initial_sha256"], guide["initial_sha256"])
            self.assertEqual(zero["sha256"], sha256(faces.read_bytes()).hexdigest())
            self.assertEqual(zero["stdout_sha256"], sha256(log.read_bytes()).hexdigest())
            for key in ("mass_ratio", "angular_ratio", "specific_angular_ratio"):
                self.assertEqual(zero["core"][key], 1.)
            self.assertEqual(zero["regions"]["offset"]["cells"], 12)
            self.assertEqual(zero["regions"]["core"]["boundary_faces"], 24)


if __name__ == "__main__":
    unittest.main()
