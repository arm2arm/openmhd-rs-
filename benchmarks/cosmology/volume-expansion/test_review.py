"""Small synthetic controls for review.py. No simulation or native archive needed."""
import gzip
from hashlib import sha256
import math
from pathlib import Path
import tempfile
import unittest

import review as r


def record(tag, **fields):
    names = r.COLUMNS[tag].split()
    if fields.keys() - set(names):
        raise ValueError("unexpected synthetic column")
    return tag+" "+" ".join(f"{key}={fields.get(key, 0)}" for key in names)


def cube():
    return [dict(zip(("lo", "hi", "ix", "iy", "iz"), key), mass=0., volume=0.)
            for key in r.face_keys()]


def field(x=0., phi=0.):
    return dict(x=x, y=0., z=0., phi=phi)


def uniform(regime):
    """Fixed product geometry, no force or flow, constant nonzero potential."""
    lines = [record("CASE", version=1, regime=regime, seed="uniform", pm=30, steps=2)]
    u = -r.MASS
    for i in range(3):
        tau, a = r.clock(regime, i, 2)
        if i:
            for side in ("open", "close"):
                lines.append(record("FORCE", i=i, side=side, nodes=100, entries=90,
                                    evaluations=100000, pm_energy=u, u=u, half_m_phi=u))
                for label in r.SPECIES:
                    lines.extend(record("FIELD", i=i, side=side, species=label, id=j, phi=-2)
                                 for j in range(27))
            lines.extend(record("FACE", i=i, **f) for f in cube())
            k0, drift, k1 = r.factors(regime, i, 2)
            lines.append(record("STEP", i=i, k0=k0, drift=drift, k1=k1,
                                expansion=u*(a-r.clock(regime, i-1, 2)[1])))
        lines.append(record("STATE", i=i, sha=f"{i:064x}", tau=tau, a=a, mg=r.GAS, md=r.DM,
                            eg=r.PRESSURE/(r.GAMMA-1), rho_min=r.GAS, p_min=r.PRESSURE,
                            p_phys_min=r.PRESSURE/a**5,
                            entropy=math.log(r.PRESSURE)-r.GAMMA*math.log(r.GAS)))
        for k, label in enumerate(("GAS", "DM")):
            lines.extend(record(label, i=i, id=j, **r.initial("uniform", j)[k]) for j in range(27))
    change = u*(r.clock(regime, 2, 2)[1]-r.clock(regime, 0, 2)[1])
    lines.append(record("END", steps=2, expansion=change, seconds=3, rss_kib=4096))
    return ("\n".join(lines)+"\n").encode()


