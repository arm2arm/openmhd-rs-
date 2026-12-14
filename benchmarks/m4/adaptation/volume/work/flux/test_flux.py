"""Verify the frozen smooth trajectories, the Fourier implementation and damage controls."""
import gzip
import json
import math
import unittest

from audit import DATA, HERE, LEVELS, METHODS, MOTIONS, SOURCE, measure, sha
from modes import DX, N, V, boxes, derivative, field, xyz


def change(text, prefix, index, value, *, occurrence=0):
    lines = text.splitlines()
    indices = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    k = indices[occurrence]
    row = lines[k].split()
    row[index] = value
    lines[k] = " ".join(row)
    return "\n".join(lines)+"\n"


class OperatorTests(unittest.TestCase):
    def test_constant_volume_and_translation(self):
        for d in (0., 1/8192, 1/1024):
            rows = boxes(d)
            for box in rows:
                self.assertAlmostEqual(sum(box.values()), 1.)
            for i in range(N):
                self.assertAlmostEqual(sum(row.get(i, 0.) for row in rows), 1.)

    def test_poisson_and_stencil_on_a_cosine(self):
        x = [math.tau*DX*xyz(i)[0] for i in range(N)]
        mode = list(map(math.cos, x))
        source = [V*(1+.25*y) for y in mode]
        for i, p in enumerate(field(source)):
            self.assertAlmostEqual(p, -.25*mode[i]/math.pi, places=13)
        for i, g in enumerate(field(source, 1)):
            self.assertAlmostEqual(g, -.5*math.sin(x[i]), places=13)
        for k in (2, 3):
            self.assertLess(max(map(abs, field(source, k))), 1e-13)
        for method, ratio in (("constant", 1.), ("linear", 1.5)):
            for i, q in enumerate(derivative(mode, 0, method)):
                self.assertAlmostEqual(q, -ratio*math.sin(x[i])/DX, places=13)

    def test_periodic_adjoint(self):
        u = [math.cos(3.14*i) for i in range(N)]
        v = [math.sin(.141*i) for i in range(N)]
        for method in ("constant", "linear"):
            for k in range(3):
                a, b = derivative(u, k, method), derivative(v, k, method)
                self.assertAlmostEqual(sum(x*y for x, y in zip(u, b)),
                                       -sum(x*y for x, y in zip(v, a)), delta=1e-12)


class WaveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seal = json.loads((DATA/"checks.json").read_bytes())
        raw = (DATA/"waves.json.gz").read_bytes()
        if sha(raw) != cls.seal["archive"]:
            raise ValueError("archive checksum")
        cls.runs = json.loads(gzip.decompress(raw))
        cls.control = cls.runs["drift-linear-1"]

    def compare(self, saved, fresh):
        if isinstance(saved, dict):
            self.assertEqual(saved.keys(), fresh.keys())
            for key, value in saved.items():
                self.compare(value, fresh[key])
        elif isinstance(saved, list):
            self.assertEqual(len(saved), len(fresh))
            for x, y in zip(saved, fresh, strict=True):
                self.compare(x, y)
        elif isinstance(saved, float):
            self.assertTrue(math.isclose(saved, fresh, rel_tol=1e-11, abs_tol=1e-14), (saved, fresh))
        else:
            self.assertEqual(saved, fresh)

    def test_every_registered_wave(self):
        expected = {f"{m}-{f}-{n}" for m in MOTIONS for f in METHODS for n in LEVELS}
        self.assertEqual(self.runs.keys(), expected)
        self.assertEqual(self.seal["cases"].keys(), expected)
        self.assertEqual(self.seal["source"], SOURCE)
        self.assertEqual(self.seal["scripts"].keys(),
                         {"PLAN.md", "modes.py", "audit.py", "run_case.py", "slurm.sh", "submit.py"})
        for file, digest in self.seal["scripts"].items():
            self.assertEqual(sha((HERE/file).read_bytes()), digest)
        for key in sorted(expected):
            case, n = key.rsplit("-", 1)
            with self.subTest(key=key):
                row = measure(self.runs[key], case, int(n))
                self.compare(self.seal["cases"][key], row)
                self.assertLessEqual(max(row["errors"].values()), 1e-10)
                if n == "2":
                    self.assertEqual(self.seal["cases"][case+"-1"]["entropy_decreases"], 0)

    def test_particle_and_gas_forces_are_both_checked(self):
        for tag, k, reason in (("GAS 0 ", 7, "gas acceleration"), ("PART 0 ", 9, "particle acceleration"),
                               ("PART 0 ", 12, "pair acceleration"), ("SAMPLE 0 ", 5, "potential energy")):
            with self.assertRaisesRegex(ValueError, reason):
                measure(change(self.control, tag, k, "4."), "drift-linear", 1)

    def test_wrong_force_or_mesh(self):
        for other in ("fixed-linear", "drift-constant", "drift-spectral"):
            with self.assertRaises(ValueError):
                measure(change(self.control, "WAVE ", 1, other), other, 1)

    def test_bad_flux_pressure_or_restart(self):
        for tag, k, reason in (("MAGNETIC 0 ", 2, "gas pressure"), ("GAS 0 ", 11, "initial gas"),
                               ("FLOW ", 3, "periodic image"), ("FLOW ", 11, "rigid sweep"),
                               ("FLOW ", 12, "gas integrals"), ("FLOW ", 16, "gas integrals")):
            with self.assertRaisesRegex(ValueError, reason):
                measure(change(self.control, tag, k, "5." if k != 3 else "5"), "drift-linear", 1)
        # The opening gas is also checked against the analytic state.
        # Damage the second sample to reach the independent pressure check.
        with self.assertRaisesRegex(ValueError, "gas pressure"):
            measure(change(self.control, "GAS 0 ", 11, "5.", occurrence=1), "drift-linear", 1)
        with self.assertRaisesRegex(ValueError, "restarted trajectory"):
            measure(change(self.control, "FLOW ", 12, "1.", occurrence=-1), "drift-linear", 1)

    def test_incomplete_or_rescheduled_trace(self):
        with self.assertRaisesRegex(ValueError, "joint restart"):
            measure(self.control.split("RESUME")[0], "drift-linear", 1)
        with self.assertRaisesRegex(ValueError, "constant field divergence"):
            measure(change(self.control, "ENDPOINT 0 ", -1, "1"), "drift-linear", 1)
        with self.assertRaisesRegex(ValueError, "face history"):
            measure(change(self.control, "FLOW ", 6, "3"), "drift-linear", 1)
        for k, value in ((2, "2"), (3, "0"), (3, "127")):
            with self.assertRaisesRegex(ValueError, "two gas clocks"):
                measure(change(self.control, "SMOOTH ", k, value), "drift-linear", 1)


if __name__ == "__main__":
    unittest.main()
