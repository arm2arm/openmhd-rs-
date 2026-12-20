"""Audit the local geometry route after eleven splits and three merges."""
import sys
import unittest

from test_held_trajectory import open_pinned
from test_held_archive import baseline, require
from test_local_gravity import CANDIDATE, DATA, PIN, ROOT, trajectory

ARCHIVE = ROOT / "geometry16.zip"
SHA = "b2540ad80fd616f34cef5a2786b01f58095059ec068ff4b7a66c37921602151b"
RUNS = {7320: (1, 0), 7321: (2, 0), 7322: (4, 0), 7323: (8, 0), 7324: (8, 1)}


def verify(data):
    require(data["new/binary.sha256"].decode().split() == [CANDIDATE, "adaptive-mpi"], "identity")
    expected = data["7320/end.bin"]
    prefix = open_pinned(DATA, PIN)
    require(prefix["7285/end.bin"] == prefix["7283/end.bin"], "two-rank boundary")
    ref = baseline()
    start = trajectory(prefix, ref, 7285, "local", "mixed", 2, 0, 1)
    results = {}
    plans = []
    for job, (ranks, begin) in RUNS.items():
        serial = ranks == 1
        mode = "serial" if serial else "local"
        source = "run-7285/end.bin" if begin else "new"
        plan = f"{job} {mode} mixed end {ranks} {min(2, ranks)}"
        plans.append(plan + (" 7285" if begin else ""))
        algorithm = "" if serial else "local-slabs-"
        command = f"{mode} {ranks} owner-density-{algorithm}live8-pair3-mixed-end {source}"
        require(data[f"{job}/layout"].decode().strip() == command, "layout")
        require(data[f"{job}/end.bin"] == expected, "native recovery")
        result = trajectory(data, ref, job, mode, "mixed", ranks, begin, 16)
        require(result["state"]["cells"] == 72, "final gas count")
        results[job] = result
    require(data["new/end.jobs"].decode().splitlines() == plans, "case inventory")
    require(results[7323]["windows"][4:] == results[7324]["windows"], "restored ownership")
    require(start["windows"] == results[7321]["windows"][:4], "prefix work")
    return results


class GeometryRecovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = open_pinned(ARCHIVE, SHA)
        cls.report = verify(cls.data)

    def test_equal_trajectories(self):
        for job, result in self.report.items():
            ranks, start = RUNS[job]
            self.assertEqual(result["state"], self.report[7320]["state"])
            if ranks > 1:
                self.assertEqual(len(result["windows"]), 4*(16-start))
                self.assertGreater(sum(w["sent_pending"] for w in result["windows"]), 0)

    def test_wrong_boundary_or_damaged_end(self):
        # Check the two late conditions directly without relying on the ZIP hash.
        for key, bad, error in (("7320/layout", self.data["7324/layout"], "layout"),
                                ("7321/end.bin", self.data["7321/end.bin"][:-1], "native recovery")):
            with self.assertRaisesRegex(ValueError, error):
                verify({**self.data, key: bad})


if __name__ == "__main__":
    if sys.argv[1:] == ["--report"]:
        for job, row in verify(open_pinned(ARCHIVE, SHA)).items():
            print(job, row["seconds"], row["rss"], row["solve"], row["gather"],
                  sum(w["sent_pending"] for w in row["windows"]), row["state"]["joint_defect"])
    else:
        unittest.main()
