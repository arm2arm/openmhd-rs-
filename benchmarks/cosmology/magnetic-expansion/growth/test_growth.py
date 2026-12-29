"""Analytic controls for the warm growth reader. No archived inputs needed."""
from hashlib import sha256
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import growth as g

j = g.j


def fixture(guide=0.):
    """Sample a single warm initial profile. Set constant potential and zero force."""
    n = 8
    volume = 1/n**3
    sinc = math.sin(math.pi/n)/(math.pi/n)
    gas, dm, field, pressure, rho = [], [], [], [], []
    for index in range(n**3):
        x, y, z = j.site(index, True)
        factor = 1+.001*sinc*math.cos(math.tau*x)
        rho.append(g.GAS*factor)
        p = g.PRESSURE*factor**g.GAMMA
        pressure.append(p)
        field.append((0., guide, 0.))
        mass = volume*rho[-1]
        q = -.0005*sinc*math.sin(math.tau*x)/math.tau
        energy = volume*(p/(g.GAMMA-1)+.125*guide**2)+.5*mass*q*q
        gas.append(dict(x=x, y=y, z=z, volume=volume, m=mass, jx=mass*q, jy=0., jz=0.,
                        E=energy, Ax=0., Ay=0., Az=0., phi=0., Bx=0., By=.5*guide, Bz=0.,
                        gx=0., gy=0., gz=0., potential=-1.))
        x, y, z = j.site(index, False)
        shift = -.001*math.sin(math.tau*x)/math.tau
        dm.append(dict(x=x+shift, y=y, z=z, m=g.DM*volume, qx=.5*shift, qy=0., qz=0.,
                       gx=0., gy=0., gz=0., potential=-1.))
    row = dict.fromkeys(j.FIELDS["ROW"].split(), 0.)
    row.update(a=.25, gas_mass=g.GAS, dm_mass=g.DM,
               max_speed=.0005/math.tau, rho_min=min(rho), rho_max=max(rho),
               p_min=min(pressure), p_max=max(pressure), gas_E=math.fsum(c["E"] for c in gas),
               dm_T=.5*math.fsum(c["m"]*c["qx"]**2 for c in dm),
               mesh_pair=-.5*(g.GAS+g.DM), by=guide)
    return row, gas, dm, g.coefficients(gas, dm, field, pressure, guide)


def stationary():
    """Frozen nonzero modes should fail both growth checks despite perfect accounting."""
    row, gas, dm, modes = fixture()
    lines = ["EXPANDING_WARM_V1 warm-zero 8 32 32 0"]

    def put(tag, i, data):
        values = [str(data.get(k, 0.)) for k in j.FIELDS[tag].split()]
        lines.append(f"{tag} {i} "+" ".join(values))

    for i in range(33):
        a, tau = j.clock(i)
        if i:
            put("STEP", i, dict(j.factors(j.clock(i-1)[0], a), cfl=.5))
        put("ROW", i, dict(row, a=a, tau=tau))
        for r in range(3):
            values = [s for series in g.SERIES for s in (modes[series][r].real, modes[series][r].imag)]
            lines.append(f"MODE {i} {r+1} "+" ".join(map(str, values)))
        if i in (0, 32):
            lines.append("CELLS 512")
            for tag, cells in (("GAS", gas), ("DM", dm)):
                for index, cell in enumerate(cells):
                    put(tag, index, cell)
        if i >= 16:
            lines.append(f"RESTART {i} {i:064x} {i:064x}")
    return ("\n".join(lines)+"\nEND 32\n").encode("ascii")


