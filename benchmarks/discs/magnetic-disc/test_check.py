"""Negative controls for the disc evidence and the four-block verdict."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest

from audit import ROOT, check_continuation, check_mpi
from check import compare, limits, pilots, read, window


class Checks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "rows.txt"
        self.original = (ROOT / "v4/linear/channel8.txt").read_text()

    def bad(self, text):
        self.file.write_text(text)
        with self.assertRaises(ValueError):
            read(self.file, "channel", 8, 0, 0, 2)

    def test_heat_accounting_preserves_the_physical_solution(self):
        import heat
        rows, _ = read(ROOT / "v4/linear/channel8.txt", "channel", 8, 0, 0, 2)
        revised = [dict(r, cooled=r["cooled"]+1e-14, total=0.) for r in rows]
        self.assertEqual(heat.compare(rows, revised)[1], 0.)
        with self.assertRaises(ValueError):
            heat.compare(rows, revised[:-1])
        for key in ("pressure", "energy", "maxwell", "gravity_work", "time"):
            changed = list(revised)
            changed[1] = dict(changed[1], **{key: changed[1][key]+1e-12})
            with self.assertRaises(ValueError):
                heat.compare(rows, changed)
        with self.assertRaises(ValueError):
            heat.compare(rows, [dict(r, total=1e-9) for r in revised])

    def test_radial_sampling_of_the_initial_modes(self):
        from sampling import MODES, crossing, radial
        self.assertEqual([radial(m, 10) for m in MODES], [16, -29, 17, 15])
        for n in (12, 16):
            for mode in MODES:
                t = crossing(mode, n)
                self.assertAlmostEqual(abs(radial(mode, t)), n)
                self.assertLess(abs(radial(mode, t - .01)), n)
                self.assertGreater(abs(radial(mode, t + .01)), n)
                self.assertAlmostEqual(crossing(tuple(-i for i in mode), n), t)

    def test_vertical_mean_energy(self):
        from modes import fraction
        good = dict(energy=0.25, vertical_mean_energy=0.125, max_difference=1e-14)
        self.assertEqual(fraction(good, .25), .5)
        for key, value in [("energy", .3), ("vertical_mean_energy", .26),
                           ("vertical_mean_energy", -1e-8), ("max_difference", float("nan"))]:
            with self.assertRaises(ValueError):
                fraction(dict(good, **{key: value}), .25)

    def test_bad_rows(self):
        lines = self.original.splitlines()
        for bad in [lines[:-1], lines[:-2] + lines[-1:], lines[0:3] + lines[4:],
                    lines[:4] + lines[3:], lines[:-2] + lines[-2:-1] + lines[-2:]]:
            self.bad("\n".join(bad))
        for word in ("nan", "inf", "1.0 0", "bogus"):
            self.bad(self.original.replace("1.000000000000e0", word, 1))
        self.bad(self.original.replace("RUN channel", "RUN stable"))
        self.bad(self.original.replace("STATE 8", "STATE 7"))
        self.bad(self.original.replace("COMPLETE 2", "COMPLETE 1"))

    def test_incomplete_is_distinct_from_malformed(self):
        for version in ("v1", "v2"):
            with contextlib.redirect_stdout(io.StringIO()):
                passed = pilots(ROOT / version / "pilots")
            self.assertEqual(list(passed), ["h12s11"])
        raw = (ROOT / "v1/pilots/m12s11.txt").read_text()
        with self.assertRaises(ValueError):
            self.file.write_text(raw.split("Error:")[0])
            read(self.file, "turbulent", 12, 11, 0, 10, True)

    def test_bad_budget_or_negative_primitive(self):
        rows, _ = read(ROOT / "v4/linear/channel8.txt", "channel", 8, 0, 0, 2)
        for key in ("mass", "px", "py", "pz", "total", "centred", "mean_error",
                    "rho_min", "p_min"):
            bad = dict(rows[1])
            bad[key] = 1e-8 if not key.endswith("_min") else 0
            self.assertFalse(limits([rows[0], bad, rows[-1]]), key)

    def test_mpi_digest(self):
        text = (ROOT / "v4/mpi.txt").read_text()
        for line in (3, 7, 9, 10, 11):
            data = text.splitlines()
            data[line] = data[line].replace(data[line].split()[-1 if line < 9 else 0], "0"*64)
            with self.assertRaises(ValueError):
                check_mpi("\n".join(data))

    def test_continuation(self):
        pilot = dict(checkpoint_sha256="1"*64, cpus=6, solver_sha256="2"*64,
                     end_utc="2026-12-26T13:00:00Z")
        tail = dict(pilot, input_sha256=pilot["checkpoint_sha256"], checkpoint_sha256="3"*64,
                    start_utc="2026-12-26T13:01:00Z", end_utc="2026-12-26T13:03:00Z")
        check_continuation(pilot, tail)
        for change in (dict(input_sha256="4"*64), dict(checkpoint_sha256="bad"), dict(cpus=8),
                       dict(start_utc="2026-12-26T12:59:00Z"), dict(solver_sha256="5"*64)):
            with self.assertRaises(ValueError):
                check_continuation(pilot, dict(tail, **change))

    def test_window(self):
        # Synthetic rows exercise accounting only. They are never project evidence.
        sample = dict(mass=0., px=0., py=0., pz=0., total=0., centred=0., face_rms=0.,
                      rho_min=1., p_min=1., mean_error=0., pressure=1., maxwell=0.1,
                      reynolds=0., y_fraction=0.1)
        rows = [dict(sample, energy=0.001 if i == 0 else 0.1, time=i/4) for i in range(241)]
        self.assertTrue(window(rows)[0])
        with self.assertRaises(ValueError):
            window(rows[:-1])
        for bad in [dict(y_fraction=0.099), dict(maxwell=-0.2), dict(reynolds=-0.2),
                    dict(energy=0.01), dict(face_rms=0.1)]:
            changed = [dict(row, **bad) if 120 < i <= 160 else row for i, row in enumerate(rows)]
            self.assertFalse(window(changed)[0])
        # Do not let a large late burst mask the absence of a stationary window.
        changed = [dict(r, energy=0.21) if r["time"] > 40 else r for r in rows]
        self.assertFalse(window(changed)[0])
        changed = [dict(r, maxwell=0.049) if r["time"] > 40 else r for r in rows]
        self.assertFalse(window(changed)[0])
        # A peak at 20 is too late. The 20 sample is outside the measurement window.
        changed = [dict(r, energy=0.001) if r["time"] < 20 else r for r in rows]
        self.assertFalse(window(changed)[0])
        changed = [dict(r, face_rms=0.11) if r["time"] == 20 else r for r in rows]
        self.assertTrue(window(changed)[0])

    def test_seed_and_grid_comparisons(self):
        # Summary columns are E, Maxwell, total stress, y fraction and stress / pressure.
        data = {(n, s): (1., 0.1, 0.25, 0.5, 0.1) for n in (12, 16) for s in (11, 29)}
        data[12, 29] = (1., 0.1, 0.5, 0.5, 0.1)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(compare(data, -0.049))
            self.assertFalse(compare(data, -0.05))
            data[16, 11] = (3., 0.1, 0.25, 0.5, 0.)
            self.assertTrue(compare(data, 0.))
            data[16, 11] = (3.01, 0.1, 0.25, 0.5, 0.)
            self.assertFalse(compare(data, 0.))
            data[16, 11] = (1., 0.1, 0.25, 0.5, 0.31)
            self.assertFalse(compare(data, 0.))


if __name__ == "__main__":
    unittest.main()
