"""Negative controls for stratified evidence replay."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest

import check
import controls


class Checks(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "rows"
        shutil.copytree(check.ROOT, self.root)

    def test_refined_case_inputs_and_temporal_comparison(self):
        import refinement
        with redirect_stdout(io.StringIO()):
            data = refinement.load(self.root)
            complete = set(data)
            missing = dict(data)
            missing.pop(("cooled-half", 96))
            with self.assertRaises(ValueError):
                refinement.compare(missing)
            # Controlled inputs isolate a grid disagreement from a step error.
            clean = {case: [dict(row, transverse=(2e-7 if case[1] == 48 else 2.4e-7)) for row in rows]
                     for case, rows in data.items()}
            self.assertEqual(set(clean), complete)
            self.assertTrue(refinement.compare(clean))
            for key, field in [(("cooled", 144), "transverse"),
                               (("adiabatic-half", 96), "transverse"),
                               (("cooled-half", 96), "height")]:
                changed = dict(clean)
                changed[key] = clean[key][:-1] + [dict(clean[key][-1])]
                changed[key][-1][field] *= 1.2
                self.assertFalse(refinement.compare(changed))
            clean["cooled-half", 96][0]["flux"] += 1e-14
            with self.assertRaises(ValueError):
                refinement.compare(clean)

    def test_mismatched_comparison_source(self):
        import refinement
        path = self.root / "induction" / "states.json"
        states = json.loads(path.read_text())
        states["channel24"]["checkpoints"][-1] = states["channel48"]["checkpoints"][-1]
        path.write_text(json.dumps(states))
        with self.assertRaises(ValueError):
            refinement.load(self.root)

    def test_bad_evolution(self):
        path = self.root / "cases/channel24.txt"
        before = path.read_text().splitlines()
        for lines in (before[:-1], before[:3] + before[4:], before[:3] + before[2:],
                      before[:-2] + ["STATE 8 480 abc", before[-1]]):
            path.write_text("\n".join(lines))
            with self.assertRaises(ValueError):
                check.read(path, "channel", 24)
        for word in ("nan", "inf", "0 0"):
            fields = before[4].split()
            fields[4] = word
            path.write_text("\n".join(before[:4] + [" ".join(fields)] + before[5:]))
            with self.assertRaises(ValueError):
                check.read(path, "channel", 24)

    def test_thresholds(self):
        rows = check.read(self.root / "cases/cooled48.txt", "cooled", 48)
        self.assertTrue(check.bounds(rows))
        for key in check.BUDGET:
            self.assertFalse(check.bounds([dict(rows[-1], **{key: -1e-9})]))
        for key, limit in [("centred", 1e-10), ("flux", 1e-10), ("face_rms", 0.1),
                           ("p_min", 0), ("rho_min", 0)]:
            self.assertFalse(check.bounds([dict(rows[-1], **{key: limit})]))

    def test_archived_failure(self):
        old = self.root / "first"
        check.verify(old, first=True)
        with self.assertRaises(ValueError):
            check.read(old / "cases/channel24.txt", "channel", 24)
        file = old / "manifest.json"
        m = json.loads(file.read_text())
        m["records"]["cases/channel24.txt"]["status"] = 0
        file.write_text(json.dumps(m))
        with self.assertRaises(ValueError):
            check.verify(old, first=True)

    def test_mpi_change(self):
        file = self.root / "mpi.txt"
        lines = file.read_text().splitlines()
        lines[7] = lines[7][:-1] + ("a" if lines[7][-1] != "a" else "0")
        file.write_text("\n".join(lines) + "\n")
        meta = self.root / "manifest.json"
        info = json.loads(meta.read_text())
        info["mpi_sha256"] = hashlib.sha256(file.read_bytes()).hexdigest()
        meta.write_text(json.dumps(info))
        with self.assertRaises(ValueError):
            check.verify(self.root)

    def test_physical_failure(self):
        folder = self.root / "cases"
        path = folder / "channel96.txt"
        lines = path.read_text().splitlines()
        words = lines[-3].split()
        words[check.HEADER.split().index("ux") + 1] = "0.001"
        lines[-3] = " ".join(words)
        path.write_text("\n".join(lines))
        with redirect_stdout(io.StringIO()):
            self.assertFalse(check.report(folder))

    def test_vacuum_column(self):
        folder = self.root / "controls"
        path = folder / "modulated.txt"
        lines = path.read_text().splitlines()
        for i, line in enumerate(lines):
            if "COLUMN 0 true 128" in line:
                lines[i] = line.rsplit(" ", 1)[0] + " 0.0049"
        path.write_text("\n".join(lines))
        with redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
            controls.report(folder)


if __name__ == "__main__":
    unittest.main()
