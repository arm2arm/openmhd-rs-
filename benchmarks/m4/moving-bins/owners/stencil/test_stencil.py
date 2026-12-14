"""Replay the two-node gas predictor campaign and perturb the evidence."""
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import unittest

from verify import verify

ROOT = Path(__file__).resolve().parents[5]
DATA = ROOT/"tests/reference/m3_moving_owners"
SOURCE = "918c947999b91f40280aa0a6af8529bc40da0fa3"
OLDER = "098c111b35b878e08b4afeec5c6f59a613de35df"
WRITER = "019f818c2ccd306e8fa8b714ec7a065e4c0c6220"
CASES = {
    2129: ("irregular", "mixed", 2, 8, True),
    2130: ("wave", "switch", 4, 16, False),
    2131: ("gas", "mixed", 4, 12, False),
    2132: ("wave", "deep", 6, 14, False),
    2133: ("wave", "switch", 4, 48, False),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(job, source=SOURCE):
    return json.loads(gzip.decompress((DATA/source[:10]/f"{job}.json.gz").read_bytes()))


class PredictionTests(unittest.TestCase):
    def test_matrix(self):
        folder = DATA/SOURCE[:10]
        manifest = json.loads((folder/"checks.json").read_bytes())
        self.assertEqual(manifest["source"], SOURCE)
        self.assertEqual(set(map(str, CASES)), set(manifest["archives"]))
        for path, digest in manifest["sources"].items():
            self.assertEqual(sha((ROOT/path).read_bytes()), digest)
        for job, case in CASES.items():
            with self.subTest(job=job):
                record = manifest["archives"][str(job)]
                self.assertEqual(sha((folder/f"{job}.json.gz").read_bytes()), record["sha256"])
                run = read(job)
                self.assertEqual((run["job"], run["source"]), (job, SOURCE))
                for key in ("binary", "runner"):
                    self.assertEqual(run[key], manifest[key])
                out = verify(run)
                summary = json.dumps(out, sort_keys=True, allow_nan=False).encode()
                self.assertEqual(sha(summary), record["summary_sha256"])
                for key, value in record.items():
                    if not key.endswith("sha256"):
                        self.assertEqual(out[key], value)
                parts = out["segments"]
                ref, current = parts["baseline"], parts["direct"]
                self.assertEqual((out["problem"], out["mode"], parts["prefix"]["ranks"],
                                  current["ranks"], out["parallel"]), case)
                self.assertEqual(current["cuts"], ref["cuts"])
                self.assertEqual(current["cuts"], parts["restart"]["cuts"])
                self.assertEqual(current["checkpoint_bytes"], ref["checkpoint_bytes"])
                self.assertGreater(parts["forced"]["migration_bytes"], 0)
                self.assertGreater(current["gas_bytes"], 0)
                self.assertLess(current["prediction_bytes"], ref["prediction_bytes"])
                if case[0] == "wave" and case[3] == 48:
                    self.assertLess(current["peak_gas"], out["cells"])

    def test_previous_native_states(self):
        folder = DATA/SOURCE[:10]
        data = (folder/"images.json").read_bytes()
        manifest = json.loads((folder/"checks.json").read_bytes())
        self.assertEqual(sha(data), manifest["cross_build"]["sha256"])
        receipts = json.loads(data)
        groups = [(2113, 2129), (2110, 2130, 2120), (2111, 2131),
                  (2112, 2132), (2116, 2133, 2121)]
        self.assertEqual(set(receipts), {str(j) for group in groups for j in group})
        fingerprints = {}
        for group in groups:
            expected = {}
            for rev, job in zip((OLDER, SOURCE, WRITER), group):
                run = read(job, rev)
                self.assertEqual(run["source"], rev)
                image = receipts[str(job)]
                self.assertEqual(image["source_id"], fingerprints.setdefault(rev, image["source_id"]))
                parts = run["segments"]
                for key in ("prefix", "serial"):
                    row = image[key]
                    self.assertEqual(row["file"], parts[key]["checkpoint"])
                    digest = (row["compared_bytes"], row["sha256"])
                    self.assertEqual(digest, expected.setdefault(key, digest))
                lines = parts["serial"]["reports"][0]["trace"].splitlines()
                science = [line.split()[8:-1] for line in lines]
                self.assertEqual(science, expected.setdefault("science", science))
        self.assertEqual(len(set(fingerprints.values())), 3)

    def test_bad_evidence(self):
        def perturb(lines, tag, column):
            for i, line in enumerate(lines):
                if line.startswith(tag+" "):
                    tokens = line.split()
                    tokens[column] = str(int(tokens[column])+1)
                    lines[i] = " ".join(tokens)
                    return
            self.fail(f"missing counter {tag}")

        sample = read(2130)
        for bad in ("gas", "clock", "fold", "duplicate", "missing", "extra", "summary",
                    "owner", "writer", "digest", "cells", "cost", "affinity", "restart"):
            with self.subTest(bad=bad):
                run = deepcopy(sample)
                meta = run["segments"]
                a, b = meta["direct"]["reports"][:2]
                if bad == "gas":
                    perturb(a["predict"], "GAS", 6)
                elif bad == "clock":
                    perturb(a["predict"], "GAS", 2)
                elif bad == "fold":
                    perturb(b["predict"], "FOLD", 5)
                elif bad == "duplicate":
                    a["predict"].append(a["predict"][0])
                elif bad == "missing":
                    a["predict"].pop()
                elif bad == "extra":
                    meta["baseline"]["reports"][0]["predict"].append(a["predict"][0])
                elif bad == "summary":
                    # Preserve the measured total to test independent reconstruction.
                    perturb(a["stats"], "ROUTE", -2)
                    perturb(a["stats"], "COST", -1)
                elif bad == "owner":
                    perturb(a["stats"], "PLAN", 6)
                elif bad == "writer":
                    perturb(a["stats"], "WRITE", 3)
                elif bad == "digest":
                    meta["prefix"]["checkpoint"] = "0"*64
                elif bad == "cells":
                    a["halo"].clear()
                elif bad == "cost":
                    perturb(a["stats"], "COST", -1)
                elif bad == "affinity":
                    b.update(node=a["node"], cpus=a["cpus"])
                else:
                    row = meta["restart"]["reports"][0]
                    row["trace"] = row["trace"].replace("RESUME 0 ", "RESUME 9 ")
                with self.assertRaises(ValueError):
                    verify(run)


if __name__ == "__main__":
    unittest.main()
