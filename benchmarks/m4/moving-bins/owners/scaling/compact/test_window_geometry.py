"""Verify the stored moving geometry, physical histories and migration costs."""
import copy
import gzip
import json
from pathlib import Path
import unittest

from compact_run import require, sha
from rollback_rows import backup
from test_opening_support import compare_builds
import test_stencil_keys as previous
import test_window_inputs as measurements

SOURCE = "57df87e8c0edc8dd6feeaef574a90a1d0e78e425"
BINARY = "9cdeef40c5e18ec3156aef86bafd210a524c13daa887b376cf1707b759384442"
DATA = (Path(__file__).resolve().parent / "../../../../../../tests/reference/m3_window_geometry").resolve() / SOURCE[:10]

# Extra application bytes received at each forced migration of this 4³
# fixture. Includes a u64 length from each other rank. These are measured
# differences by rank, not constants in the solver or network wire sizes.
PER_CUT = {
    "trial-n4-r3-t2": [16, 29552, 58056],
    "trial-n4-r8-t1": [56, 18576, 37120, 50880, 50296, 75728, 60456, 34080],
}
CUTS = (2, 6, 10, 14)


def cost(record):
    index, = (i for i, line in enumerate(record["diagnostics"]) if line.startswith("COST "))
    fields = record["diagnostics"][index].split()
    require(len(fields) == 6 and int(fields[5]) >= 0, "missing rank cost")
    return index, fields


def replay(old, new):
    # All fields except this independently measured increment must still
    # compare exactly. Never change the original evidence or the comparator.
    baseline = copy.deepcopy(new)
    for name, charges in PER_CUT.items():
        trial = baseline[name]
        for doc in (old[name], trial):
            backup(doc)
            moved = [sum(int(r["trace"][i].split()[5]) for r in doc["ranks"]) for i in range(16)]
            require(tuple(t for t, n in enumerate(moved, 1) if n) == CUTS, "changed cuts")
        for a, b, delta in zip(old[name]["ranks"], trial["ranks"], charges, strict=True):
            _, before = cost(a)
            i, after = cost(b)
            # One rejected attempt followed by all four committed windows.
            require(int(after[5])-int(before[5]) == (1+len(CUTS))*delta, "proof transfer cost")
            after[5] = before[5]
            b["diagnostics"][i] = " ".join(after)
    compare_builds(old, baseline, previous, SOURCE, BINARY, DATA)


class OpeningGeometry(unittest.TestCase):
    def setUp(self):
        old = previous.DATA/"reana.json.gz"
        new = DATA/"reana.json.gz"
        self.assertEqual(sha(old), "111b5b887b346bfdd71c366ea823802eef32d2c844638e593a97459f8d18b69d")
        self.assertEqual(sha(new), "9d7881472f1d45e64c08455f4b095f637133edc485cf880cf479867b8c5cf2fc")
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_histories_and_images(self):
        untouched = copy.deepcopy(self.new)
        replay(self.old, self.new)
        self.assertEqual(untouched, self.new)

    def test_packet_charged_to_wrong_rank(self):
        for rank, extra in [(1, 8), (2, -8)]:
            row = self.new["trial-n4-r3-t2"]["ranks"][rank]
            i, fields = cost(row)
            fields[5] = str(int(fields[5])+extra)
            row["diagnostics"][i] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "proof transfer cost"):
            replay(self.old, self.new)

    def test_missing_opening_rejection(self):
        rows = self.new["trial-n4-r8-t1"]["ranks"][0]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("RESTORED ")))
        with self.assertRaisesRegex(ValueError, "rejection clock"):
            replay(self.old, self.new)

    def test_unrelated_wave_payload_change(self):
        row = self.new["trial-n16-r8-t1"]["ranks"][3]
        i, fields = cost(row)
        fields[5] = str(int(fields[5])+1)
        row["diagnostics"][i] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "work or exchanges changed"):
            replay(self.old, self.new)