class Review(unittest.TestCase):
    def test_clock(self):
        for steps in (2, 4):
            self.assertEqual(r.factors("static", 1, steps), (1/(2048*steps), 1/(1024*steps), 1/(2048*steps)))
            intervals = [r.factors("expanding", j+1, steps) for j in range(steps)]
            self.assertAlmostEqual(math.fsum(d for _, d, _ in intervals), 1/1024, places=14)
            self.assertAlmostEqual(math.fsum(x+y for x, _, y in intervals),
                                   2/(2-1/2048)-1, places=14)
            self.assertTrue(all(0 < x < y for x, _, y in intervals))

    def test_initial_modes(self):
        gas, dm = zip(*(r.initial("offset", i) for i in range(27)))
        c, s = r.mode(gas, True)
        self.assertAlmostEqual(c, 0.08*(3*math.sin(math.pi/3)/math.pi)**2)
        self.assertAlmostEqual(s, 0.)
        dc, ds = r.mode(dm, False)
        self.assertGreater(min(dc, ds), 0.)
        r.geometry(gas)
        gas[3]["cx"] += 1e-4
        with self.assertRaisesRegex(ValueError, "centroid"):
            r.geometry(gas)
        first = dict(gas_cos=1, gas_sin=0, dm_cos=0, dm_sin=2)
        last = dict(gas_cos=0, gas_sin=3, dm_cos=4, dm_sin=0)
        growth = r.growth(first, last)
        self.assertEqual(growth["gas"]["amplitude_ratio"], 3)
        self.assertAlmostEqual(growth["dm"]["phase_change"], -math.pi/2)

    def test_reciprocal_force(self):
        bodies = dict(gas=[dict(mass=1.)], dm=[dict(mass=2.)])
        values = dict(gas=[field(2., -4.)], dm=[field(-1., -1.)])
        row = dict(nodes=54, entries=27, evaluations=100000, pm_energy=-2., diagonal=-0.5,
                   short_gas=-0.75, short_cross=-0.5, short_points=-0.25, u=-3.,
                   half_m_phi=-3., gx=2., gy=0., gz=0., dx=-2., dy=0., dz=0., net=0., a_max=2.)
        r.check_force(row, values, bodies, "offset")
        for key in ("gx", "net", "diagonal", "short_cross", "u", "half_m_phi"):
            with self.assertRaises(ValueError):
                r.check_force(dict(row, **{key: row[key]+1e-8}), values, bodies, "offset")
        for key, value in (("nodes", 1_000_001), ("evaluations", 500_000_001)):
            with self.assertRaisesRegex(ValueError, "budget"):
                r.check_force(dict(row, **{key: value}), values, bodies, "offset")

    def test_face_incidence(self):
        rows = cube()
        self.assertEqual(len(rows), 81)
        edge = next(f for f in rows if (f["lo"], f["hi"]) == (0, 2))
        self.assertEqual(edge["ix"], -1)
        edge.update(mass=0.25, volume=0.125)
        old = [dict(mass=1., volume=1.) for _ in range(27)]
        new = [dict(g) for g in old]
        new[0].update(mass=0.75, volume=1.125)
        new[2].update(mass=1.25, volume=0.875)
        a = [field(phi=1.)] + [field() for _ in range(26)]
        b = [field(phi=-2.)] + [field() for _ in range(26)]
        result = r.faces(rows, old, new, a, b, 0.25, 0.5)
        self.assertEqual(result["mass_error"], 0.)
        self.assertEqual(result["face_work"], -0.09375)
        edge["ix"] = 1
        with self.assertRaisesRegex(ValueError, "misoriented"):
            r.faces(rows, old, new, a, b, 0.25, 0.5)

    def test_kick_work(self):
        # Gas q changes from 1 to 2 on opening and 3 to 2 on closing.
        # Point q changes from 0 to -1 to -2 and crosses the periodic seam.
        old = dict(gas=[dict(mass=2., px=2., py=0., pz=0.)],
                   dm=[dict(mass=1., x=0.125, y=0., z=0., qx=0., qy=0., qz=0.)])
        new = dict(gas=[dict(old["gas"][0], px=4.)],
                   dm=[dict(old["dm"][0], x=0.875, qx=-2.)])
        opened = dict(gas=[field(4.)], dm=[field(-4.)])
        closed = dict(gas=[field(-2.)], dm=[field(-2.)])
        args = (old, new, opened, closed, 0.25, 0.25, 0.5)
        self.assertEqual(r.kicks(*args), dict(gas_work=-2., dm_work=2.))
        new["dm"][0]["x"] += 1e-5
        with self.assertRaisesRegex(ValueError, "particle drift"):
            r.kicks(*args)

    def test_uniform_packet(self):
        for regime in ("static", "expanding"):
            packet = uniform(regime)
            case = regime, "uniform", 30, 2
            result, _ = r.read(packet, case)
            self.assertEqual(result["totals"]["defect"], 0.)
            self.assertAlmostEqual(result["replay_closure"], 0.)
            for before, after in ((b"GAS i=0 id=1 ", b"GAS i=0 id=2 "),
                                  (b"rho_error=0 ", b"rho_error=nan "),
                                  (b"gcl=0 ", b"gcl=1e-6 "),
                                  (b"FIELD i=2 side=close", b"FIELD i=2 side=open"),
                                  (b"rss_kib=4096", b"rss_kib=3000000")):
                self.assertIn(before, packet)
                with self.assertRaises(ValueError):
                    r.read(packet.replace(before, after, 1), case)
            with self.assertRaises(ValueError):
                r.read(packet+b"END\n", case)

    def test_receipts(self):
        case = ("static", "uniform", 30, 2)
        binary = "b"*64
        raw = b"example"
        packed = gzip.compress(raw)
        job = dict(args=["timeout", "900", "./solver", "static", "uniform", "30", "2"],
                   inputs={"solver": binary}, cpu=1, threads=1, memory="2Gi", return_code=0,
                   resources=["x86_64", "1", "max 100000", "2147483648"], compression="gzip",
                   archived_sha256=sha256(packed).hexdigest(), output_sha256=sha256(raw+b"\n").hexdigest(),
                   trailing_lfs_removed=1)
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder/"static-uniform-30-2.txt.gz").write_bytes(packed)
            self.assertEqual(r.receipt(folder, case, job, binary), raw)
            for k, v in (("cpu", 2), ("archived_sha256", binary), ("return_code", 1),
                         ("trailing_lfs_removed", 0), ("args", job["args"]+["--refine"])):
                with self.assertRaises(ValueError):
                    r.receipt(folder, case, dict(job, **{k: v}), binary)

    def test_refinement(self):
        self.assertFalse(r.refinement({"status": "budget"}, None, None, None, 0.)["measured"])
        bodies = {key: [dict(mass=i+1.) for i in range(27)] for key in r.SPECIES}
        base = {key: [field() for _ in range(27)] for key in r.SPECIES}
        fine = {key: [field() for _ in range(27)] for key in r.SPECIES}
        fine["gas"][1] = field(3., -2.)
        fine["dm"][1] = field(-3.)
        rms = 3/math.sqrt(27)
        row = dict(status="ok", evaluations=300000, gas_rms=rms, dm_rms=rms,
                   gas_max=3., dm_max=3., du=-1., u=-2., half_m_phi=-2., net=0., identity=0.)
        data = r.refinement(row, base, fine, bodies, -1.)
        self.assertEqual(data["sites"]["gas"]["force_delta"], (6., 0., 0.))
        self.assertAlmostEqual(data["sites"]["gas"]["weighted_rms"], math.sqrt(18/378))
        with self.assertRaises(ValueError):
            r.refinement(dict(row, du=1.), base, fine, bodies, -1.)

    def test_scope(self):
        self.assertEqual([len(list(r.cases(k))) for k in r.SCOPES], [1, 4, 5, 8])
        for case in r.cases("expanding"):
            required = case[1:] == ("offset", 30, 4)
            self.assertEqual("--restart" in r.arguments(case), required)
            self.assertEqual("--refine" in r.arguments(case), required)
        with self.assertRaises(ValueError):
            list(r.cases("invalid"))


if __name__ == "__main__":
    unittest.main()
