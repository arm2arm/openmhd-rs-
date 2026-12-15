"""Independently replay the two builds without changing either checkpoint."""
import gzip
import hashlib
import json
import math
from pathlib import Path
import unittest

import compare_checkpoints as images
from compact_run import require, sha
from owner_histories import check_histories, check_trajectory, totals
import rollback_rows
import scaling_histories as scaling
from test_field_mean import cases
import test_owner_rollback as baseline

SOURCE = "d2b75a42fda2212d26b8c1c60a55fcd11b1e7376"
BINARY = "f72299cc27b9fd98caca104d61c1f9915e076f2a5625914666c8a6324c2ead1a"
DATA = (Path(__file__).resolve().parent / "../../../../../../tests/reference/m3_window_inputs").resolve() / SOURCE[:10]


def image(doc):
    key = doc["checkpoint"]
    raw = gzip.decompress((DATA/(key+".bin.gz")).read_bytes())
    require(hashlib.sha256(raw).hexdigest() == key, "image digest")
    return raw


def replay(old, new):
    matrix = cases()
    baseline.audit(old)
    check_histories(new, matrix, SOURCE, BINARY, baseline.RUNNER)
    keys = set()
    for name, mode, side, _, _, _ in matrix:
        a, b = old[name], new[name]
        # The case pins include source, executable and restart digest.
        # Each was checked with the serial reference from the same build.
        fields = ("mode", "side", "ranks", "workers", "wave")
        new_case = {k: b["case"][k] for k in fields}
        require(new_case == {k: a["case"][k] for k in fields}, "case shape")
        images.histories(dict(a, case=new_case), dict(b, case=new_case))
        first, second = image(a), image(b)
        count = images.compare(first, second, baseline.BINARY, BINARY)
        require(len(first) == len(second) == count+128, "uncompared bytes")
        require(count == (180598 if mode == "prefix" else {4: 11214, 8: 86481, 16: 688594}[side]),
                "unexpected decoded size")
        keys.update((a["checkpoint"], b["checkpoint"]))
    require(len(keys) == 8 and {p.name for p in DATA.glob("*.bin.gz")} ==
            {key+".bin.gz" for key in keys}, "checkpoint inventory")


class WindowState(unittest.TestCase):
    def setUp(self):
        old = baseline.DATA/"reana.json.gz"
        new = DATA/"reana.json.gz"
        self.assertEqual(sha(old), "9d50f5c1951d5ff38f703b24ad9ee3b2e388ceca754f064d5d2946936a03bb2d")
        self.assertEqual(sha(new), "cea356d3484658eecdd295a4e4fd796db7e7365a2ff593a8f86be125fcb333d3")
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_histories_and_images(self):
        replay(self.old, self.new)

    def test_reject_swapped_executables(self):
        tag = "serial-n8-r1-t1"
        with self.assertRaisesRegex(ValueError, "executable digest"):
            images.compare(image(self.old[tag]), image(self.new[tag]), BINARY, baseline.BINARY)

    def test_reject_changed_witness_with_valid_seals(self):
        tag = "prefix-n4-r2-t1"
        data = bytearray(image(self.new[tag]))
        end = 40+images.word(data, 32)
        data[end-33] ^= 1
        data[end-32:end] = hashlib.sha256(data[40:end-32]).digest()
        data[-32:] = hashlib.sha256(data[:-32]).digest()
        with self.assertRaisesRegex(ValueError, "different method, state"):
            images.compare(image(self.old[tag]), bytes(data), baseline.BINARY, BINARY)

    def test_reject_changed_pending_with_valid_seal(self):
        tag = "prefix-n4-r2-t1"
        data = bytearray(image(self.new[tag]))
        data[-33] ^= 1
        data[-32:] = hashlib.sha256(data[:-32]).digest()
        with self.assertRaisesRegex(ValueError, "different method, state"):
            images.compare(image(self.old[tag]), bytes(data), baseline.BINARY, BINARY)

    def test_reject_corrupt_envelope(self):
        data = bytearray(image(self.new["serial-n4-r1-t1"]))
        data[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "checksum"):
            images.survey(bytes(data), BINARY)

    def test_migration_must_match_by_rank(self):
        row = self.new["trial-n4-r8-t1"]["ranks"][4]["trace"]
        fields = row[1].split()
        fields[7] = "0"
        row[1] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "physical history changed"):
            replay(self.old, self.new)

    def test_window_work_must_match_by_rank(self):
        diag = self.new["trial-n4-r8-t1"]["ranks"][4]["diagnostics"]
        pos = next(i for i, line in enumerate(diag) if line.startswith("WINDOW "))
        row = diag[pos].split()
        row[8] = str(int(row[8])+1)
        diag[pos] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "work or exchanges changed"):
            replay(self.old, self.new)

    def test_reject_wrong_traffic(self):
        diag = self.new["trial-n16-r8-t1"]["ranks"][5]["diagnostics"]
        pos = next(i for i, line in enumerate(diag) if line.startswith("COST "))
        row = diag[pos].split()
        row[5] = str(int(row[5])+8)
        diag[pos] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "work or exchanges changed"):
            replay(self.old, self.new)



