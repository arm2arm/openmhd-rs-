"""Synthetic live-wave controls, independent of archived files."""
import unittest

import live


def series(case):
    n, side, count, limit = live.extent.SPECS[case]
    rows = []
    for j in range(1, count+1):
        a, tau, work = .25+j/256, j/64, j/4096
        if j > count//2:
            rows.append(("CONTINUE", [j, tau, a, work]))
        if not limit:
            rows.append(("TRANSVERSE", [j, 0.]))
        rows.append(("SOLVE", [j, 1/n**2, 1e-12, 3e-12, 0., 0.]))
        rows.append(("EXPAND", [n, j, a, tau, .7, 1., 0., 0., 0., work, work, 0., 0., 0.]))
    if limit:
        rows.extend(("MODE", [i, (i % n + .5)/n, 0., 0.]) for i in range(n*side**2))
    return rows


class Live(unittest.TestCase):
    def test_live_continuation(self):
        for case in (live.extent.HOMOGENEOUS, "alfven_8"):
            rows = series(case)
            history, count, solve = live.continuation(case, rows)
            self.assertEqual((len(history), count), (16, 8))
            self.assertEqual(solve["scale"], 1/64)
            self.assertTrue(solve["residual_pass"])
            k = next(i for i, row in enumerate(rows) if row[0] == "CONTINUE")
            for column in range(4):
                changed = rows[k][1].copy()
                changed[column] += 1e-9
                with self.assertRaises(ValueError):
                    live.continuation(case, rows[:k] + [("CONTINUE", changed)] + rows[k+1:])

    def test_live_sequence(self):
        for case in (live.extent.HOMOGENEOUS, "alfven_16_half_step"):
            rows = series(case)
            k = next(i for i, row in enumerate(rows) if row[0] == "CONTINUE")
            for changed in (rows[:k]+rows[k+1:], rows[:k]+rows[k:k+1]+rows[k:],
                            rows[:k]+[rows[k+1], rows[k]]+rows[k+2:], rows[:-1]):
                with self.assertRaises(ValueError):
                    live.continuation(case, changed)
            next(v for tag, v in rows if tag == "SOLVE")[1] *= 2
            with self.assertRaises(ValueError):
                live.continuation(case, rows)

    def test_live_comparison(self):
        before = [[0.] * 14]
        exact = [[1., 0.], [0., 1.]]
        reset = (exact, exact)
        for shift, expected in ((.999e-8, True), (1e-8, False), (1.1e-8, False)):
            changed = ([[1., shift], [shift/2, 1.]], exact)
            result = live.compare(before, before, changed, reset)
            self.assertEqual(result["passed"], expected)
            self.assertAlmostEqual(result["relative_changes"][1], shift/2)
        now = [[0.] * 13 + [1e-10]]
        row = live.compare(now, before, None, None)
        self.assertEqual(row["expand_changes"]["div_limited"], 1e-10)
        self.assertFalse(row["passed"])
        self.assertTrue(live.compare(before, before, None, None)["passed"])
        with self.assertRaises(ValueError):
            live.compare(now, before*2, reset, reset)

    def test_live_sources(self):
        data = {"SOURCE": [.1, .1, -.1, 0., 0.], "RESTART": [2/1024, .1, 0.]}
        self.assertTrue(live.source_checks(data)["passed"])
        for tag, i, bad in (("SOURCE", 1, .11), ("SOURCE", 2, .1),
                            ("SOURCE", 3, 1e-10), ("SOURCE", 4, 1e-12),
                            ("RESTART", 0, 1/1024), ("RESTART", 1, 0.),
                            ("RESTART", 2, -1e-12)):
            copy = {k: row.copy() for k, row in data.items()}
            copy[tag][i] = bad
            self.assertFalse(live.source_checks(copy)["passed"])
        data["SOURCE"][0] = float("nan")
        with self.assertRaises(ValueError):
            live.source_checks(data)

    def test_live_inventory(self):
        binaries = dict(magnetic_expansion="1"*64, fixed_expansion="2"*64)
        jobs = {k: dict(name=k, inputs={"solver": binaries[b]}, args=["./solver", k])
                for k, b in live.CASES.items()}
        self.assertEqual(len(jobs), 15)
        jobs["live_inventory"] = dict(inputs={}, args=["python3", "-B", "test_live.py"])
        meta = dict(binaries=binaries, revision="a"*40, profile="release",
                    lto="off", codegen_units=16, runs=jobs)
        self.assertEqual(live.inventory(meta), binaries)
        jobs["extra"] = jobs["live_alfven_8"]
        with self.assertRaises(ValueError):
            live.inventory(meta)
        del jobs["extra"], jobs["extent_rejects_incompatible_sources_atomically"]
        with self.assertRaises(ValueError):
            live.inventory(meta)


if __name__ == "__main__":
    unittest.main()
