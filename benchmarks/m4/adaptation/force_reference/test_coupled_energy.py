"""Audit scalar binding in the adaptive gas and particle trajectories."""
import sys
import unittest

from test_held_trajectory import open_pinned
from test_held_archive import baseline, require
from test_local_gravity import ROOT, trajectory

ARCHIVE = ROOT.parent / "35a3e6e179/coupled.zip"
SHA = "9fc93cbc79824182240900958e643121dc0885ed180d38ec89692433c1be2a41"
BUILD = "0943e9a99f8b5af56f2306ed8c4f66fac4a7787034829a537a56c23d0b6a7d1a"


def verify(data):
    require(data["new/binary.sha256"].decode().splitlines()[-1] == f"{BUILD}  adaptive-mpi",
            "executable")
    ref = baseline()
    result = {}
    controls = {}
    openings = data["new/cases.jobs"].decode().splitlines()
    final = data["new/four.jobs"].decode().splitlines()
    expected = [
        "7358 serial mixed one 1 1", "7359 serial fine one 1 1",
        "7360 local mixed one 2 2", "7361 slabs mixed one 2 2",
        "7362 local mixed one 4 2", "7363 local fine one 2 2",
        "7375 serial mixed four 1 1", "7376 local mixed four 4 2",
        "7377 local mixed four 4 2 7360",
    ]
    require(openings + final == expected and len(openings) == 6, "case inventory")
    for line in expected:
        raw, mode, clock, stop, p, _, *origin = line.split()
        job, begin, end = int(raw), int(bool(origin)), 1 if stop == "one" else 4
        algorithm = {"serial": "", "slabs": "slabs-", "local": "local-slabs-"}[mode]
        source = f"run-{origin[0]}/end.bin" if origin else "new"
        plan = f"{mode} {p} owner-density-{algorithm}live8-pair3-{clock}-{stop} {source}"
        require(plan == data[f"{job}/layout"].decode().strip(), "invocation")
        key = clock, stop
        native = data[f"{job}/end.bin"]
        if mode == "serial":
            controls[key] = native
        require(controls[key] == native, "native endpoint")
        result[job] = trajectory(data, ref, job, mode, clock, int(p), begin, end, executable=BUILD)
    require(result[7376]["windows"][4:] == result[7377]["windows"], "restored ownership")
    require(result[7360]["windows"] == result[7361]["windows"], "initial work")
    return result


class CoupledBinding(unittest.TestCase):
    def test_edit_energy_and_recovery(self):
        rows = verify(open_pinned(ARCHIVE, SHA))
        self.assertEqual(rows[7376]["state"]["cells"], 62)
        self.assertEqual(sum(w["sent_pending"] for w in rows[7376]["windows"]), 88)

    def test_lost_energy_sample(self):
        data = open_pinned(ARCHIVE, SHA)
        path = "7360/out-0.log"
        data[path] = b"".join(row for row in data[path].splitlines(keepends=True)
                              if not row.startswith(b"DENSITY "))
        with self.assertRaisesRegex(ValueError, "trajectory"):
            verify(data)


if __name__ == "__main__":
    if sys.argv[1:] == ["--report"]:
        for job, result in verify(open_pinned(ARCHIVE, SHA)).items():
            print(job, result["seconds"], result["rss"], result["state"]["joint_defect"])
    else:
        unittest.main()
