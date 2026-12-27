"""Synthetic controls for the common-clock cooled-sheet comparison."""

from hashlib import sha256
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import check as c
import finer


def null_stream(name, mode, binary):
    gamma = c.GAMMAS[name]
    fixed = mode == "fixed"
    lines = [f"SHEET_COOLED_V1 {name} 32 {mode} {binary}", "COLUMNS " + " ".join(c.COLUMNS)]
    for i in range(17 if fixed else 97):
        state = c.null_state(gamma, i/16, fixed)
        state.update(t=i/16, steps=i*8, maxwell=0., magnetic=0., budget=0., net_gravity=0.,
                     gravity_balance=0., mean_b=0., centred=0., face=0.)
        lines.append("ROW " + " ".join(str(state[k]) for k in c.COLUMNS))
    lines.append("CELLS 1024")
    for i in range(1024):
        x = (i % 32 + 0.5)/4 - 4
        v = -1.5*x
        energy = (state["pressure"]/(gamma-1) + v*v/2)/16
        lines.append(f"CELL 0.0625 0 {v/16} 0 {energy}")
    lines.append("COMPLETE " + binary)
    return ("\n".join(lines)+"\n").encode()


def write_nulls(folder, binary):
    folder.mkdir()
    jobs = {}
    for name in c.GAMMAS:
        for n, mode in c.NULLS:
            key = f"{name}-{n}-{mode}"
            data = null_stream(name, mode, binary)
            (folder/(key+".txt")).write_bytes(data)
            digest = sha256(data).hexdigest()
            jobs[key] = dict(args=["timeout", "900", "./solver", name, str(n), mode],
                             cpu=1, threads=1, memory="2Gi", return_code=0,
                             inputs={"solver": binary}, trailing_lfs_removed=0,
                             archived_sha256=digest, output_sha256=digest)
    (folder/"provenance.json").write_text(json.dumps(
        dict(binaries={"sheet-cooled": binary}, runs=jobs)))


class FinerTests(unittest.TestCase):
    def test_reproduction_bytes(self):
        old = null_stream("g2", "fixed", "a"*64)
        new = null_stream("g2", "fixed", "b"*64)
        self.assertTrue(finer.reproduction(old, new)["passed"])
        for key in (b"ROW ", b"CELL "):
            # Numerically equivalent fields with different original bytes.
            changed = new.replace(key, key+b" ", 1)
            self.assertFalse(finer.reproduction(old, changed)["passed"])
        with self.assertRaises(ValueError):
            finer.reproduction(old, new.split(b"COMPLETE ")[0])

    def test_ladder_mapping(self):
        gamma = 2.
        ref = c.reference(gamma)

        def perturbed(amount):
            rows = [dict(zip(c.MODES, v), outside=0.) for v in ref]
            for row in rows:
                row["pc"] += amount
            return rows

        histories = {(n, "half"): perturbed(0.1*(32/n)**2) for n in finer.SIDES}
        histories[64, "quarter"] = perturbed(0.025)
        histories[64, "faint"] = perturbed(0.025)
        histories[64, "wave"] = perturbed(1.)
        report = finer.comparison(gamma, histories)
        self.assertTrue(report["passed"])
        self.assertEqual(report["sides"], [32, 64, 128])
        self.assertAlmostEqual(report["order"], 2.)
        self.assertEqual(report["differences_64"], {"quarter": 0., "faint": 0.})
        self.assertGreater(report["diagnostic_64_wave_vs_half"], 0.002)
        for mode in ("quarter", "faint"):
            bad = dict(histories)
            bad[64, mode] = perturbed(1.)
            self.assertFalse(finer.comparison(gamma, bad)["passed"])
        histories[128, "half"][-1]["dc"] *= 0.9
        self.assertFalse(finer.comparison(gamma, histories)["passed"])

    def test_simpson_and_sign(self):
        # A cubic density with D' = -k U and V=0 gives an exact quadrature
        # for both the continuity and azimuthal equations on either cadence.
        rows = []
        for i in range(97):
            t = i/16
            row = dict.fromkeys(c.MODES, 0.)
            row.update(t=t, dc=1+(t/6)**3, us=-3*t*t/(216*c.K))
            rows.append(row)
        report = finer.diagnostics(2., rows)
        self.assertEqual(report["signed_final"]["dc"], 2.)
        self.assertLess(report["signed_final_minus_reference"]["dc"], 0.)
        for cadence in ("simpson_16", "simpson_8"):
            self.assertAlmostEqual(report[cadence]["D"], 0.)
            self.assertAlmostEqual(report[cadence]["V"], -0.5/c.K-0.001*c.K*1.5*7.5)
        rows[1]["t"] = 0.
        with self.assertRaises(ValueError):
            finer.simpson(2., rows)

    def test_nulls_only(self):
        with TemporaryDirectory() as root:
            archive = Path(root)
            write_nulls(archive/"rows", "a"*64)
            old = c.review(archive/"rows", True)
            (archive/"nulls.json").write_text(json.dumps(old))
            folder = archive/"finer"
            write_nulls(folder, "b"*64)
            result = finer.review(folder, True, archive)
            self.assertTrue(result["passed"])
            self.assertEqual(len(result["cases"]), 4)
            self.assertEqual(result["comparison"], {})
            self.assertTrue(all(case["repeat"]["passed"] for case in result["cases"].values()))
            # Keep both files and their receipts consistent but break the
            # analytic prediction for one sample in the new null trajectory.
            path = folder/"g53-32-null.txt"
            lines = path.read_text().splitlines()
            words = lines[5].split()
            words[1+c.COLUMNS.index("q")] = str(math.pi)
            lines[5] = " ".join(words)
            path.write_text("\n".join(lines)+"\n")
            receipt = folder/"provenance.json"
            meta = json.loads(receipt.read_text())
            digest = sha256(path.read_bytes()).hexdigest()
            meta["runs"]["g53-32-null"].update(archived_sha256=digest, output_sha256=digest)
            receipt.write_text(json.dumps(meta))
            failed = finer.review(folder, True, archive)
            self.assertFalse(failed["passed"])
            case = failed["cases"]["g53-32-null"]
            self.assertFalse(case["repeat"]["passed"])
            self.assertIn([3/16, "laminar q"], case["sample_failures"])


if __name__ == "__main__":
    unittest.main()