class Growth(unittest.TestCase):
    def test_reference(self):
        for guide in (0., g.GUIDE):
            trajectory, checks = g.reference(guide, 64)
            self.assertEqual(len(trajectory), 65)
            self.assertLess(max(checks.values()), 1e-11)
            self.assertEqual(trajectory[0], (1.,)*4)
        self.assertLess(trajectory[-1][0], g.HYDRO[0])
        # Magnetic pressure depends on compression from the initial state.
        def acceleration(density, field):
            return g.rhs(math.log(.25), (density, 1., 1., 1.), field, .12)[1]
        self.assertEqual(acceleration(1., g.GUIDE), acceleration(1., 0.))
        self.assertAlmostEqual(acceleration(2., g.GUIDE)-acceleration(2., 0.), -math.pi**2/4, places=13)
        for t, state in enumerate(g.integrate(0., 0., 256)):
            self.assertLess(max(abs(v-1.25**(t/256)) for v in state), 1e-11)

    def test_modes(self):
        _, _, _, modes = fixture(g.GUIDE)
        amp = .001*math.sin(math.pi/8)/(math.pi/8)
        self.assertLess(abs(modes["gas"][0]-amp), 1e-14)
        self.assertLess(abs(modes["qx"][0]+.5j*amp/math.tau), 1e-14)
        self.assertGreater(abs(modes["dm"][1]), 0.)
        self.assertLess(max(map(abs, modes["gas"][1:])), 1e-14)
        self.assertEqual(modes["by"], [0j]*3)
        # A nonzero phase and starting magnetic offset must survive the ratio.
        start = {k: list(v) for k, v in modes.items()}
        a = complex(.003, -.004)
        start["gas"][0] = a
        start["by"][0] = complex(1e-7, 2e-7)
        modes["gas"][0] = 1.2*a
        modes["by"][0] = start["by"][0]+.2*g.GUIDE*a
        data = g.measure(modes, start, (1.2, 1., 1.25, 1.), g.GUIDE, g.END)
        self.assertLess(data["growth"]["by"]["induction_residual"]["amplitude"], 1e-14)
        self.assertAlmostEqual(data["growth"]["gas"]["amplitude"], 1.2)
        start["gas"][0] = 0j
        with self.assertRaises(ValueError):
            g.measure(modes, start, (1.,)*4, 0., .25)

    def test_endpoints(self):
        row, gas, dm, modes = fixture(g.GUIDE)
        audit = j.Audit()
        result = g.endpoint(audit, 0, row, gas, dm, 8, g.GUIDE, modes)
        self.assertEqual(audit.failed, [])
        self.assertAlmostEqual(result["magnetic_integral"], .5*g.GUIDE**2, places=15)
        dm[0]["x"] += .001
        gas[10]["E"] *= .98
        modes["by"][2] += 1e-4j
        g.endpoint(audit, 0, row, gas, dm, 8, g.GUIDE, modes)
        self.assertTrue({"initial_site", "initial_pressure", "fourier_by", "fourier_dm"} <=
                        {f["check"] for f in audit.failed})
        # Test the separate 16³ stencil including clipping at the two turns.
        wave = [abs(8-i % 16) for i in range(16**3)]
        self.assertEqual(g.divergence([(v, 0., 0.) for v in wave], 16),
                         dict(div_ls=1., div_face=1., div_limited=1.25))
        self.assertEqual(g.divergence([(0., v, 0.) for v in wave], 16), dict.fromkeys(j.DIV, 0.))

    def test_budget(self):
        a, b = [j.clock(i)[0] for i in (0, 1)]
        exact = j.factors(a, b)
        # Nonzero magnetic perturbations, equal and opposite gravity work
        # and a changing binding. No homogeneous defect criterion applies.
        integral = g.GUIDE**2
        w0 = (exact["mid"]-a)*integral
        w1 = (b-exact["mid"])*1.5*integral
        kick = 1e-6
        step = dict.fromkeys(j.FIELDS["STEP"].split(), 0.)
        step.update(**exact, cfl=.5, B0=integral, B1=1.5*integral, WB0=w0, WB1=w1,
                    gas_kick=kick, dm_kick=-kick, face_work=3*kick)
        start = dict(gas_E=.1, dm_T=.01, mesh_pair=-.001, tree=-.02, W_B=0., W_G=0.)
        end = dict(start, gas_E=.1+kick+w0+w1, dm_T=.01-kick, W_B=w0+w1, tree=-.019)
        audit = j.Audit()
        changes = g.budget(audit, 1, 32, start, end, step, g.GUIDE, integral, {})
        self.assertEqual(audit.failed, [])
        self.assertAlmostEqual(changes["defect"], (a+b)*.001/2, places=14)
        self.assertAlmostEqual(changes["mismatch"], -2*kick, places=14)
        # Cancelling errors in the two halves must not disappear.
        bad = dict(step, WB0=w0+1e-14, WB1=w1-1e-14, face_error=1e-9)
        g.budget(audit, 1, 32, start, end, bad, g.GUIDE, 2*integral, {})
        self.assertTrue({"integral_continuity", "relative_source_work_0", "relative_source_work_1",
                         "face_error"} <= {f["check"] for f in audit.failed})

    def test_history(self):
        raw = stationary()
        result = g.history(raw, "warm-zero", 8, 32)
        self.assertFalse(result["passed"])
        self.assertEqual({x["check"] for x in result["failures"]}, {"gas_growth", "dm_growth"})
        self.assertEqual(len(result["checkpoints"]), 17)
        self.assertEqual(len(result["rows"]), 33)
        changed = raw.replace(f"RESTART 16 {16:064x}".encode(), f"RESTART 16 {6:064x}".encode())
        self.assertTrue(g.equal_null(raw, changed))
        self.assertFalse(g.equal_null(raw, raw.replace(b"ROW 16 ", b"ROW 17 ")))
        self.assertIn("restart_mismatch", {x["check"] for x in g.history(
            changed, "warm-zero", 8, 32)["failures"]})
        for bad in (raw.replace(b"MODE 1 1 ", b"MODE 1 2 "), raw.replace(b"ROW 1 ", b"ROW 2 "),
                    raw.replace(b"DM 511 ", b"DM 510 "), raw+b"END 32\n",
                    raw.replace(b"MODE 0 1 ", b"MODE 0 1 nan ")):
            with self.assertRaises(ValueError):
                g.history(bad, "warm-zero", 8, 32)
        audit = j.Audit()
        g.below(audit, 32, "phase", -.02, .02)
        self.assertEqual(len(audit.failed), 1)

    def test_receipts(self):
        self.assertEqual([len(g.inventory(k)) for k in ("null", "8", "16")], [2, 6, 10])
        with TemporaryDirectory() as root:
            directory = Path(root)
            key, binary = "warm-guide-16-64", "b"*64
            raw = b"sample\n"
            case = g.inventory("16")[key]
            path = directory/(key+".txt")
            path.write_bytes(raw)
            job = dict(args=["./solver", "warm-guide", "16", "64"], cpu=1, threads=1,
                       memory="2Gi", inputs={"solver": binary}, return_code=0,
                       resources=["x86_64", "1", "max 100000", "2147483648"],
                       trailing_lfs_removed=1, archived_sha256=sha256(raw).hexdigest(),
                       output_sha256=sha256(raw+b"\n").hexdigest())
            self.assertEqual(g.receipt(directory, key, job, binary, case), raw)
            for change in (dict(threads=4), dict(cpu=2), dict(memory="6Gi"), dict(return_code=1),
                           dict(inputs={"solver": "f"*64}), dict(archived_sha256="b"*64),
                           dict(args=job["args"][:-1]+["32"]), dict(output_sha256="d"*64)):
                with self.assertRaises(ValueError):
                    g.receipt(directory, key, dict(job, **change), binary, case)
            path.write_bytes(b"other\n")
            with self.assertRaises(ValueError):
                g.receipt(directory, key, job, binary, case)


if __name__ == "__main__":
    unittest.main()
