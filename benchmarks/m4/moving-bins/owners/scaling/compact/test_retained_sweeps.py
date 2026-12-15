"""Replay the physical histories and predict retained sweep traffic."""
import copy
import gzip
import json
from pathlib import Path
import unittest

from compact_run import require, sha
from rollback_rows import backup
from test_opening_support import compare_builds
import test_window_geometry as previous
import test_window_inputs as measurements

SOURCE = "2284f482af652273ad3be2f15b66db60154cbe14"
BINARY = "3ff52b3627e7c4581efbe05fc5bf05c959374e3baca0fd53354465f209a69d77"
DATA = (Path(__file__).resolve().parent / "../../../../../../tests/reference/m3_retained_sweeps").resolve() / SOURCE[:10]

CUTS = (2, 6, 10, 14)


def migration_cost(move, written, cells):
    # The original MOVE interval includes the digest delivered to nonwriters.
    # Subtract that separately measured charge and the 22-double ledger.
    # The remainder consists of complete 38-double face histories.
    faces, extra = divmod(move - written - cells*22*8, 38*8)
    require(min(written, cells, faces) >= 0 and not extra, "incomplete old migration")
    # Same sealed routes in this fixture. A volume row adds an ordinal,
    # length, two ID words and a volume. Each newly subscribed face adds
    # two endpoint ordinals, area, normal, flux, length and the face key.
    return cells*40 + faces*120


def charges(source):
    # Predict costs from the earlier two-node experiment and its REANA
    # writer inventory without consulting a single byte of the new runs.
    path = previous.DATA/"migration.json.gz"
    require(sha(path) == "0fe983c5c56103d04e1131a71b249e493cae5c23db8810da856bccc189546e79",
            "previous migration archive")
    observations = json.loads(gzip.decompress(path.read_bytes()))
    result = {}
    for trial in observations["runs"][1:]:
        n, t = trial["ranks"], trial["workers"]
        name = f"trial-n4-r{n}-t{t}"
        counts = []
        for rank, (record, ref) in enumerate(zip(trial["before"]["records"],
                                                  source[name]["ranks"], strict=True)):
            moves = [line.split() for line in record["diagnostics"] if line.startswith("MOVE ")]
            values = []
            for tick, move in zip(CUTS, moves, strict=True):
                require(move[1:3] == [str(rank), str(tick)], "previous migration clock")
                output, = (int(line.split()[-1]) for line in ref["diagnostics"]
                           if line.startswith(f"WRITE {rank} {tick} "))
                cells = int(record["trace"][tick-1].split()[6])
                require(cells == int(ref["trace"][tick-1].split()[6]), "old cell transfers")
                values.append(migration_cost(int(move[4]), output, cells))
            require(len(set(values)) == 1, "inconsistent subscription counts")
            counts.append(values[0])
        require(len(counts) == n, "missing rank")
        result[name] = counts
    require(result.keys() == previous.PER_CUT.keys(), "missing layout")
    return result


def cost(record):
    index, = (i for i, line in enumerate(record["diagnostics"]) if line.startswith("COST "))
    fields = record["diagnostics"][index].split()
    require(len(fields) == 6 and int(fields[5]) >= 0, "missing rank cost")
    return index, fields


def replay(old, new):
    # All fields except this independently measured increment must still
    # compare exactly. Never change the original evidence or the comparator.
    baseline = copy.deepcopy(new)
    for name, fees in charges(old).items():
        trial = baseline[name]
        for doc in (old[name], trial):
            backup(doc)
            moved = [sum(int(r["trace"][i].split()[5]) for r in doc["ranks"]) for i in range(16)]
            require(tuple(t for t, n in enumerate(moved, 1) if n) == CUTS, "changed cuts")
        for a, b, delta in zip(old[name]["ranks"], trial["ranks"], fees, strict=True):
            _, before = cost(a)
            i, after = cost(b)
            # One rejected attempt followed by all four committed windows.
            require(int(after[5])-int(before[5]) == (1+len(CUTS))*delta, "retained sweep cost")
            after[5] = before[5]
            b["diagnostics"][i] = " ".join(after)
    compare_builds(old, baseline, previous, SOURCE, BINARY, DATA)