def check_window_pairs(reports, jobs, identity, files):
    """Check two independent builds with the same rollback and paired placements."""
    refs = {tag: ({}, {}) for tag in files}
    require(tuple(r["job"] for r in reports) == jobs, "job inventory")
    for doc, ranks in zip(reports, (1, 4, 8), strict=True):
        require(all(doc.get(k) == v for k, v in identity.items()), "runner or build")
        serial = ranks == 1
        require(doc.get("reference") == (None if serial else jobs[0]), "reference job")
        runs = doc["runs"]
        pairs = 1 if serial else 3
        expected = []
        for i in range(pairs):
            tags = [f"control{i}", f"trial{i}"]
            expected.extend(tags if serial or (ranks == 4) == (i % 2 == 0) else tags[::-1])
        require(list(runs) == expected, "pair order")
        require(doc["matched_bytes"] == [688594]*pairs, "comparison span")
        case = dict(side=16, mode="serial" if serial else "trial",
                    ranks=ranks, workers=2 if ranks == 4 else 1)
        position = None
        for tag, run in runs.items():
            build = tag[:-1]
            require(run["case"] == case and run["checkpoint"] == files[build], "case or image")
            require(0 < run["seconds"] < math.inf, "timing")
            check_trajectory(run, 16, not serial, *refs[build])
            here = scaling.placement(run)
            require(len(here) == ranks and (position is None or here == position), "rank placement")
            position = here
            if serial:
                continue
            require(run["rows"] == rollback_rows.census(run), "altered census")
            require(run["received"] == totals(run["ranks"])[0], "receive count")
            for record in run["ranks"]:
                cost, = [s.split() for s in record["diagnostics"] if s.startswith("COST ")]
                require(0 < float(cost[2]) <= run["seconds"] and int(cost[3]) > 0, "time or peak")
        for i in range(pairs):
            images.histories(runs[f"control{i}"], runs[f"trial{i}"])


class SlurmWindowInputs(unittest.TestCase):
    def setUp(self):
        path = DATA/"slurm.json.gz"
        self.assertEqual(sha(path), "f9aaf9638343324d8d0f64e103e47e9b474b0f0e37f1236cb79eac9700b4a0d5")
        self.reports = json.loads(gzip.decompress(path.read_bytes()))

    def audit_pairs(self):
        # The same rollback option is active on both MPI builds. Each
        # executable uses its own native files and serial history.
        jobs = (4960, 4972, 4973)
        identity = dict(
            side=16, source=SOURCE, before_source=baseline.SOURCE,
            binary="3d838a0619f57d0cc76782716680adab9e97f03c8c59c2537bc7cbd2bda6a885",
            before="d1d4bcc60dee02271d9954124e7c03d5b1586de51b6d5250f364da6c8b837eff",
            # Independent driver revision d27f9daf034d571ddcd058ff6bee46955037d9fd.
            runner="3c80c3df1b16761ef8ddfafcb58aaf7260389a92930af337fc17bc39f00c2f5f",
            comparator="88e8b0baee6b169b90c783c97200c0b0c77c53f4bf3236b0e3314858de3405c6",
            backup_witness="7946bf82702b6dc84248e31da60b615ed078a8adcb12aba067a5a5d375d42eb8",
            gas_witness="b486cdb9fbf1e78f720c1d61fe4f38b6fa1157504e73e2340f920ead62d1ce72",
            witness=scaling.ROWS, reference_code=scaling.SCIENCE, affinity=scaling.AFFINITY,
            toolchain=self.reports[0]["toolchain"],
        )
        files = dict(control="6838dbe2e84b734d5c3f8ea7e8d25d71c0181a149b7d5cf5e23bfe40800e9f4e",
                     trial="19700fdbd2960e9656b09fe360a707d4647205e77dd405b25db6fda2b392c3a1")
        check_window_pairs(self.reports, jobs, identity, files)

    def test_six_pairs(self):
        self.audit_pairs()

    def test_reject_swapped_control(self):
        self.reports[1]["before"] = self.reports[1]["binary"]
        with self.assertRaisesRegex(ValueError, "runner or build"):
            self.audit_pairs()

    def test_require_same_placement(self):
        self.reports[1]["runs"]["control2"]["ranks"][0]["node"] = 1
        with self.assertRaisesRegex(ValueError, "placement"):
            self.audit_pairs()

    def test_must_compare_all_bytes(self):
        self.reports[2]["matched_bytes"][1] -= 1
        with self.assertRaisesRegex(ValueError, "comparison span"):
            self.audit_pairs()

    def test_require_matching_native_image(self):
        control, trial = self.reports[0]["runs"].values()
        trial["checkpoint"] = control["checkpoint"]
        with self.assertRaisesRegex(ValueError, "case or image"):
            self.audit_pairs()

    def test_reject_changed_work(self):
        diag = self.reports[2]["runs"]["trial1"]["ranks"][4]["diagnostics"]
        pos = next(i for i, line in enumerate(diag) if line.startswith("COST "))
        row = diag[pos].split()
        row[4] = str(int(row[4])+1)
        diag[pos] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "work or exchanges changed"):
            self.audit_pairs()

    def test_reject_missing_phase(self):
        diag = self.reports[1]["runs"]["trial0"]["ranks"][0]["diagnostics"]
        diag.remove(next(s for s in diag if s.startswith("PHASE ")))
        with self.assertRaisesRegex(ValueError, "missing phase"):
            self.audit_pairs()


if __name__ == "__main__":
    unittest.main()
