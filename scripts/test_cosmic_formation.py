"""Run each method independently on REANA with cosmic_formation.py."""
import io
import unittest

import cosmic_formation as c


def table(fields, data):
    return io.StringIO("\t".join(fields)+"\n"+"".join(
        "\t".join(map(str, row))+"\n" for row in data))


def fixture():
    sources = [
        [1, .25, 3, c.YEAR, 3e10, 1.5, 1, 1, c.YEAR, 8.5, 2, .5, 1.5, 1],
        [2, .5, 1, 3*c.YEAR, 5e9, .75, 2, 3, 4*c.YEAR, 6.25, 3, .75, 2.25, 3],
    ]
    births = [
        [[1, .25, c.YEAR, f"{100:032x}", 1.], [2, .5, 4*c.YEAR, f"{102:032x}", .75]],
        [[2, .5, 4*c.YEAR, f"{101:032x}", 1.25]],
    ]
    holes = [[1, .25, .5, .5, 0, .5, 0], [2, .5, .75, 0, .25, .5, .25]]
    return sources, births, holes


def measure(s, b, h):
    return c.measure(table(c.SOURCES, s), [table(c.BIRTHS, shard) for shard in b],
                     table(c.HOLES, h) if h is not None else None, .5, 1, 10.)


class Rates(unittest.TestCase):
    def test_irregular_clock(self):
        report = measure(*fixture())
        self.assertEqual(report["volume_cmpc3"], 8.)
        self.assertEqual(report["duration_years"], 4.)
        first, last = report["history"]
        self.assertEqual(first["rates"]["expected_locked"], 3e10/8)
        self.assertEqual(last["rates"]["expected_locked"], 5e9/8)
        self.assertEqual(report["mean_rates"]["expected_locked"], 2.25*2e10/(4*8))
        self.assertEqual(report["mean_rates"]["sampled_stars"], 3*2e10/(4*8))
        self.assertEqual(report["mean_rates"]["formed"], 3*2e10/(4*8))
        self.assertEqual(report["mean_rates"]["returned"], .75*2e10/(4*8))

    def test_seed_and_gas(self):
        report = measure(*fixture())
        first, last = report["history"]
        self.assertEqual(first["seed_msun"], 1e10)
        self.assertEqual(first["rates"]["bh_accreted"], 0)
        self.assertEqual(last["bh_msun"], 1.5e10)
        self.assertEqual(report["mean_rates"]["bh_accreted"], .25*2e10/(4*8))
        self.assertEqual(last["gas_msun"]+last["stellar_msun"]+last["bh_msun"], 2e11)
        self.assertEqual(report["max_relative_baryon_error"], 0.)

    def test_layout_change(self):
        s, b, h = fixture()
        merged = [b[0][0], b[1][0], b[0][1]]
        self.assertEqual(measure(s, b, h), measure(s, [merged], h))
        self.assertEqual(measure(s, b, h), measure(s, [*b, []], h))
        self.assertEqual(c.birth_files(["births.tsv"]), ["births.tsv"])
        for files in ([], ["births-rank-000001.tsv"], ["births.tsv", "births-rank-000000.tsv"]):
            with self.assertRaises(ValueError):
                c.birth_files(files)

    def test_bad_shards(self):
        for field, value in [(0, 1), (1, .4), (2, 5*c.YEAR), (3, f"{100:032x}"),
                             (3, "abc"), (4, 1.4)]:
            s, b, h = fixture()
            b[1][0][field] = value
            with self.assertRaises(ValueError):
                measure(s, b, h)
        s, b, h = fixture()
        with self.assertRaises(ValueError):
            measure(s, b[:1], h)
        with self.assertRaises(ValueError):
            measure(s, [*b, [[2, .5, 4*c.YEAR, f"{103:032x}", .75]]], h)

    def test_quiescent(self):
        row = [1, 1., 0, 3*c.YEAR, 0, 0, 0, 0, 3*c.YEAR, 10, 0, 0, 0, 0]
        self.assertEqual(measure([row], [[]], None)["mean_rates"], dict.fromkeys(c.RATES, 0.))
        with self.assertRaises(ValueError):
            measure([], [[]], None)

    def test_bad_budget(self):
        for field, value in [(0, 3), (1, .25), (2, 2), (3, 0), (4, 1e10), (5, .7), (6, 3),
                             (7, 4), (8, c.YEAR), (9, 6.2), (10, 2.5), (11, .8),
                             (12, "nan"), (13, "inf")]:
            s, b, h = fixture()
            s[1][field] = value
            with self.assertRaises(ValueError):
                measure(s, b, h)

    def test_bad_sink(self):
        s, b, h = fixture()
        for bad in (None, h[:-1], h+[h[-1]]):
            with self.assertRaises(ValueError):
                measure(s, b, bad)
        for i in range(len(h[-1])):
            s, b, h = fixture()
            h[-1][i] = 3
            with self.assertRaises(ValueError):
                measure(s, b, h)

    def test_partial_and_nonfinite(self):
        for body in ("a\ta\n1\t2\n", "a\n1", "a\nnan\n", "b\n1\n"):
            with self.assertRaises(ValueError):
                list(c.rows(io.StringIO(body), ["a"]))
        for h, length in [(0, 1.), (.5, -1), (float("inf"), 1.), (.5, float("nan"))]:
            with self.assertRaises(ValueError):
                c.measure(None, [], None, h, length)


if __name__ == "__main__":
    unittest.main()
