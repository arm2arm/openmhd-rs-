"""Audit the two-node evidence, including the native cross-build comparisons."""
import gzip
import hashlib
import json
from pathlib import Path
import struct
import unittest

from check_images import MOVING, POINT, state
from verify import verify

ROOT = Path(__file__).resolve().parents[5]
DATA = ROOT/"tests/reference/m3_moving_owners"
PRIOR = "d283611f1ad5bf74ed7487daa843e4720af88e77"
HALO = "098c111b35b878e08b4afeec5c6f59a613de35df"
WRITER = "019f818c2ccd306e8fa8b714ec7a065e4c0c6220"
CASES = {
    HALO: {
        2110: ("wave", "switch", 4, 16),
        2111: ("gas", "mixed", 4, 12),
        2112: ("wave", "deep", 6, 14),
        2113: ("irregular", "mixed", 2, 8),
        2116: ("wave", "switch", 4, 48),
    },
    WRITER: {2120: ("wave", "switch", 4, 16), 2121: ("wave", "switch", 4, 48)},
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(source, job):
    return json.loads(gzip.decompress((DATA/source[:10]/f"{job}.json.gz").read_bytes()))


class HaloTests(unittest.TestCase):
    def test_matrix(self):
        for source, cases in CASES.items():
            folder = DATA/source[:10]
            manifest = json.loads((folder/"checks.json").read_bytes())
            self.assertEqual(source, manifest["source"])
            self.assertEqual(set(map(str, cases)), set(manifest["archives"]))
            for path, digest in manifest["sources"].items():
                self.assertEqual(sha((ROOT/path).read_bytes()), digest)
            for job, case in cases.items():
                with self.subTest(job=job):
                    entry = manifest["archives"][str(job)]
                    self.assertEqual(sha((folder/f"{job}.json.gz").read_bytes()), entry["sha256"])
                    run = read(source, job)
                    self.assertEqual(run["job"], job)
                    for key in ("source", "binary", "runner"):
                        self.assertEqual(run[key], manifest[key])
                    out = verify(run)
                    summary = json.dumps(out, sort_keys=True, allow_nan=False).encode()
                    self.assertEqual(sha(summary), entry["summary_sha256"])
                    for key, value in entry.items():
                        if not key.endswith("sha256"):
                            self.assertEqual(out[key], value)
                    parts = out["segments"]
                    self.assertEqual((out["problem"], out["mode"], parts["prefix"]["ranks"],
                                      parts["direct"]["ranks"]), case)
                    direct, base = parts["direct"], parts["baseline"]
                    self.assertLess(direct["peak_retained_faces"], out["faces"])
                    self.assertLess(direct["advance_bytes"], base["advance_bytes"])
                    self.assertEqual(direct["cuts"], base["cuts"])
                    self.assertEqual(parts["restart"]["cuts"], direct["cuts"])
                    self.assertEqual(sum(r[3] > 0 for r in direct["cuts"]), int(case[1] == "switch"))
                    if source == HALO:
                        self.assertGreater(parts["forced"]["migration_bytes"], 0)
                    else:
                        writer = parts["writer"]
                        self.assertEqual(writer["advance_bytes"], direct["advance_bytes"])
                        self.assertLess(writer["total_bytes"], parts["classic"]["total_bytes"])
                        self.assertLess(writer["checkpoint_bytes"], direct["checkpoint_bytes"])
                        self.assertGreater(writer["digest_bytes"], 0)

    def test_cross_build(self):
        folder = DATA/WRITER[:10]
        receipt = (folder/"images.json").read_bytes()
        manifest = json.loads((folder/"checks.json").read_bytes())
        self.assertEqual(sha(receipt), manifest["cross_build"]["sha256"])
        reports = json.loads(receipt)
        builds = {}
        pairs = [(2073, 2110, 2120), (2074, 2111), (2075, 2112), (2079, 2116, 2121)]
        self.assertEqual(set(reports), {str(j) for group in pairs for j in group})
        for group in pairs:
            expected = {}
            for rev, job in zip((PRIOR, HALO, WRITER), group):
                run = read(rev, job)
                self.assertEqual(run["source"], rev)
                report = reports[str(job)]
                self.assertEqual(report["source_id"], builds.setdefault(rev, report["source_id"]))
                parts = run["segments"]
                for key in ("prefix", "serial"):
                    row = report[key]
                    self.assertEqual(row["file"], parts[key]["checkpoint"])
                    self.assertEqual((row["compared_bytes"], row["sha256"]),
                                     expected.setdefault(key, (row["compared_bytes"], row["sha256"])))
                trace = parts["serial"]["reports"][0]["trace"]
                physical = [line.split()[8:-1] for line in trace.splitlines()]
                self.assertEqual(physical, expected.setdefault("trace", physical))
        self.assertEqual(len(set(builds.values())), 3)

    def test_nested_checkpoint(self):
        def seal(version, data):
            block = struct.pack("<16sQQ", b"OPENMHD-RESTART\0", version, len(data))+data
            return block+hashlib.sha256(block).digest()

        def image(source, executable, value, corrupt=False):
            size = struct.pack("<Q", 32)
            nested = seal(POINT, size+source+size+executable+value)
            if corrupt:
                nested = nested[:-1]+bytes([nested[-1] ^ 1])
            return seal(MOVING, struct.pack("<Q", len(nested))+nested+b"pending")

        a, b = bytes(32), bytes(range(32))
        raw = image(a, b, b"state")
        body, build = state(raw, b.hex())
        self.assertEqual(build, a.hex())
        self.assertEqual(body, state(image(b, a, b"state"), a.hex())[0])
        self.assertNotEqual(body, state(image(a, b, b"State"), b.hex())[0])
        with self.assertRaises(ValueError):
            state(raw, a.hex())
        for bad in (raw[:-1], image(a, b, b"state", corrupt=True)):
            with self.assertRaises(ValueError):
                state(bad, b.hex())

    def test_bad_evidence(self):
        def change(rows, kind, column, delta):
            for i, line in enumerate(rows):
                if line.startswith(kind+" "):
                    fields = line.split()
                    fields[column] = str(int(fields[column])+delta)
                    rows[i] = " ".join(fields)
                    return
            self.fail(f"missing test counter {kind}")

        for problem in ("cpu", "writer", "digest", "nonwriter", "halo", "sends", "pending",
                        "retained", "bytes", "cut", "clock", "migration", "resume", "hash"):
            with self.subTest(problem=problem):
                bad = read(HALO, 2110) if problem == "migration" else read(WRITER, 2120)
                parts = bad["segments"]
                target = parts["forced" if problem == "migration" else "writer"]
                first, second = target["reports"][:2]
                log = first["stats"]
                if problem == "cpu":
                    second.update(node=first["node"], cpus=first["cpus"])
                elif problem == "writer":
                    change(log, "WRITE", 3, -1)
                elif problem == "digest":
                    change(log, "WRITE", -1, 1)
                elif problem == "nonwriter":
                    change(log, "WRITE", 6, 1)
                elif problem == "halo":
                    first["halo"].pop()
                elif problem == "sends":
                    change(log, "ROUTE", 8, 1)
                elif problem == "pending":
                    change(log, "WRITE", 4, -1)
                elif problem == "retained":
                    change(log, "ROUTE", 3, -1)
                elif problem == "bytes":
                    # Preserve the measured total to exercise the independent count.
                    change(log, "ROUTE", -2, 1)
                    change(log, "COST", -1, 1)
                elif problem == "cut":
                    for tag in ("direct", "baseline", "classic", "writer"):
                        for row in parts[tag]["reports"]:
                            change(row["stats"], "PLAN", 6, 1)
                elif problem == "clock":
                    change(log, "CLOSE", 3, 1)
                elif problem == "migration":
                    change(log, "MOVE", -2, 1)
                elif problem == "resume":
                    row = parts["restart"]["reports"][0]
                    lines = row["trace"].splitlines()
                    change(lines, "RESUME", 2, 1)
                    row["trace"] = "\n".join(lines)
                else:
                    parts["restart"]["checkpoint"] = "0"*64
                with self.assertRaises(ValueError):
                    verify(bad)


if __name__ == "__main__":
    unittest.main()
