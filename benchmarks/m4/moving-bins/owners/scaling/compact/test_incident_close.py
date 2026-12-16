"""Replay incident geometry through synchronized closes and changing ownership."""
import gzip
import hashlib
import json
from pathlib import Path
import unittest

import compare_checkpoints
from compact_run import require, sha
import incident_clocks
import test_lloyd_close as previous
from test_opening_support import compare_builds

SOURCE = "c787ef61ed075c1929426c3642e9ba334d4a3b05"
BINARY = "14600d6f3ae383cbcde967388a23cc5d63ee33ab4c7cc225646fd188b624c117"
RUNNER = "92e00373772d36db87a50d8388f5218c02ce5e3942c2fc0da28645f16b643404"
HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_incident_close").resolve() / SOURCE[:10]


def replay(old, new):
    require(set(old) == set(new), "missing case")
    left = {k: incident_clocks.normalize(v, False) for k, v in old.items()}
    right = {k: incident_clocks.normalize(v, True) for k, v in new.items()}
    compare_builds(left, right, previous, SOURCE, BINARY, DATA,
                   runner=RUNNER, control_runner=previous.RUNNER)


class IncidentClose(unittest.TestCase):
    def setUp(self):
        old = previous.DATA / "reana.json.gz"
        new = DATA / "reana.json.gz"
        self.assertEqual(sha(old), "5dd3fd83f1b2de52743e63e8bf78a7adea461af4af852b806fc4d4e2a2409fff")
        self.assertEqual(sha(new), "56e9895437496110c835b409e652d592df98c9d75dcf4b4e726357edb57ae7c2")
        self.assertEqual(sha(DATA / "incident_case.py.txt"), RUNNER)
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_histories_and_checkpoints(self):
        replay(self.old, self.new)

    def test_missing_reopen_after_restart(self):
        rows = self.new["restart-n4-r4-t2"]["ranks"][0]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("REOPEN 0 3 ")))
        with self.assertRaisesRegex(ValueError, "REOPEN clock"):
            replay(self.old, self.new)

    def test_prescribed_motion_needs_the_original_fluxes(self):
        self.new["trial-n8-r4-t2"]["ranks"][0]["diagnostics"].append("REOPEN 0 5 1 1 0 2")
        with self.assertRaisesRegex(ValueError, "REOPEN clock"):
            replay(self.old, self.new)

    def altered(self, name, rank, column, reason):
        rows = self.new["trial-n4-r4-t2"]["ranks"][rank]["diagnostics"]
        i = next(i for i, s in enumerate(rows) if s.startswith(name+" "))
        parts = rows[i].split()
        parts[column] = str(int(parts[column]) + 1)
        rows[i] = " ".join(parts)
        with self.assertRaisesRegex(ValueError, reason):
            replay(self.old, self.new)

    def test_wrong_old_cut(self):
        self.altered("REOPEN 0 5", 0, 3, "opening cut")

    def test_wrong_transfer_count(self):
        self.altered("REOPEN 2 9", 2, 5, "opening cut")

    def test_extra_polygon(self):
        self.altered("POLYGONS 1 4", 1, 3, "resident polygons")

    def test_lost_moment(self):
        self.altered("MOMENTS 3 12", 3, 4, "moment coverage")

    def test_misowned_face(self):
        self.altered("PAIRING 1 16", 1, 8, "owned polygon rows")

    def test_charged_columns_on_close(self):
        self.altered("COLUMNS 2 8", 2, 5, "synchronized columns")

    def test_missing_synchronized_flag(self):
        self.altered("SUPPORTS 0 4", 0, 3, "polygon incidence")

    def test_wrong_traffic(self):
        self.altered("COST", 2, 5, "work or exchanges changed")

    def test_wrong_work(self):
        self.altered("COST", 1, 4, "work or exchanges changed")


class SlurmFaults(unittest.TestCase):
    def test_rejection_rollback_and_retry_on_all_ranks(self):
        doc = json.loads((DATA / "faults.json").read_bytes())
        self.assertEqual(doc["source"], "596ee91d0eb4d3bbf24858f1be5d02306f6976d7")
        self.assertEqual(doc["job"], 5394)
        self.assertEqual(doc["binary"],
                         "3878785fa415e8e8aad1d4566b7a0d87e3e14a628fb5a4b23aff7f3f75d7aeb6")
        manifest = "".join(line + "\n" for line in doc["checks"])
        self.assertEqual(hashlib.sha256(manifest.encode()).hexdigest(),
                         "245156ed28bb65b0e967325e79914b6a0c12a4abc4511b6e84fb4713da8d1ca3")
        pins = {name: value for value, name in (line.split() for line in doc["checks"])}
        self.assertEqual(len(doc["ranks"]), 4)
        for rank, (opening, close) in enumerate(doc["ranks"]):
            fields = opening.split()
            self.assertEqual(fields[:5], ["REOPENFAULTS", str(rank), "checksum", "generation", "retry"])
            old, new, moved, total = map(int, fields[5:])
            self.assertEqual((moved, total), (20, 537))
            self.assertTrue(0 < old < total and 0 < new < total and old != new)
            self.assertEqual(close, f"LLOYDFAULTS {rank} checksum missing owner generation "
                                    "receipt witness rollback retry")
            self.assertEqual(hashlib.sha256((opening + "\n" + close + "\n").encode()).hexdigest(),
                             pins[f"rank-{rank}.txt"])
            self.assertEqual(hashlib.sha256(b"").hexdigest(), pins[f"rank-{rank}.log"])


