"""Synthetic, archive-free controls for the joint expansion reader."""
from hashlib import sha256
import json
import math
from pathlib import Path
import tempfile
import unittest

import joint as j


def homogeneous(name, i):
    a, tau = j.clock(i)
    guide = j.SCALES[name]
    energy = j.PRESSURE/(j.GAMMA-1)+a*guide**2/2
    return dict(a=a, tau=tau, gas_mass=j.GAS, dm_mass=j.DM, gas_E=energy,
                rho_min=j.GAS, rho_max=j.GAS, p_min=j.PRESSURE, p_max=j.PRESSURE,
                by=guide, W_B=(a-j.START)*guide**2/2,
                mesh_pair=-.375*j.MASS, mesh_self=-.1, tree=-.125*j.MASS)


def bodies(name, i):
    row = homogeneous(name, i)
    gas, dm = [], []
    for k in range(j.COUNT):
        x, y, z = j.site(k, True)
        gas.append(dict(x=x, y=y, z=z, volume=1/j.COUNT, m=j.GAS/j.COUNT,
                        jx=0., jy=0., jz=0., E=row["gas_E"]/j.COUNT,
                        Ax=0., Ay=0., Az=0., phi=0., Bx=0., By=math.sqrt(row["a"])*row["by"],
                        Bz=0., gx=0., gy=0., gz=0., potential=-1.))
        x, y, z = j.site(k, False)
        dm.append(dict(x=x, y=y, z=z, m=j.DM/j.COUNT, qx=0., qy=0., qz=0.,
                       gx=0., gy=0., gz=0., potential=-1.))
    return gas, dm


def capture(name, changes=None):
    guide = j.SCALES[name]
    magnetic = .5*guide**2
    lines = [f"EXPANDING_GUIDE_V1 {name} 8 32 32 {guide:.17e}"]

    def put(tag, i, data):
        values = dict(data)
        values.update((changes or {}).get((tag, i), {}))
        lines.append(f"{tag} {i} "+" ".join(str(values.get(k, 0.)) for k in j.FIELDS[tag].split()))

    for i in range(33):
        if i:
            a, b = j.clock(i-1)[0], j.clock(i)[0]
            f = j.factors(a, b)
            put("STEP", i, dict(f, cfl=.25, B0=magnetic, B1=magnetic,
                                WB0=(f["mid"]-a)*magnetic, WB1=(b-f["mid"])*magnetic))
        put("ROW", i, homogeneous(name, i))
        if i in (0, 32):
            lines.append("CELLS 512")
            for tag, rows in zip(("GAS", "DM"), bodies(name, i)):
                for k, c in enumerate(rows):
                    put(tag, k, c)
        if i >= 16:
            lines.append(f"RESTART {i} {i:064x} {i:064x}")
    return ("\n".join(lines)+"\nEND 32\n").encode("ascii")