class SlurmWindowGeometry(unittest.TestCase):
    def setUp(self):
        path = DATA/"slurm.json.gz"
        self.assertEqual(sha(path), "593a08046cdecd7a8bdf4296302c427fcb33a577f6c8303c4d05fc65ee468e77")
        self.reports = json.loads(gzip.decompress(path.read_bytes()))

    def audit_pairs(self):
        # The same rollback option is active on both MPI builds. Each
        # executable uses its own native files and serial history.
        jobs = (4996, 5000, 5001)
        identity = dict(
            side=16, source=SOURCE, before_source=previous.SOURCE,
            binary="45d4cb77d61431ce78cc61e2125a171ad2bbf7b1bcc5335b08feeb341c7950b9",
            before="98cb5a101e842c06a132e25e42942a965700bdb4c1d440596e1d8a8e01166d7c",
            # Independent driver revision 57df87e8c0edc8dd6feeaef574a90a1d0e78e425.
            runner="3c80c3df1b16761ef8ddfafcb58aaf7260389a92930af337fc17bc39f00c2f5f",
            comparator="88e8b0baee6b169b90c783c97200c0b0c77c53f4bf3236b0e3314858de3405c6",
            backup_witness="7946bf82702b6dc84248e31da60b615ed078a8adcb12aba067a5a5d375d42eb8",
            gas_witness="b486cdb9fbf1e78f720c1d61fe4f38b6fa1157504e73e2340f920ead62d1ce72",
            witness=measurements.scaling.ROWS, reference_code=measurements.scaling.SCIENCE, affinity=measurements.scaling.AFFINITY,
            toolchain=self.reports[0]["toolchain"],
        )
        files = dict(control="aebe0e69a52af1ef75f761ef579ea32647b469d8cec116c87fcbb76a6785f11f",
                     trial="3bd78d6109cf0730f90e4920fde6e717fcb1cf38229734d8e069be4e436db538")
        measurements.check_window_pairs(self.reports, jobs, identity, files)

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


def check_migration(data):
    require((data["source"], data["previous"]) == (SOURCE, previous.SOURCE), "probe revisions")
    require((data["before"], data["driver"]) == (
        "98cb5a101e842c06a132e25e42942a965700bdb4c1d440596e1d8a8e01166d7c",
        "45d4cb77d61431ce78cc61e2125a171ad2bbf7b1bcc5335b08feeb341c7950b9"), "probe binaries")
    require(data["script"] == sha(Path(__file__).with_name("probe.sh"))
            and data["affinity"] == measurements.scaling.AFFINITY, "probe helpers")
    cases = [(4997, 1, 1), (4998, 3, 2), (4999, 8, 1)]
    files = ("1334dbb7aa02d477a6399efd00b9773fc100d3dfb5ab18ca0ed161327def74e7",
             "a1cb4794ecb8fcd14c7b3f9347e0a699c95c503ce90e43d3cdc9ae51287f253b")
    audit_migration_runs(data, cases, files, PER_CUT)