class RetainedSweeps(unittest.TestCase):
    def setUp(self):
        old = previous.DATA/"reana.json.gz"
        new = DATA/"reana.json.gz"
        self.assertEqual(sha(old), "9d7881472f1d45e64c08455f4b095f637133edc485cf880cf479867b8c5cf2fc")
        self.assertEqual(sha(new), "142c401d7198c48a301477990325b91c278b9088c937d753678dfd89bbb32c2e")
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_partial_legacy_row_cannot_set_the_cost(self):
        with self.assertRaisesRegex(ValueError, "incomplete old migration"):
            migration_cost(13712, 65, 5)

    def test_wrong_legacy_writer(self):
        record = self.old["trial-n4-r3-t2"]["ranks"][1]["diagnostics"]
        i = next(i for i, row in enumerate(record) if row.startswith("WRITE 1 2 "))
        record[i] = record[i].rsplit(" ", 1)[0] + " 64"
        with self.assertRaisesRegex(ValueError, "incomplete old migration"):
            replay(self.old, self.new)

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
        with self.assertRaisesRegex(ValueError, "retained sweep cost"):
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



class SlurmRetainedSweeps(unittest.TestCase):
    def setUp(self):
        path = DATA/"slurm.json.gz"
        self.assertEqual(sha(path), "5c385422b20eb5a7ee009d514182de5484bc3f0416f865b3202f1b1754085922")
        self.reports = json.loads(gzip.decompress(path.read_bytes()))

    def audit_pairs(self):
        # The same rollback option is active on both MPI builds. Each
        # executable uses its own native files and serial history.
        jobs = (5090, 5094, 5095)
        identity = dict(
            side=16, source=SOURCE, before_source=previous.SOURCE,
            binary="2f2953baf7cee95f83ebd2a65934e343a95e4a7ae71beb638cb112bb741224c8",
            before="45d4cb77d61431ce78cc61e2125a171ad2bbf7b1bcc5335b08feeb341c7950b9",
            # Independent driver revision 2284f482af652273ad3be2f15b66db60154cbe14.
            runner="3c80c3df1b16761ef8ddfafcb58aaf7260389a92930af337fc17bc39f00c2f5f",
            comparator="88e8b0baee6b169b90c783c97200c0b0c77c53f4bf3236b0e3314858de3405c6",
            backup_witness="7946bf82702b6dc84248e31da60b615ed078a8adcb12aba067a5a5d375d42eb8",
            gas_witness="b486cdb9fbf1e78f720c1d61fe4f38b6fa1157504e73e2340f920ead62d1ce72",
            witness=measurements.scaling.ROWS, reference_code=measurements.scaling.SCIENCE, affinity=measurements.scaling.AFFINITY,
            toolchain=self.reports[0]["toolchain"],
        )
        files = dict(control="3bd78d6109cf0730f90e4920fde6e717fcb1cf38229734d8e069be4e436db538",
                     trial="29b5d0ce6e80caee6a29bbf99cf1ef4946303917860654b998f9c5c4d37db2e2")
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

        charges = PER_CUT[f"trial-n4-r{n}-t{t}"] if n > 1 else [0]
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



def check_migration(data):
    require((data["source"], data["previous"]) == (SOURCE, previous.SOURCE), "probe revisions")
    require((data["before"], data["driver"]) == (
        "45d4cb77d61431ce78cc61e2125a171ad2bbf7b1bcc5335b08feeb341c7950b9",
        "2f2953baf7cee95f83ebd2a65934e343a95e4a7ae71beb638cb112bb741224c8"), "probe binaries")
    require(data["script"] == sha(Path(__file__).with_name("probe.sh"))
            and data["affinity"] == measurements.scaling.AFFINITY, "probe helpers")
    cases = [(5091, 1, 1), (5092, 3, 2), (5093, 8, 1)]
    files = ("a1cb4794ecb8fcd14c7b3f9347e0a699c95c503ce90e43d3cdc9ae51287f253b",
             "07f2bd3879832bcc75cab7c0d061e31c123b9b999eced8bdbbb9da26fa8321f6")
    reference = json.loads(gzip.decompress((previous.DATA/"reana.json.gz").read_bytes()))
    previous.audit_migration_runs(data, cases, files, charges(reference))


class MigrationChecks(unittest.TestCase):
    def setUp(self):
        path = DATA/"migration.json.gz"
        self.assertEqual(sha(path), "1dfbcd4f5f3ce4679e98cb147f6326124fbd9e4b36fe9fea518a8a51f0336dbe")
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