class Joint(unittest.TestCase):
    def test_clock(self):
        drift = kick = 0.
        for i in range(1, 33):
            a, b = j.clock(i-1)[0], j.clock(i)[0]
            f = j.factors(a, b)
            self.assertLess(a, f["mid"])
            self.assertLess(f["mid"], math.sqrt(a*b))
            self.assertAlmostEqual(4*(1/math.sqrt(a)-1/math.sqrt(f["mid"])), f["dt"], places=13)
            drift += f["dt"]
            kick += f["before"]+f["after"]
        self.assertAlmostEqual(drift, 4-8/math.sqrt(5))
        self.assertAlmostEqual(kick, math.sqrt(5)/2-1)
        self.assertAlmostEqual(j.clock(32)[1], drift)
        for key in ("tau", "a"):
            data = homogeneous("guide", 11)
            data[key] += 2e-13
            row = dict.fromkeys(j.FIELDS["ROW"].split(), 0.)
            row.update(data)
            audit = j.Audit()
            j.boundary(audit, 11, row, j.GUIDE)
            self.assertEqual([x["check"] for x in audit.failed], [key])

    def test_divergence(self):
        # A periodic triangle has unit centred slopes away from the turns.
        # On the cell next to a turn the slope correction contributes 1/4.
        for d in range(3):
            wave = [abs(4-(i//(8**d) % 8)) for i in range(512)]
            field = [tuple(x if k == d else 0 for k in range(3)) for x in wave]
            self.assertEqual(j.divergences(field), dict(div_ls=1., div_face=1., div_limited=1.25))
            transverse = [v[1:]+v[:1] for v in field]
            self.assertEqual(j.divergences(transverse), dict.fromkeys(j.DIV, 0.))
        with self.assertRaises(ValueError):
            j.divergences(field[1:])

    def test_endpoints(self):
        gas, dm = bodies("guide", 32)
        row = dict.fromkeys(j.FIELDS["ROW"].split(), 0.)
        row.update(homogeneous("guide", 32))
        dm[0]["x"] = 1.-1e-15
        audit = j.Audit()
        recovered = j.endpoint(audit, 32, row, gas, dm, j.GUIDE)
        self.assertEqual(audit.failed, [])
        self.assertAlmostEqual(recovered["half_mass_potential"], -.5*j.MASS)
        self.assertAlmostEqual(recovered["recovered"]["p_max"], j.PRESSURE)
        gas[-1]["By"] *= .9
        dm[-1].update(qz=1e-6, gx=1e-6, potential=1.)
        j.endpoint(audit, 32, row, gas, dm, j.GUIDE)
        failed = {x["check"] for x in audit.failed}
        self.assertTrue({"cell_pressure", "cell_field", "cell_div_face", "endpoint_pair",
                         "owner_speed", "owner_acceleration"} <= failed)

    def test_history(self):
        good = capture("guide")
        report = j.history(good, "guide")
        self.assertTrue(report["passed"], report["failed"])
        self.assertEqual(len(report["checkpoints"]), 17)
        self.assertAlmostEqual(report["physical_ratios"]["by"], .64)
        self.assertAlmostEqual(report["physical_ratios"]["p_min"], .32768)
        # Opposite tiny work errors cancel in the total and satisfy the
        # absolute bound. Both individual relative limits must still fail.
        a, b = j.clock(0)[0], j.clock(1)[0]
        mid, magnetic = j.factors(a, b)["mid"], j.GUIDE**2/2
        halves = dict(WB0=(mid-a)*magnetic+1e-14, WB1=(b-mid)*magnetic-1e-14)
        report = j.history(capture("guide", {("STEP", 1): halves}), "guide")
        self.assertEqual({x["check"] for x in report["failed"]},
                         {"relative_source_work_0", "relative_source_work_1"})
        broken = capture("guide", {("STEP", 7): dict(cfl=0., WB0=0., dt=.12, face_error=1e-11),
                                    ("ROW", 9): dict(W_B=0., div_limited=1e-9, tree=-.3)})
        broken = broken.replace(f"RESTART 16 {16:064x}".encode(), f"RESTART 16 {8:064x}".encode())
        report = j.history(broken, "guide")
        self.assertFalse(report["passed"])
        failed = {x["check"] for x in report["failed"]}
        self.assertTrue({"restart_mismatch", "relative_magnetic_work", "source_work_0", "defect",
                         "cfl", "dt", "face_error", "div_limited"} <= failed)
        for bad in (good.replace(b"DM 511 ", b"DM 510 ", 1), good+b"END 32\n",
                    good.replace(b"ROW 12 ", b"ROW 13 ", 1), good.replace(b"STEP 1 ", b"STEP 1 nan ", 1)):
            with self.assertRaises(ValueError):
                j.history(bad, "guide")

    def test_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            binary, jobs = "a"*64, {}
            for name in j.SCALES:
                raw = capture(name)
                (root/(name+".txt")).write_bytes(raw)
                jobs[name] = dict(args=["./solver", name, "32"], inputs={"solver": binary},
                                  cpu=1, threads=1, memory="2Gi", return_code=0,
                                  resources=["x86_64", "1", "max 100000", "2147483648"],
                                  archived_sha256=sha256(raw).hexdigest(),
                                  output_sha256=sha256(raw+b"\n").hexdigest(), trailing_lfs_removed=1)
            meta = dict(binaries={"expanding-guide": binary}, revision="f"*40,
                        profile="release", lto="off", codegen_units=16, runs=jobs)
            (root/"provenance.json").write_text(json.dumps(meta))
            report = j.review(root)
            self.assertTrue(report["passed"])
            self.assertAlmostEqual(report["cases"]["zero"]["physical_ratios"]["rho_min"], .512)
            for change in (dict(cpu=2), dict(threads=0), dict(memory="4Gi"), dict(return_code=1),
                           dict(args=["./solver", "guide", "32"]), dict(inputs={"solver": "f"*64}),
                           dict(output_sha256="b"*64), dict(archived_sha256="b"*64)):
                with self.assertRaises(ValueError):
                    j.receipt(root, "zero", dict(jobs["zero"], **change), binary)
            (root/"guide.txt").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                j.review(root)


if __name__ == "__main__":
    unittest.main()
