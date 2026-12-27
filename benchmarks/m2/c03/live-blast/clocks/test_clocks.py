"""Run as individual standard-library checks before the half-step experiment."""
import io
import struct
import unittest

import clocks as c


def record(step, nsteps):
    a, b = (.02*j/nsteps for j in (step-1, step))
    fields = [struct.pack(">d", x).hex() for x in (a, b, b-a, 2*(b-a), 0.)]
    return io.BytesIO((f"STEP {step} "+" ".join(fields)+"\n").encode())


def example(a):
    d = dict.fromkeys(c.b.DIVERGENCE, a)
    return dict(initial=dict(sha256="x"), peak_deformation=a/4,
                final=dict(divergence_rms=d, dimensionless_divergence_rms=d, magnetic_energy=a),
                comparison=dict(remapped=dict(integrals=dict(gas_energy=a, magnetic_energy=2*a,
                                                             Etot=3*a, press=a/2))))


class Clocks(unittest.TestCase):
    def test_half_and_native(self):
        for j in range(1, 513):
            dt, limit, deformation = c.b.timing(record(j, 512), 16, j, half=True)
            self.assertTrue(0 < dt < limit and deformation == 0.)
            if j % 2 == 0:
                x = c.b.timing(record(j//2, 256), 16, j//2)[0]
                self.assertEqual(x, dt+c.b.timing(record(j-1, 512), 16, j-1, half=True)[0])
        self.assertRaises(ValueError, c.b.timing, record(1, 256), 16, 1, half=True)
        self.assertRaises(ValueError, c.b.timing, record(1, 512), 16, 1)
        self.assertRaises(ValueError, c.b.intervals, 8, True)

    def test_receipt_identity(self):
        tag = "a"*64
        job = dict(args=c.command("planes"), inputs={"solver": tag}, group="hbl27r",
                   name="om26-hbl27r-planes-16.1", cpu=4, threads=4, memory="8Gi",
                   return_code=0, command_sha256=tag, image_sha256=tag,
                   resources=["x86_64", "4", "max 100000", "8589934592"])
        c.receipt(job, "planes", tag)
        self.assertRaises(ValueError, c.command, "seed")
        for change in (dict(args=job["args"][:-1]), dict(threads=1), dict(group="lbl27b"),
                       dict(name="om26-hbl27r-fixed-16.1"), dict(return_code=False),
                       dict(inputs={"solver": "b"*64}), dict(resources=["x86_64", "4", "-", "0"])):
            self.assertRaises(ValueError, c.receipt, dict(job, **change), "planes", tag)

    def test_signed_changes(self):
        a, b = example(2.), example(3.)
        diff = c.contrast(a, b)
        self.assertEqual(diff["native_magnetic"], -1.)
        self.assertEqual(diff["peak_deformation"], -.25)
        self.assertEqual(diff["remapped"]["magnetic_energy"], -2.)
        for k in ("raw", "dimensionless"):
            self.assertEqual(diff[k], dict.fromkeys(c.b.DIVERGENCE, -1.))
        a["initial"]["sha256"] = "y"
        self.assertRaises(ValueError, c.contrast, a, b)


if __name__ == "__main__":
    unittest.main()
