"""Cross-check synchronized magnetic derivatives against the sweep routes."""
import copy
import gzip
import json
from pathlib import Path
import unittest

from compact_run import require, sha
from test_opening_support import compare_builds
import test_retained_sweeps as previous
import test_window_inputs as measurements

SOURCE = "5f8ad5b501ce1b63b8a348946d4e0d175ff5e0a4"
BINARY = "d05e57c3d1cb5aa03e09022a1a2dd399fbf10b228e056f1b2bc1bbdb59e39887"
RUNNER = "d6e369ded51f332285ffadb7c44a54679b1965ce0f440893818c9ccf93e958bb"
DATA = (Path(__file__).resolve().parent / "../../../../../../tests/reference/m3_synchronized_polygons").resolve() / SOURCE[:10]
INVENTORY = ("SUPPORTS ", "SWEEPS ", "SYNCROWS ")


def census(doc, *, dense_closes=False):
    case = doc["case"]
    n, size, mode = case["side"], case["ranks"], case["mode"]
    require(len(doc["ranks"]) == size, "rank inventory")
    # These three registered fixtures have fixed incidence in all windows.
    full = 537 if n == 4 else 3*n**3
    count, offset = {"prefix": (2, 0), "restart": (14, 2)}.get(mode, (16, 0))
    ticks = [] if mode == "serial" else list(range(1, count+1))
    closes = [t for t in ticks if (t+offset) % 4 == 0]
    producers = [0]*count
    owners = {t: 0 for t in closes}
    peak = 0
    totals = {t: 0 for t in closes}
    for rank, record in enumerate(doc["ranks"]):
        def read(token, times, width):
            lines = [s.split() for s in record["diagnostics"] if s.startswith(token+" ")]
            require(len(lines) == len(times), token+" coverage")
            values = {}
            for line, t in zip(lines, times, strict=True):
                require(line[:3] == [token, str(rank), str(t)] and len(line) == 3+width,
                        token+" clock")
                values[t] = list(map(int, line[3:]))
            return values
        sweeps = read("SWEEPS", ticks, 4)
        support = read("SUPPORTS", ticks, 7)
        sync = read("SYNCROWS", closes, 3)
        trace = [s.split() for s in record["trace"] if s.startswith("TICK ")]
        require(len(trace) == count, "step coverage")
        for t in ticks:
            incident, unique, global_faces, elapsed = sweeps[t]
            cut, faces, corners, planes, rates, routed, total = support[t]
            require(global_faces == total == full and elapsed >= 0
                    and 0 <= unique <= incident == routed < full, "sweep routes")
            producers[t-1] += unique
            require(cut == int(t not in closes) and faces == (incident if cut else full),
                    "parent supports")
            require(corners >= 3*faces and planes >= 3*corners, "vertex planes")
            if n > 4:
                require(corners == 4*faces and planes == 7*corners, "product contacts")
            require(rates == (faces if dense_closes else incident), "polygon routes")
            if t in closes:
                active, local, global_rows = sync[t]
                # The last mixed tick gives the accepted partition after migration.
                require(t >= 2 and active == 1 and global_rows == n**3
                        and 0 <= local == int(trace[t-2][3]) < global_rows,
                        "synchronized owners")
                owners[t] += local
                totals[t] += rates
                peak = max(peak, rates)
    require(all(producers[t-1] == full for t in ticks), "unique producers")
    require(all(owners[t] == n**3 and (totals[t] == size*full if dense_closes
                                         else full <= totals[t] <= 2*full) for t in closes),
            "synchronized coverage")
    return peak, list(totals.values())


def replay(old, new):
    # The driver records three additional tables. Check those tables
    # independently, then compare every pre-existing diagnostic and image.
    reports = {key: census(doc) for key, doc in new.items()}
    common = copy.deepcopy(new)
    for doc in common.values():
        for record in doc["ranks"]:
            record["diagnostics"] = [s for s in record["diagnostics"]
                                     if not s.startswith(INVENTORY)]
    compare_builds(old, common, previous, SOURCE, BINARY, DATA, runner=RUNNER)
    return reports


