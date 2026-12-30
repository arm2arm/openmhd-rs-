"""Independent reader checks including nonconsecutive world ranks."""
import unittest
from cosmic_profile import read


def log():
    lines = []
    for group in ((0, 2, 4), (1, 3)):
        for i, rank in enumerate(group):
            lines.extend([f"MPI_DOMAIN {rank} 5 {group[0]} {i} {len(group)}",
                          f"MPI_BALANCE {rank} Counted", f"MPI_TEAM {rank} 2",
                          f"MPI_PEAK {rank} {1024*(rank+1)}",
                          f"MPI_PHASE {rank} 1 {10+rank} 3 2 4 4 2 all",
                          f"MPI_PHASE {rank} 2 6 1 1 1 1 1 source step"])
    return "\n".join(reversed(lines))+"\n"


class Placement(unittest.TestCase):
    def test_cyclic_uneven(self):
        out = read(log())
        self.assertEqual(out["domains"], [[0, 2, 4], [1, 3]])
        self.assertEqual(out["peak_rank_bytes"], 5120)
        self.assertEqual(out["phases"]["all"]["sent_bytes"], 160)
        self.assertEqual(out["phases"]["all"]["max_over_mean"], 14/12)
        self.assertEqual(out["phases"]["source step"]["max_calls"], 2)

    def test_partial_or_duplicate(self):
        for bad in (log()+"MPI_TEAM 0 2", log().replace("MPI_PEAK 4 5120", ""),
                    log().replace("MPI_DOMAIN 2 5 0 1 3", ""), "",
                    log().replace("Counted", "Measured", 1)):
            with self.assertRaises(ValueError):
                read(bad)

    def test_false_membership(self):
        for replacement in ("2 5 1 1 3", "2 4 0 1 3", "2 5 0 1 2", "2 5 0 2 3", "2 5 4 1 3"):
            with self.assertRaises(ValueError):
                read(log().replace("2 5 0 1 3", replacement))

    def test_phase_counters(self):
        for bad in (log().replace("4 4 2 all", "3 4 2 all", 1),
                    log().replace("1 1 1 source step", "1 1 -1 source step", 1),
                    log().replace("MPI_PHASE 3 2", "MPI_PHASE 2 2"), log()+"MPI_PHASE 0 1"):
            with self.assertRaises(ValueError):
                read(bad)

    def test_unavailable_peak(self):
        data = read(log().replace("MPI_PEAK 0 1024", "MPI_PEAK 0 0"))
        self.assertIsNone(data["peak_rank_bytes"])


if __name__ == "__main__":
    unittest.main()