def audit_migration_runs(data, cases, files, per_cut):
    """Check both builds against serial and charge each subscription once."""
    for job, spec in zip(data["runs"], cases, strict=True):
        _, n, t = spec
        require((job["job"], job["ranks"], job["workers"]) == spec, "probe layout")
        for tag, native in zip(("before", "driver"), files, strict=True):
            doc = job[tag]
            serial = data["runs"][0][tag]["records"][0]
            require(doc["checkpoint"] == native and len(doc["records"]) == n, "native file")
            cpus = set()
            for rank, record in enumerate(doc["records"]):
                placement = {(record["node"], cpu) for cpu in record["cpus"]}
                require(len(placement) == t and not cpus & placement, "CPU placement")
                cpus.update(placement)
                require(len(record["trace"]) == 16, "probe clock")
                for tick, (line, reference) in enumerate(zip(record["trace"], serial["trace"], strict=True), 1):
                    fields = line.split()
                    require(len(fields) == 20 and fields[:3] == ["TICK", str(rank), str(tick)]
                            and fields[8:] == reference.split()[8:], "serial history")
                require(record["trace"][-1].split()[-1] == native, "native digest")
            require(len({node for node, cpu in cpus}) == min(n, 2), "host count")
            if n > 1:
                backup(dict(case=dict(side=4, ranks=n, mode="trial"), ranks=doc["records"]))

        charges = per_cut[f"trial-n4-r{n}-t{t}"] if n > 1 else [0]
        for rank, (old, new, delta) in enumerate(zip(job["before"]["records"],
                                                      job["driver"]["records"], charges, strict=True)):
            require((old["node"], old["cpus"]) == (new["node"], new["cpus"]), "changed placement")
            require([line.split()[:-1] for line in old["trace"]] ==
                    [line.split()[:-1] for line in new["trace"]], "different history or work")
            # A rejected attempt contributes to OPEN. The accepted attempts
            # contribute to MOVE. COST must account for both exactly once.
            ticks = []
            opened = 0
            totals = 0
            for a, b in zip(old["diagnostics"], new["diagnostics"], strict=True):
                x, y = a.split(), b.split()
                require(x[:2] == y[:2] and x[1] == str(rank), "record owner")
                if x[0] == "MOVE":
                    ticks.append(int(x[2]))
                    require(len(x) == len(y) == 6 and x[:4] == y[:4] and x[5] == y[5]
                            and int(y[4])-int(x[4]) == delta, "migration bytes")
                elif x[0] == "OPEN":
                    opened += 1
                    require(len(x) == len(y) == 3 and int(y[2])-int(x[2]) == delta, "rejected bytes")
                elif x[0] == "COST":
                    totals += 1
                    require(all(len(z) == 6 and 0 < float(z[2]) < float("inf") and int(z[3]) > 0
                                for z in (x, y)), "probe timing")
                    require(x[4] == y[4] and int(y[5])-int(x[5]) == (1+len(CUTS))*delta, "total traffic")
                else:
                    require(a == b, "other route changed")
            require(tuple(ticks) == (CUTS if n > 1 else ()) and opened == int(n > 1)
                    and totals == 1, "migration clock")


class MigrationChecks(unittest.TestCase):
    def setUp(self):
        path = DATA/"migration.json.gz"
        self.assertEqual(sha(path), "0fe983c5c56103d04e1131a71b249e493cae5c23db8810da856bccc189546e79")
        self.data = json.loads(gzip.decompress(path.read_bytes()))

    def test_repeat_forced_migrations(self):
        check_migration(self.data)

    def test_output_routed_as_migration(self):
        lines = self.data["runs"][1]["driver"]["records"][1]["diagnostics"]
        i = next(i for i, line in enumerate(lines) if line.startswith("MOVE "))
        row = lines[i].split()
        row[4], row[5] = str(int(row[4])-8), str(int(row[5])+8)
        lines[i] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "migration bytes"):
            check_migration(self.data)

    def test_rejected_attempt_missing(self):
        lines = self.data["runs"][2]["driver"]["records"][7]["diagnostics"]
        lines.remove(next(s for s in lines if s.startswith("OPEN ")))
        with self.assertRaisesRegex(ValueError, "record owner"):
            check_migration(self.data)

    def test_overlapping_workers(self):
        records = self.data["runs"][1]["driver"]["records"]
        records[1]["cpus"] = records[0]["cpus"]
        with self.assertRaisesRegex(ValueError, "CPU placement"):
            check_migration(self.data)

    def test_serial_checkpoint_substitution(self):
        run = self.data["runs"][2]
        run["driver"]["checkpoint"] = run["before"]["checkpoint"]
        with self.assertRaisesRegex(ValueError, "native file"):
            check_migration(self.data)


if __name__ == "__main__":
    unittest.main()
