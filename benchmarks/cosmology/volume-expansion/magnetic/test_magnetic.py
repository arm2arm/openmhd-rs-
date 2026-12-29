"""Synthetic controls for the moving-volume expansion replay. No native files required."""
from hashlib import sha256
import math
from pathlib import Path
import tempfile
import unittest

import magnetic as m
from magnetic import v


def record(tag, **fields):
    names = {**v.COLUMNS, **m.ADDED}[tag].split()
    if fields.keys()-set(names):
        raise ValueError("unexpected synthetic column")
    return tag+" "+" ".join(f"{key}={fields.get(key, 0)}" for key in names)


def cube():
    return [dict(zip(("lo", "hi", "ix", "iy", "iz"), key),
                 mass=0., px=0., py=0., pz=0., energy=0., bx=0., by=0., bz=0.)
            for key in v.face_keys()]


def cells(a, guide):
    gas = []
    for i in range(v.N):
        g, _ = v.initial("uniform", i)
        g.update(ax=0., ay=0., az=0., phi=0., bx=0., by=math.sqrt(a)*guide, bz=0.)
        g["energy"] += a*guide**2/(2*v.N)
        gas.append(g)
    return gas


def source_data(a, b, guide, side):
    x, y = cells(a, guide), cells(b, guide)
    integral = guide**2/2
    row = dict(side=side, a=a, b=b, integral=integral, work=(b-a)*integral,
               pressure_error=0., flux_error=0.)
    data = []
    for g, h in zip(x, y):
        c = dict(px=0., py=0., pz=0., e0=g["energy"], e1=h["energy"], p0=v.PRESSURE, p1=v.PRESSURE)
        for key in (*m.A, "phi", *m.B):
            c[key+"0"], c[key+"1"] = g[key], h[key]
        data.append(c)
    return row, data


def uniform(regime, field):
    """Stationary, analytic null with nonzero gravitational binding and no net force."""
    guide = m.FIELDS[field]
    lines = [record("CASE", version=2, regime=regime, seed="uniform", pm=30, steps=2,
                    field=field, guide=guide)]
    u = -v.MASS
    for i in range(3):
        tau, a = v.clock(regime, i, 2)
        if i:
            start = v.clock(regime, i-1, 2)[1]
            middle = math.sqrt(start*a)
            for side in ("open", "close"):
                lines.append(record("FORCE", i=i, side=side, nodes=100, entries=90,
                                    evaluations=10000, pm_energy=u, u=u, half_m_phi=u))
                for label in v.SPECIES:
                    lines.extend(record("FIELD", i=i, side=side, species=label, id=j, phi=-2)
                                 for j in range(v.N))
            for side, left, right in (("open", start, middle), ("close", middle, a)):
                src, data = source_data(left, right, guide, side)
                lines.append(record("SOURCE", i=i, **src))
                lines.extend(record("SRC", i=i, side=side, id=j, **r) for j, r in enumerate(data))
            for side in ("predictor", "corrector"):
                lines.append(record("STAGE", i=i, side=side, rho_min=v.GAS, p_min=v.PRESSURE,
                                    by=guide*math.sqrt(middle)))
            lines.extend(record("FACE", i=i, **f) for f in cube())
            k0, drift, k1 = v.factors(regime, i, 2)
            lines.append(record("STEP", i=i, k0=k0, drift=drift, k1=k1,
                                expansion=u*(a-start), magnetic=(a-start)*guide**2/2))
        eb = a*guide**2/2
        lines.append(record("STATE", i=i, sha=f"{i:064x}", tau=tau, a=a, mg=v.GAS, md=v.DM,
                            eg=v.PRESSURE/(v.GAMMA-1)+eb, rho_min=v.GAS, p_min=v.PRESSURE,
                            p_phys_min=v.PRESSURE/a**5, eb=eb, by=guide,
                            entropy=math.log(v.PRESSURE)-v.GAMMA*math.log(v.GAS)))
        lines.extend(record("GAS", i=i, id=j, **g) for j, g in enumerate(cells(a, guide)))
        lines.extend(record("DM", i=i, id=j, **v.initial("uniform", j)[1]) for j in range(v.N))
    da = v.clock(regime, 2, 2)[1]-v.clock(regime, 0, 2)[1]
    lines.append(record("END", steps=2, expansion=u*da, magnetic=da*guide**2/2,
                        seconds=1, rss_kib=8192))
    return ("\n".join(lines)+"\n").encode()


