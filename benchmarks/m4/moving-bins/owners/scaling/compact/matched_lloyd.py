"""Shared consistency checks for the matched Lloyd MPI control and candidate."""
import gzip
import hashlib
import json

import compare_checkpoints
import plane_rows
from compact_run import sha


class SlurmChecks:
    def check_recovery(self, data, source, job, binary, digest):
        doc = json.loads((data / "faults.json").read_bytes())
        self.assertEqual(doc["source"], source)
        self.assertEqual(doc["job"], job)
        self.assertEqual(doc["binary"], binary)
        manifest = "".join(line + "\n" for line in doc["checks"])
        self.assertEqual(hashlib.sha256(manifest.encode()).hexdigest(), digest)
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

    def check_native(self, data, previous, first_job, driver, prior_driver, prior_checkpoint):
        # Both routes use one build. The prior build has independent seals.
        with gzip.open(data / "slurm" / f"timing-{first_job}.txt.gz") as stream:
            self.prior, self.trial = json.loads(stream.read().splitlines()[1])
        self.assertEqual(self.prior["binary"], driver)
        self.assertEqual(self.trial["binary"], driver)
        self.assertEqual(self.trial["checkpoint"], self.prior["checkpoint"])
        native = gzip.decompress((data / "slurm" / "checkpoint.bin.gz").read_bytes())
        self.assertEqual(hashlib.sha256(native).hexdigest(), self.trial["checkpoint"])
        old = gzip.decompress((previous / "slurm" / "checkpoint.bin.gz").read_bytes())
        self.assertEqual(hashlib.sha256(old).hexdigest(), prior_checkpoint)
        self.assertEqual(compare_checkpoints.compare(old, native, prior_driver, driver), 11214)

    def check_placements(self, data, runs, normalize):
        # Alternate order while keeping the same cores, global cut and threads.
        for nodes, job, archive_hash, manifest in runs:
            path = data / "slurm" / f"timing-{job}.txt.gz"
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
                compare_checkpoints.histories(
                    plane_rows.without_timing(pair[0]),
                    plane_rows.without_timing(normalize(pair[1])))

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
