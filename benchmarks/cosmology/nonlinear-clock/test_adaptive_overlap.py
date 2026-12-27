"""Small labelled partitions for the optional final-epoch diagnostic."""

import unittest

from adaptive_overlap import overlap, verify_pair


def measure(candidate, reference, edges=(2, 4, 8)):
    # Large, irregularly named particle IDs also test integer leader ordering.
    ids = [2**63 + 13*i + 1 for i in range(len(reference))]
    return overlap(ids, candidate, reference, edges)


class AdaptiveOverlap(unittest.TestCase):
    def test_identity_and_edges(self):
        sizes = (1, 2, 3, 4, 8, 9)
        groups = [i for i, size in enumerate(sizes) for _ in range(size)]
        result = measure([5-i for i in groups], groups)
        self.assertEqual(result["membership"], dict(
            counts=[2, 2], particles=26, entered=0, left=0, same_group_pairs=74,
            reference_pairs=74, common_pairs=74, added_pairs=0, lost_pairs=0))
        self.assertEqual(result["particle_flow"]["underflow"]["underflow"], 1)
        self.assertEqual(result["balance"]["overflow"]["stationary"], 1)
        self.assertEqual(result["split_leaders"], [])
        self.assertEqual(result["merger_leaders"], [])
        self.assertTrue(all(g["jaccard"] == 1 and g["reciprocal"]
                            for g in result["reference"]["groups"]))

    def test_migration_and_underflow(self):
        # A three-member reference gains a singleton, while a pair dissolves.
        result = measure([2, 2, 2, 2, 1, 0], [1, 1, 1, 0, 2, 2])
        self.assertEqual(result["membership"]["entered"], 1)
        self.assertEqual(result["membership"]["left"], 2)
        self.assertEqual(result["balance"]["2"], dict(
            reference=2, candidate=0, difference=-2, stationary=0, incoming=0,
            outgoing=1, unpaired_candidate=0, unpaired_reference=1))
        self.assertEqual(result["balance"]["4"]["incoming"], 1)
        self.assertEqual(result["reference"]["best"]["2"]["underflow"], 1)
        first, second = result["reference"]["groups"]
        self.assertEqual((first["fraction"], first["fraction_of_best"], first["jaccard"]),
                         (1, 0.75, 0.75))
        self.assertEqual(second["underflow_particles"], 2)
        self.assertFalse(second["reciprocal"])

    def test_split_and_merger(self):
        whole, pieces = [0]*6, [1]*3 + [0]*3
        split = measure(pieces, whole)
        merge = measure(whole, pieces)
        group = split["reference"]["groups"][0]
        self.assertEqual(split["split_leaders"], [2**63+1])
        self.assertEqual(split["merger_leaders"], [])
        self.assertEqual(merge["merger_leaders"], split["split_leaders"])
        self.assertEqual(merge["split_leaders"], [])
        self.assertEqual(group, merge["candidate"]["groups"][0])
        self.assertEqual((group["ties"], group["best_leader"], group["second_shared"]),
                         (2, 2**63+1, 3))
        self.assertTrue(group["reciprocal"])
        self.assertEqual([g["shared"] for g in group["dominated"]], [3, 3])
        self.assertEqual(split["balance"]["2"]["unpaired_candidate"], 1)
        self.assertEqual(merge["balance"]["2"]["unpaired_reference"], 1)
        self.assertEqual(split["membership"]["lost_pairs"], 9)
        self.assertEqual(merge["membership"]["added_pairs"], 9)

    def test_equal_halves(self):
        row = measure([0, 1, 0, 1], [1, 1, 0, 0])
        self.assertEqual(row["reference"]["ties"], 2)
        self.assertEqual(row["candidate"]["ties"], 2)
        self.assertEqual(row["balance"]["2"]["stationary"], 1)
        self.assertEqual(row["membership"]["common_pairs"], 0)
        self.assertEqual(row["split_leaders"] + row["merger_leaders"], [])
        self.assertTrue(all(not g["dominated"] for g in row["candidate"]["groups"]))

    def test_incomplete_or_corrupt_inventory(self):
        for ids, labels, edges in (([5, 5], [0, 0], [1, 2]), ([7, 6], [0, 0], [1, 2]),
                                   ([5, 7], [0], [1, 2]), ([5, 7], [-1, 0], [1, 2]),
                                   ([5, 7], [1, 0], [1, 1])):
            with self.assertRaises(ValueError):
                overlap(ids, labels, [0, 1], edges)

    def test_preserve_original_decision(self):
        row = measure([1, 0, 0], [1, 1, 1])
        bins = {"2": dict(candidate=1, reference=1, passed=False, resolved=False)}
        prior = dict(membership=dict(row["membership"]), haloes=bins)
        verify_pair(row, prior, bins)
        with self.assertRaises(ValueError):
            verify_pair(row, prior, {"2": dict(bins["2"], passed=True)})
        row["balance"]["2"]["candidate"] += 1
        with self.assertRaises(ValueError):
            verify_pair(row, prior, bins)
        row["balance"]["2"]["candidate"] -= 1
        prior["membership"]["entered"] += 1
        with self.assertRaises(ValueError):
            verify_pair(row, prior, bins)


if __name__ == "__main__":
    unittest.main()
