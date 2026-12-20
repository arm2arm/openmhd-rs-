import unittest

from verify_owners import segment, stage


def encode(row):
    fields = row.split()
    if fields[0] == "OWNER":
        fields[3] = str(int(fields[3]) * 262144)
    return " ".join(fields)


def example():
    return [encode(row) for row in [
        "ROLLBACK 0 0 2", "ROLLBACK 1 0 2",
        "OWNER 0 0 1 0 0 0 0 0 0 0", "OWNER 1 0 1 0 0 0 0 0 0 0",
        "OWNER 0 0 2 32 10 5 1 4 2 1", "OWNER 1 0 2 32 22 3 1 1 0 4",
        "OWNER 0 0 3 0 0 1 0 0 0 0", "OWNER 1 0 3 0 0 7 0 0 0 0",
        "OWNER 0 0 4 65 29 0 0 0 0 0", "OWNER 1 0 4 65 36 0 0 0 0 0",
        "JOINT 0 2 4 1000 64 65 0.9 1e-14 2e-15 2180 1",
        "JOINT 1 2 4 1180 64 65 0.9 1e-14 2e-15 2180 1",
    ]]


class Tests(unittest.TestCase):
    def test_exact_native_ticks(self):
        self.assertEqual(list(map(stage, [262144, 524288, 786432, 1048576])), [1, 2, 3, 4])
        for value in (0, 1, 262143, 524289, 1048577):
            with self.assertRaises(ValueError):
                stage(value)

    def test_interleaving(self):
        result = segment(reversed(example()), 2, 0, 1)
        self.assertEqual(result["commits"], [39, 58])
        self.assertEqual(result["windows"][0]["sent_pending"], 2)

    def test_rejects_missing_rank_or_tick(self):
        for i in range(len(example())):
            rows = example()
            rows.pop(i)
            with self.assertRaises(ValueError):
                segment(rows, 2, 0, 1)

    def test_rejects_incorrect_totals_and_clock(self):
        for row in ["OWNER 0 0 2 32 11 5 1 4 2 1", "OWNER 0 0 2 32 10 5 1 3 2 1",
                    "OWNER 0 0 2 32 10 5 0 4 2 1", "OWNER 0 0 2 32 10 1 1 4 2 1",
                    "OWNER 1 0 2 32 10 5 1 4 2 1"]:
            rows = example()
            rows[4] = encode(row)
            with self.assertRaises(ValueError):
                segment(rows, 2, 0, 1)


if __name__ == "__main__":
    unittest.main()
