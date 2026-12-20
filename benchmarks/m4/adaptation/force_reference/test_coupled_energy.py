"""Audit scalar binding in the adaptive gas and particle trajectories."""
import sys
import unittest

from test_held_trajectory import open_pinned
from test_held_archive import baseline, require
from test_local_gravity import ROOT, trajectory

ARCHIVE = ROOT.parent / "35a3e6e179/coupled.zip"
SHA = "9fc93cbc79824182240900958e643121dc0885ed180d38ec89692433c1be2a41"
BUILD = "0943e9a99f8b5af56f2306ed8c4f66fac4a7787034829a537a56c23d0b6a7d1a"
FINAL = ROOT.parent / "ecdbe6b372/coupled.zip"
FINAL_SHA = "c1de410bf91c85ebc47ba3e5b6c6190508a28ec7f70d9eb59904d983b9ab1a27"
FINAL_BUILD = "0275c7f33f94c8967ea956018dc082981c7e180899f59abd7978f7220496c8d9"


def verify(data, build=BUILD, start=7358, split=7375):
    require(data["new/binary.sha256"].decode().splitlines()[-1] == f"{build}  adaptive-mpi",
            "executable")
    ref = baseline()
    result = {}
    controls = {}
    openings = data["new/cases.jobs"].decode().splitlines()
    final = data["new/four.jobs"].decode().splitlines()
    expected = [
        f"{start} serial mixed one 1 1", f"{start+1} serial fine one 1 1",
        f"{start+2} local mixed one 2 2", f"{start+3} slabs mixed one 2 2",
        f"{start+4} local mixed one 4 2", f"{start+5} local fine one 2 2",
        f"{split} serial mixed four 1 1", f"{split+1} local mixed four 4 2",
        f"{split+2} local mixed four 4 2 {start+2}",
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
        result[job] = trajectory(data, ref, job, mode, clock, int(p), begin, end, executable=build)
    require(result[split+1]["windows"][4:] == result[split+2]["windows"], "restored ownership")
    require(result[start+2]["windows"] == result[start+3]["windows"], "initial work")
    return result


def compare():
    old, new = open_pinned(ARCHIVE, SHA), open_pinned(FINAL, FINAL_SHA)
    a = verify(old)
    b = verify(new, FINAL_BUILD, 7386, 7409)
    # Native files include the executable digest. Compare physical lines
    # directly across builds and native files within each build.
    def trace(data, job):
        return [line for line in data[f"{job}/out-0.log"].splitlines()
                if line.startswith((b"DENSITY ", b"FIT "))]

    for left, right in zip(a, b, strict=True):
        lines = trace(old, left)
        require(lines and lines == trace(new, right), "changed physical trace")
        require(a[left]["windows"] == b[right]["windows"], "changed owner schedule")
    return {**a, **b}


class CoupledBinding(unittest.TestCase):
    def test_edit_energy_and_recovery(self):
        rows = compare()
        self.assertEqual(len(rows), 18)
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
        for job, result in compare().items():
            print(job, result["seconds"], result["rss"], result["state"]["joint_defect"])
    else:
        unittest.main()