class SlurmIncident(unittest.TestCase):
    def setUp(self):
        # Both routes use one build. The prior build has independent seals.
        with gzip.open(DATA / "slurm" / "timing-5396.txt.gz") as stream:
            self.prior, self.trial = json.loads(stream.read().splitlines()[1])
        self.assertEqual(self.prior["binary"], "ebb6e567f06ed2b242839c683db7bfef370f86fe2de2306ab435b6b8b9ececc3")
        self.assertEqual(self.trial["binary"], self.prior["binary"])
        self.assertEqual(self.trial["checkpoint"], self.prior["checkpoint"])
        native = gzip.decompress((DATA / "slurm" / "checkpoint.bin.gz").read_bytes())
        self.assertEqual(hashlib.sha256(native).hexdigest(), self.trial["checkpoint"])
        old = gzip.decompress((previous.DATA / "slurm" / "checkpoint.bin.gz").read_bytes())
        self.assertEqual(hashlib.sha256(old).hexdigest(),
                         "436c21dceb99dc7a2411a73e261b7437d6acf9939192e69c5e54696a63823098")
        self.assertEqual(compare_checkpoints.compare(
            old, native, "a03497b9de70c12bad58758e8c2e6c224ef66e24b6381b2db09d24dacf7188e9",
            self.trial["binary"]), 11214)

    def test_matched_gas_placements(self):
        # Four paired repeats. Alternate which route goes first, keeping
        # the same cores, global cut and thread count within each job.
        for nodes, job, archive_hash, manifest in (
                (1, 5396, "709501083f92be94ffba6cfc57eef6ad8ffa5e80ee090629fe26fcf9a356c40c", "dffa048eda771195efdfe976acde30a5337e4e0a2c773776663ad5cffac7fb34"),
                (2, 5398, "856e65735bb7ad3b6f1c28be6ee01500c58492ad9cc05861bb740cdb22a43a50", "5771fbabc90b26cca72bfb7abb6a9d13550fd9ec76874b6d30717350dc0b3a82")):
            path = DATA / "slurm"/f"timing-{job}.txt.gz"
            self.assertEqual(sha(path), archive_hash)
            lines = gzip.decompress(path.read_bytes()).splitlines(keepends=True)
            self.assertEqual(len(lines), 28)
            def digest(raw):
                return hashlib.sha256(raw).hexdigest()
            self.assertEqual(digest(b"".join(lines[8:])), manifest)
            pins = {k: v for v, k in (s.decode().split() for s in lines[8:])}
            self.assertEqual(len(pins), 20)
            binds = None
            for i, order in enumerate(("prior trial", "trial prior", "trial prior", "prior trial")):
                prefix = f"timing-{job}/{i+1}/"
                label, row = lines[2*i:2*i+2]
                self.assertEqual(digest(label), pins[prefix+"order"])
                self.assertEqual(label.decode().strip(), order)
                self.assertEqual(digest(row), pins[prefix+"record.json"])
                pair = json.loads(row)
                for doc, ref, name in zip(pair, (self.prior, self.trial), ("prior", "trial"), strict=True):
                    self.assertEqual(doc["binary"], ref["binary"])
                    self.assertEqual(doc["checkpoint"], ref["checkpoint"])
                    self.assertEqual(doc["checkpoint"], pins[prefix+name+"/checkpoint"])
                    placement = [(r["node"], r["cpus"]) for r in doc["ranks"]]
                    if binds is None:
                        binds = placement
                    self.assertEqual(placement, binds)
                    self.assertEqual([n for n, _ in binds], [j*nodes//4 for j in range(4)])
                    self.assertTrue(all(len(cpus) == 2 for _, cpus in binds))
                    self.assertEqual(len({(n, c) for n, cpus in binds for c in cpus}), 8)
                    for scheduled, original in zip(doc["ranks"], ref["ranks"], strict=True):
                        self.assertEqual(scheduled["trace"], original["trace"])
                        self.assertEqual(self.untimed(scheduled), self.untimed(original))
                incident_clocks.paired(*pair)
                compare_checkpoints.histories(
                    incident_clocks.normalize(pair[0], False, matched=True),
                    incident_clocks.normalize(pair[1], True, matched=True))

    def untimed(self, rank):
        rows = []
        for line in rank["diagnostics"]:
            fields = line.split()
            if fields[0] == "COST":
                self.assertEqual(len(fields), 6)
                self.assertTrue(0 < float(fields[2]) < float("inf") and int(fields[3]) > 0)
                fields = fields[:2] + fields[4:]
            elif fields[0] == "WINDOW":
                self.assertEqual(len(fields), 12)
                self.assertTrue(all(0 <= float(v) < float("inf") for v in fields[9:]))
                fields = fields[:9]
            elif fields[0] == "SWEEPS":
                self.assertEqual(len(fields), 7)
                self.assertGreaterEqual(int(fields[-1]), 0)
                fields = fields[:-1]
            rows.append(fields)
        return rows


if __name__ == "__main__":
    unittest.main()