class Magnetic(unittest.TestCase):
    def test_release(self):
        for scope, count in zip("abcd", (2, 6, 8, 12)):
            cases = list(m.cases(scope))
            self.assertEqual(len(set(cases)), count)
            for group, (regime, seed, field, steps) in cases:
                self.assertEqual(m.GROUPS[group], (regime, seed))
                self.assertIn(steps, (2,) if seed == "uniform" else (2, 4))
                self.assertIn(field, ("zero", "guide"))
        with self.assertRaises(ValueError):
            list(m.cases("invalid"))

    def test_receipt(self):
        group, case = next(m.cases("a"))
        binary = "b"*64
        job = dict(args=["timeout", "900", "./solver", "magnetic", "static", "uniform", "zero", "2"],
                   group="vmg27a", name="om26-vmg27a-static-uniform-zero-2.1",
                   inputs={"solver": binary}, cpu=1, threads=1, memory="2Gi", return_code=0,
                   resources=["x86_64", "1", "max 100000", "2147483648"], command_sha256="e"*64,
                   image_sha256="a"*64, trailing_lfs_removed=1,
                   archived_sha256=sha256(b"row").hexdigest(), output_sha256=sha256(b"row\n").hexdigest())
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder/(v.name(case)+".txt")).write_bytes(b"row")
            self.assertEqual(m.receipt(folder, group, case, job, binary), b"row\n")
            for key, value in (("group", "vmg27b"), ("args", job["args"][:-1]+["4"]),
                               ("archived_sha256", binary), ("return_code", 1), ("output_sha256", binary),
                               ("memory", "4Gi"), ("inputs", {"solver": "f"*64})):
                with self.assertRaises(ValueError):
                    m.receipt(folder, group, case, dict(job, **{key: value}), binary)

    def test_uniform(self):
        for regime in ("static", "expanding"):
            cases = [m.read(uniform(regime, field), (regime, "uniform", field, 2)) for field in m.FIELDS]
            result = m.compare(*cases)
            a, b = [v.clock(regime, i, 2)[1] for i in (0, 2)]
            self.assertAlmostEqual(result["magnetic"], (b-a)*m.GUIDE**2/2, places=16)
            self.assertAlmostEqual(result["states"][-1]["material"], 0., places=15)
            self.assertAlmostEqual(result["defect"], 0., places=15)

    def test_source(self):
        a, b = .25, .5625
        row, entries = source_data(a, b, m.GUIDE, "open")
        gas = cells(a, m.GUIDE)
        field = [dict(x=0., y=0., z=0.) for _ in gas]
        gas[0].update(ax=.5, phi=2.)
        entries[0].update(ax0=.5, ax1=.75, phi0=2., phi1=6.75)
        values = m.source(row, entries, gas, field, a, b, 0.)
        self.assertAlmostEqual(values["reconstructed_work"], (b-a)*m.GUIDE**2/2)
        for k in ("ax1", "phi1", "by1", "p0", "px", "e1"):
            bad = [dict(entries[0], **{k: entries[0][k]+1e-5})]+entries[1:]
            with self.assertRaises(ValueError):
                m.source(row, bad, gas, field, a, b, 0.)
        with self.assertRaises(ValueError):
            m.source(dict(row, work=-row["work"]), entries, gas, field, a, b, 0.)

    def test_divergence(self):
        gas = cells(1., 0.)
        for i, g in enumerate(gas):
            g["bx"] = (0., 1., -1.)[i % 3]
        trace, mean, limited = next(m.divergences(gas))
        self.assertAlmostEqual(trace, 3.)
        self.assertAlmostEqual(mean, 3.)
        self.assertAlmostEqual(limited, 4.5)
        # Centroid samples of Bx=x on a stretched mesh give slope one on
        # the middle plane. The two periodic face sums separately vanish.
        for i, g in enumerate(gas):
            g["x"] = (.1, .5, .76)[i % 3]
        for i, (g, h) in enumerate(zip(gas, m.widths(gas))):
            g["volume"] = math.prod(h)
            l, r = next(m.neighbours(i))
            g["bx"] = (gas[l]["x"]-(i % 3 == 0)+2*g["x"]+gas[r]["x"]+(i % 3 == 2))/4
        values = list(m.divergences(gas))
        self.assertAlmostEqual(values[1][0], 1.)
        for k in (1, 2):
            self.assertAlmostEqual(math.fsum(g["volume"]*d[k] for g, d in zip(gas, values)), 0.)

    def test_sweeps(self):
        old = cells(1., 0.)
        new = [dict(g) for g in old]
        for j, g in enumerate(new):
            for d, key in enumerate(v.XYZ):
                if j//3**d % 3 == 0:
                    g[key] += .02*(d+1)
        for g, h in zip(new, m.widths(new)):
            g["volume"] = math.prod(h)
        rows = cube()
        m.sweeps(rows, old, new)
        self.assertGreater(rows[0]["volume"], 0.)
        self.assertLess(next(f["volume"] for f in rows if (f["lo"], f["hi"]) == (0, 2)), 0.)
        zero = [dict(phi=0.) for _ in old]
        checked = v.faces(rows, old, new, zero, zero, 1., 1.)
        self.assertLess(checked["volume_error"], 1e-14)
        with self.assertRaises(ValueError):
            m.sweeps(rows[:-1], old, new)

    def test_flux(self):
        rows = cube()
        old, new = cells(1., 0.), cells(1., 0.)
        start = source_data(1., 1., 0., "open")[1]
        end = source_data(1., 1., 0., "close")[1]
        rows[0].update(mass=1e-6, energy=3e-7, pz=-2e-6, bx=1e-7)
        for j, sign in ((0, -1), (1, 1)):
            new[j]["mass"] += sign*1e-6
            end[j]["e0"] += sign*3e-7
            end[j]["pz"] -= sign*2e-6
        data = m.flux(rows, old, new, start, end)
        self.assertLess(max(data["max_abs"].values()), 1e-14)
        self.assertAlmostEqual(data["target_to_curl_max"], v.N*1e-7)
        rows[0]["pz"] *= -1
        with self.assertRaisesRegex(ValueError, "incidence pz"):
            m.flux(rows, old, new, start, end)

    def test_reject(self):
        case = ("static", "uniform", "zero", 2)
        raw = uniform("static", "zero")
        for before, after in ((b"GAS i=0 id=1 ", b"GAS i=0 id=2 "),
                              (b"field=zero", b"field=guide"),
                              (b"SRC i=1 side=open id=0", b"SRC i=1 side=close id=0"),
                              (b"div_face=0 ", b"div_face=nan "),
                              (b"FIELD i=2 side=close", b"FIELD i=2 side=open"),
                              (b"gcl=0 ", b"gcl=1e-6 "),
                              (b"screened=0\n", b"screened=0.1\n"),
                              (b"defect=0 ", b"defect=1e-7 ")):
            self.assertIn(before, raw)
            with self.subTest(before=before), self.assertRaises(ValueError):
                # Both stage rows change, so the accepted corrector is covered.
                m.read(raw.replace(before, after), case)
        with self.assertRaises(ValueError):
            m.read(raw+b"END\n", case)


if __name__ == "__main__":
    unittest.main()