class SynchronizedPolygons(unittest.TestCase):
    def setUp(self):
        old = previous.DATA/"reana.json.gz"
        new = DATA/"reana.json.gz"
        self.assertEqual(sha(old), "142c401d7198c48a301477990325b91c278b9088c937d753678dfd89bbb32c2e")
        self.assertEqual(sha(new), "ea89f22a0c597b6c4091e5120035a8f1d9f365775ee80fbc8a8b050233b609eb")
        self.assertEqual(sha(DATA/"polygon_case.py.txt"), RUNNER)
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_science_and_storage(self):
        reports = replay(self.old, self.new)
        for tag in ("control", "trial"):
            self.assertEqual(reports[tag+"-n16-r4-t2"], (4928, [13376]*4))
            self.assertEqual(reports[tag+"-n16-r8-t1"], (2560, [13936]*4))
        self.assertEqual(reports["prefix-n4-r2-t1"], (0, []))
        self.assertEqual(len(reports["restart-n4-r4-t2"][1]), 4)

    def wrong_value(self, kind, column, delta, reason):
        rows = self.new["trial-n16-r8-t1"]["ranks"][0]["diagnostics"]
        index = next(j for j, s in enumerate(rows) if s.startswith(kind+(" 0 " if kind == "COST" else " 0 4 ")))
        fields = rows[index].split()
        fields[column] = str(int(fields[column])+delta)
        rows[index] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, reason):
            replay(self.old, self.new)

    def test_extra_nonlocal_derivative(self):
        self.wrong_value("SUPPORTS", 7, 1, "polygon routes")

    def test_incomplete_dense_parent(self):
        self.wrong_value("SUPPORTS", 4, -1, "parent supports")

    def test_duplicated_face_producer(self):
        self.wrong_value("SWEEPS", 4, 1, "unique producers")

    def test_wrong_close_cut(self):
        self.wrong_value("SYNCROWS", 4, 1, "synchronized owners")

    def test_missing_restart_close(self):
        rows = self.new["restart-n4-r4-t2"]["ranks"][1]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("SYNCROWS 1 2 ")))
        with self.assertRaisesRegex(ValueError, "SYNCROWS coverage"):
            replay(self.old, self.new)

    def test_other_traffic_must_still_match(self):
        self.wrong_value("COST", 5, 1, "work or exchanges changed")



class SlurmSynchronizedPolygons(unittest.TestCase):
    def setUp(self):
        path = DATA/"slurm.json.gz"
        self.assertEqual(sha(path), "2def00e96499b3e2927ed5e1e9383ff6b6209622db901854e988fe19a2339a7d")
        self.reports = json.loads(gzip.decompress(path.read_bytes()))

    def audit_pairs(self):
        # The same rollback option is active on both MPI builds. Each
        # executable uses its own native files and serial history.
        jobs = (5111, 5113, 5114)
        identity = dict(
            side=16, source=SOURCE, before_source=previous.SOURCE,
            binary="8c149ac1d7217c6a0c03f05be34055740e1e6094748c1cc45835dfd58bd3d978",
            before="2f2953baf7cee95f83ebd2a65934e343a95e4a7ae71beb638cb112bb741224c8",
            # Independent driver revision 5f8ad5b501ce1b63b8a348946d4e0d175ff5e0a4.
            runner="3c80c3df1b16761ef8ddfafcb58aaf7260389a92930af337fc17bc39f00c2f5f",
            comparator="88e8b0baee6b169b90c783c97200c0b0c77c53f4bf3236b0e3314858de3405c6",
            backup_witness="7946bf82702b6dc84248e31da60b615ed078a8adcb12aba067a5a5d375d42eb8",
            gas_witness="b486cdb9fbf1e78f720c1d61fe4f38b6fa1157504e73e2340f920ead62d1ce72",
            witness=measurements.scaling.ROWS, reference_code=measurements.scaling.SCIENCE, affinity=measurements.scaling.AFFINITY,
            toolchain=self.reports[0]["toolchain"],
        )
        files = dict(control="29b5d0ce6e80caee6a29bbf99cf1ef4946303917860654b998f9c5c4d37db2e2",
                     trial="a25dca630a63f69406b8fa38b6a619c71aa59f24ddcf7c91635a2697ad85a2b1")
        measurements.check_window_pairs(self.reports, jobs, identity, files)
        for doc, ranks in zip(self.reports[1:], (4, 8), strict=True):
            for tag, run in doc["runs"].items():
                rows = [dict(trace=r["trace"], diagnostics=r["polygon_work"]) for r in run["ranks"]]
                control = tag.startswith("control")
                measured = census(dict(case=run["case"], ranks=rows), dense_closes=control)
                peak, combined = (4928, 13376) if ranks == 4 else (2560, 13936)
                if control:
                    peak, combined = 12288, ranks*12288
                self.assertEqual(measured, (peak, [combined]*4))

    def test_control_must_retain_synchronized_derivatives(self):
        rows = self.reports[1]["runs"]["control0"]["ranks"][0]["polygon_work"]
        i = next(i for i, line in enumerate(rows) if line.startswith("SUPPORTS 0 4 "))
        fields = rows[i].split()
        fields[7] = fields[8]
        rows[i] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "polygon routes"):
            self.audit_pairs()

    def test_missing_trial_sweep(self):
        rows = self.reports[2]["runs"]["trial1"]["ranks"][2]["polygon_work"]
        rows.remove(next(r for r in rows if r.startswith("SWEEPS 2 15 ")))
        with self.assertRaisesRegex(ValueError, "SWEEPS coverage"):
            self.audit_pairs()

    def test_six_pairs(self):
        self.audit_pairs()

    def test_wrong_parent_build(self):
        self.reports[2]["before_source"] = SOURCE
        with self.assertRaisesRegex(ValueError, "runner or build"):
            self.audit_pairs()

    def test_wrong_serial_reference(self):
        self.reports[2]["reference"] = self.reports[1]["job"]
        with self.assertRaisesRegex(ValueError, "reference job"):
            self.audit_pairs()

if __name__ == "__main__":
    unittest.main()
