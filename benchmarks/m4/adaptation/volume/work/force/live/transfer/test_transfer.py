"""Exercise the accepted-contact replay and deliberately damage each kind of record."""
import json
import lzma
import math
import unittest

from balance import entropy, entropy_trial, partition, replay as balance_replay
from contact import check_keys, classify
from geometry import CONTACT, endpoints
from transfer import DEFAULT, HERE, LEVELS, METHODS, SOURCE, analyze, budget, sha, split


def alter(text, prefix, field, value, *, last=False):
    lines = text.splitlines()
    indices = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    k = indices[-1 if last else 0]
    row = lines[k].split()
    row[field] = value
    lines[k] = " ".join(row)
    return "\n".join(lines)+"\n"


class TransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seal = json.loads((DEFAULT/"checks.json").read_bytes())
        raw = (DEFAULT/"transfers.json.xz").read_bytes()
        if sha(raw) != cls.seal["archive"]:
            raise ValueError("archive checksum")
        cls.archive = json.loads(lzma.decompress(raw))
        cls.direct = cls.archive["runs"]["direct-1"]

    def compare(self, a, b):
        if isinstance(a, dict):
            self.assertEqual(a.keys(), b.keys())
            for key, value in a.items():
                self.compare(value, b[key])
        elif isinstance(a, list):
            self.assertEqual(len(a), len(b))
            for x, y in zip(a, b, strict=True):
                self.compare(x, y)
        elif isinstance(a, float):
            self.assertTrue(math.isclose(a, b, rel_tol=1e-11, abs_tol=1e-14), (a, b))
        else:
            self.assertEqual(a, b)

    def test_all_live_methods_and_steps(self):
        names = {f"{m}-{n}" for n in LEVELS for m in METHODS}
        self.assertEqual(self.seal["source"], SOURCE)
        self.assertEqual(self.seal["results"].keys(), names)
        self.assertEqual(self.archive["runs"].keys(), names)
        self.assertEqual(self.seal["scripts"].keys(), {"PLAN.md", "transfer.py", "slurm.sh", "submit.py",
                                                        "geometry.py", "contact.py", "CONTACT.md"})
        for name, digest in self.seal["scripts"].items():
            self.assertEqual(digest, sha((HERE/name).read_bytes()))
        for key in sorted(names):
            with self.subTest(case=key):
                method, n = key.split("-")
                row = self.seal["results"][key]
                self.compare(row, analyze(self.archive["runs"][key], method, int(n)))
                contact = self.seal["contact"][key]
                self.compare(contact, classify(self.archive["runs"][key], method, int(n)))
                r, = [v for v in row["intervals"] if v["contact"]]
                self.assertEqual(sum(v["posts"] for v in contact.values()), r["posts"])
                self.assertEqual(sum(v["keys"] for v in contact.values()), r["faces"])
                for species in ("gg", "gd"):
                    for tail in ("", "_abs"):
                        self.assertAlmostEqual(contact["persistent"][species+tail],
                                               r[species]["stable"+tail], delta=1e-14)
                        self.assertAlmostEqual(math.fsum(contact[k][species+tail]
                                               for k in ("born", "retired", "returning")),
                                               r[species]["changed"+tail], delta=1e-14)
                self.assertEqual(sum(r["contact"] for r in row["intervals"]), 1)
                self.assertGreater(row["totals"]["changed_keys"], 0)
                self.assertLessEqual(max(row["errors"].values()), 1e-10)

    def test_box_balance(self):
        results = balance_replay()
        expected = json.loads((DEFAULT/"balance.json").read_bytes())
        self.compare(expected, results)
        self.assertEqual(self.seal["results"].keys(), results.keys())
        for key, row in results.items():
            n = self.seal["results"][key]["level"]
            self.assertEqual(len(row["intervals"]), 2*n)
            self.assertLessEqual(max(row["errors"].values()), 1e-10)

    def test_volume_partition(self):
        # Both rows are normalized. The grid must also integrate correctly.
        rows = [{i: 1/256 for i in range(start, start+256)} for start in (0, 256)]
        cells = [[0.]*8+[.5] for _ in rows]
        partition(budget.Audit(), rows, cells)
        cells[0][8] += .001
        cells[1][8] -= .001
        with self.assertRaisesRegex(ValueError, "volume partition"):
            partition(budget.Audit(), rows, cells)

    def test_entropy_pressure(self):
        gas = [[1., 0., 0., 0., 1.5, 0., 0., 0., 1., 1.]]
        field = [[0.]*6]
        self.assertEqual(entropy(gas), 0.)
        self.assertAlmostEqual(entropy_trial(budget.Audit(), gas, field, [.75], 1.), math.log(.5))
        with self.assertRaisesRegex(ValueError, "trial pressure"):
            entropy_trial(budget.Audit(), gas, field, [2.], 1.)
        gas[0][9] = .9
        with self.assertRaisesRegex(ValueError, "log pressure increment"):
            entropy_trial(budget.Audit(), gas, field, [.25], 1.)

    def test_dependencies(self):
        prior = [int(self.seal["workspace"]["job"]), self.seal["build"]["job"]]
        jobs = iter(self.seal["jobs"])
        seen = set(prior)
        for level in LEVELS:
            group = []
            for method in METHODS:
                for mode in ("live", "live-flow"):
                    job, m, case, n, *after = next(jobs).split()
                    self.assertEqual((m, case, int(n)), (mode, method, level))
                    self.assertEqual(list(map(int, after)), prior)
                    group.append(int(job))
            gate, mode, case, n, *after = next(jobs).split()
            self.assertEqual((mode, case, int(n)), ("audit", "all", level))
            self.assertEqual(list(map(int, after)), group)
            prior = [int(gate)]
            seen.update(group+prior)
        self.assertIsNone(next(jobs, None))
        self.assertEqual(len(seen), 29)

    def test_exact_alignment(self):
        a, b, c = endpoints(0), endpoints(CONTACT), endpoints(8)
        self.assertEqual([len(a), len(b), len(c)], [101, 81, 101])
        self.assertEqual([len(a-c), len(c-a), len((a&c)-b)], [12, 12, 8])
        self.assertEqual([len(a-b), len(c-b)], [20, 20])
        for i in range(9):
            self.assertEqual(endpoints(i), a if i < CONTACT else c)

    def test_wrong_image_and_changed_contact_time(self):
        _, books = split(self.direct, "direct", 1)
        lines = books[0].copy()
        fields = lines[28].split()
        fields[3] = "-1" if fields[3] != "-1" else "0"
        lines[28] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "incorrect periodic image"):
            check_keys(lines, 0, 1)
        with self.assertRaisesRegex(ValueError, "wrong face transitions|incorrect periodic image"):
            check_keys(books[0], 1, 1)

    def test_both_failures_keep_the_checkpoint(self):
        for key, calls in (("late", 2), ("reject", 1)):
            data = self.archive["controls"][key]
            self.assertEqual(sha(data.encode()), self.seal["build"]["controls"][key])
            lines = data.splitlines()
            self.assertEqual(lines[-2:], [f"ROLLBACK {key} {calls} 1", "UNCHANGED"])
            self.assertFalse(any(s.startswith(("FLOW ", "TRANSFERS ", "MAGNETIC ", "WINDOW ")) for s in lines))

    def test_changed_flux_or_sweep(self):
        for k, reason in [(11, "swept volume"), (12, "gas integrals"),
                          (13, "gas integrals"), (16, "gas integrals")]:
            with self.subTest(field=k), self.assertRaisesRegex(ValueError, reason):
                analyze(alter(self.direct, "FLOW ", k, "1.25"), "direct", 1)

    def test_bad_image_or_post(self):
        for k, v, reason in [(3, "9", "face key"), (6, "0", "face history"),
                             (9, "100000", "face history"), (12, "inf", "numeric row")]:
            with self.subTest(field=k), self.assertRaisesRegex(ValueError, reason):
                analyze(alter(self.direct, "FLOW ", k, v), "direct", 1)

    def test_damaged_field_or_pressure(self):
        with self.assertRaisesRegex(ValueError, "pressure"):
            analyze(alter(self.direct, "MAGNETIC ", 2, "2"), "direct", 1)
        with self.assertRaisesRegex(ValueError, "prior physical trace"):
            split(alter(self.direct, "GAS 0 ", -1, "1"), "direct", 1)

    def test_missing_and_repeated_faces(self):
        lines = self.direct.splitlines()
        k = next(i for i, v in enumerate(lines) if v.startswith("FLOW "))
        with self.assertRaisesRegex(ValueError, "transfer header"):
            analyze("\n".join(lines[:k]+lines[k+1:])+"\n", "direct", 1)
        lines[k+1] = lines[k]
        with self.assertRaisesRegex(ValueError, "face key"):
            analyze("\n".join(lines)+"\n", "direct", 1)

    def test_restarted_transfer_and_corrector(self):
        with self.assertRaisesRegex(ValueError, "changed transfer on restart"):
            split(alter(self.direct, "FLOW ", 16, "2", last=True), "direct", 1)
        with self.assertRaisesRegex(ValueError, "transfer header"):
            analyze(alter(self.direct, "TRANSFERS ", -1, "1e-4"), "direct", 1)


if __name__ == "__main__":
    unittest.main()
