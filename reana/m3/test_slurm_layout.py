"""Controls for the layout evidence required by the inter-node reducer."""

import json
import unittest

from mpi_reduce import compare_topologies
from slurm_layout import PREFIX, placements


class SlurmLayoutTests(unittest.TestCase):
    def setUp(self):
        self.case = dict(ranks=4, threads=1, repeats=2, slurm_nodes=["a", "b"], writer_node="a")
        self.rows = [dict(repetition=rep, rank=rank, node=node, hostname=node, cpus=[rank % 2])
                     for rep in range(2) for rank, node in enumerate(("a", "a", "b", "b"))]

    def check_records(self):
        return placements("\n".join(PREFIX + json.dumps(row) for row in self.rows), self.case)

    def test_independent_cpu_masks_across_nodes(self):
        self.assertEqual(self.check_records()[1], self.rows[4:])

    def test_all_ranks_on_one_node_is_rejected(self):
        for row in self.rows:
            row["node"] = "a"
        with self.assertRaisesRegex(ValueError, "registered nodes"):
            self.check_records()

    def test_one_host_under_two_node_labels_is_rejected(self):
        for row in self.rows:
            row["hostname"] = "a"
        with self.assertRaisesRegex(ValueError, "distinct operating system hosts"):
            self.check_records()

    def test_cpu_overlap_on_one_node_is_rejected(self):
        self.rows[1]["cpus"] = [0]
        with self.assertRaisesRegex(ValueError, "distinct CPUs"):
            self.check_records()

    def test_writer_must_run_on_rank_zero(self):
        self.case["writer_node"] = "b"
        with self.assertRaisesRegex(ValueError, "rank zero"):
            self.check_records()

    def test_every_repetition_needs_every_rank(self):
        self.rows.pop()
        with self.assertRaisesRegex(ValueError, "registered nodes"):
            self.check_records()

    def test_topology_ratio_requires_matching_ownership(self):
        one = dict(job_id="1", seconds=8, case=dict(self.case, reference=False, nodes=1, slurm_nodes=["a"]))
        two = dict(job_id="2", seconds=10, case=dict(self.case, reference=False, nodes=2))
        science = {"1": {"mesh.csv": b"geometry", "ownership.csv": b"owners"},
                   "2": {"mesh.csv": b"geometry", "ownership.csv": b"owners"}}
        self.assertEqual(compare_topologies([one, two], science, "job_id")["sparse"]["two_node_time_ratio"], 1.25)
        science["2"]["ownership.csv"] = b"other owners"
        with self.assertRaisesRegex(ValueError, "ownership mismatch"):
            compare_topologies([one, two], science, "job_id")


if __name__ == "__main__":
    unittest.main()
