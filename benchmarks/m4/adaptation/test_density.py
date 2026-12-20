import unittest

from verify_density import entity, history, pending_coverage
from verify_owners import ledger


def sample():
    rows = []
    for i in range(16):
        owner = site = "-"
        count = 64
        action, low, high = "Keep", .01, .02
        if i < 4:
            site = entity(77, i//2)
            if i % 2:
                action, owner, low = "Merge", site, .005
            else:
                action, owner, count, high = "Split", entity(40, 4), 65, .03
        values = [low, high, 1., 1., 1.] + [.4, .01, .02, .03]*3 + [0., 0., 0., .9, 1e-14]
        rows.append(f"DENSITY {i} {action} {owner} {site} {count} " + " ".join(map(str, values)))
    return rows


class Density(unittest.TestCase):
    def test_coverage_is_per_segment(self):
        segments = {"prefix": {"windows": [{"sent_pending": 0}]},
                    "restart": {"windows": [{"sent_pending": 1}]}}
        self.assertEqual(pending_coverage(segments), {"prefix": False, "restart": True})

    def test_age_and_divergence(self):
        report = history(sample())
        self.assertEqual(report["counts"], dict(Split=2, Merge=2, Keep=12))
        self.assertEqual(report["next_block_retirements"], 2)
        self.assertEqual(report["exceedances"]["face_mean"], 48)

    def test_corruption(self):
        for row, col, value in [
            (0, 3, entity(40, 64)), (2, 4, entity(77, 0)), (1, 3, entity(40, 1)),
            (0, 6, "0.001"), (0, 7, "0.02"), (5, 5, "65"), (2, 1, "1"),
            (3, 10, "1.1"), (14, 11, "0.41"), (2, 16, "-1"), (1, 19, "inf"),
            (2, 23, "1e-5"), (2, 25, "1e-9"), (2, 26, "0"), (2, 27, "1e-11"),
        ]:
            with self.subTest(block=row, field=col), self.assertRaises(ValueError):
                lines = sample()
                fields = lines[row].split()
                fields[col] = value
                lines[row] = " ".join(fields)
                history(lines)

    def test_ledger_tracks_changing_counts(self):
        rows = [f"OWNER 0 {i} {tick*262144} {due} {due} {mid} {mid} 0 0 0"
                for i, size in [(32, 63), (33, 64)]
                for tick, due in enumerate([0, 32, 0, size], 1)
                for mid in [int(tick == 2)]]
        self.assertEqual(ledger(rows, 1, {32: 63, 33: 64})["commits"], [191])
        for bad in [{32: 63, 33: 63}, {0: 63, 1: 64}, {32: 63}]:
            with self.assertRaises(ValueError):
                ledger(rows, 1, bad)


if __name__ == "__main__":
    unittest.main()
