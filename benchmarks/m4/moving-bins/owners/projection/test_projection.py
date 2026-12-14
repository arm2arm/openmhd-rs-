"""Replay the two-node distributed projection campaign and perturb the evidence."""
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import unittest

from verify import verify

ROOT = Path(__file__).resolve().parents[5]
DATA = ROOT/"tests/reference/m3_moving_owners"
SOURCE = "727c5e6a4c71dcc269f000e62145323b4742313d"
OLDER = "918c947999b91f40280aa0a6af8529bc40da0fa3"
CASES = {
    2143: ("irregular", "mixed", 2, 8, True),
    2144: ("wave", "switch", 4, 16, False),
    2145: ("gas", "mixed", 4, 12, False),
    2146: ("wave", "deep", 6, 14, False),
    2147: ("wave", "switch", 4, 48, False),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(job, source=SOURCE):
    return json.loads(gzip.decompress((DATA/source[:10]/f"{job}.json.gz").read_bytes()))


class ProjectionTests(unittest.TestCase):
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
                self.assertEqual(current["prediction_bytes"], ref["prediction_bytes"])
                self.assertGreater(current["products"], 0)
                self.assertGreater(current["actions"], 0)
                self.assertGreater(current["vector_bytes"], 0)
                self.assertGreater(current["scalar_bytes"], 0)
                self.assertLess(current["peak_owned"], out["cells"])
                self.assertEqual(current["actions"],
                                 parts["prefix"]["actions"]+parts["restart"]["actions"])
                self.assertEqual(current["products"],
                                 parts["prefix"]["products"]+parts["restart"]["products"])
                if case[0] == "wave" and case[3] == 48:
                    self.assertLess(current["peak_gas"], out["cells"])

    def test_previous_native_states(self):
        folder = DATA/SOURCE[:10]
        data = (folder/"images.json").read_bytes()
        manifest = json.loads((folder/"checks.json").read_bytes())
        self.assertEqual(sha(data), manifest["cross_build"]["sha256"])
        receipts = json.loads(data)
        groups = [(2129, 2143), (2130, 2144), (2131, 2145), (2132, 2146), (2133, 2147)]
        self.assertEqual(set(receipts), {str(j) for group in groups for j in group})
        fingerprints = {}
        for group in groups:
            expected = {}
            for rev, job in zip((OLDER, SOURCE), group, strict=True):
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
        self.assertEqual(len(set(fingerprints.values())), 2)

    def test_equal_core_trials(self):
        from hybrid_check import check

        folder = DATA/SOURCE[:10]
        trials = json.loads((folder/"checks.json").read_bytes())["hybrid"]
        self.assertEqual(set(trials), set(map(str, range(2149, 2157))))
        control = read(2144)
        counts = {}
        masks = {}
        for j in range(2149, 2157):
            info = trials[str(j)]
            data = (folder/f"team-{j}.json.gz").read_bytes()
            self.assertEqual(info["sha256"], sha(data))
            run = json.loads(gzip.decompress(data))
            self.assertEqual((run["job"], run["ranks"]), (j, 2 << ((j-2149) % 4)))
            summary = check(run, control)
            self.assertEqual(summary, info["summary"])
            masks[j] = {(r["node"], cpu) for part in run["runs"]
                        for r in part["reports"] for cpu in r["cpus"]}
            self.assertEqual(len(masks[j]), 16)
            for mode in ("projection", "stencil"):
                key = (mode, run["ranks"])
                volume = summary[mode]["advance_bytes"]
                self.assertEqual(volume, counts.setdefault(key, volume))
        # Repeat trials paired across allocations have disjoint masks.
        for first in (2153, 2155):
            self.assertTrue(masks[first].isdisjoint(masks[first+1]))
        # Retain evidence of overlap with the original irregular run.
        busy = {(r["node"], cpu) for part in read(2143)["segments"].values()
                for r in part["reports"] for cpu in r["cpus"]}
        for j in (2151, 2152):
            self.assertTrue(busy.intersection(masks[j]))
        for bad in ("alias", "policy", "digest", "order", "width", "rank"):
            with self.subTest(bad=bad):
                trial = deepcopy(run)
                part = trial["runs"][0]
                first, second = part["reports"][:2]
                if bad == "alias":
                    second.update(node=first["node"], cpus=first["cpus"])
                elif bad == "policy":
                    first["screen"] = ["unexpected"]
                elif bad == "digest":
                    part["checkpoint"] = "0"*64
                elif bad == "order":
                    trial["runs"].reverse()
                elif bad == "width":
                    trial["threads"] *= 2
                else:
                    part["reports"].pop()
                with self.assertRaises(ValueError):
                    check(trial, control)

    def test_bad_evidence(self):
        def perturb(lines, tag, column):
            for i, line in enumerate(lines):
                if line.startswith(tag+" "):
                    tokens = line.split()
                    tokens[column] = str(int(tokens[column])+1)
                    lines[i] = " ".join(tokens)
                    return
            self.fail(f"missing counter {tag}")

        sample = read(2144)
        for bad in ("gas", "clock", "fold", "duplicate", "missing", "extra", "summary",
                    "owner", "writer", "digest", "cells", "cost", "affinity", "restart",
                    "matrix", "product", "sender", "order", "missing action", "normal", "extra action"):
            with self.subTest(bad=bad):
                run = deepcopy(sample)
                meta = run["segments"]
                a, b = meta["direct"]["reports"][:2]
                if bad == "matrix":
                    perturb(a["screen"], "SCREEN", 4)
                elif bad == "product":
                    perturb(a["screen"], "SCREEN 0 1 screen-products", -2)
                elif bad == "sender":
                    perturb(a["screen"], "SCREEN", -1)
                elif bad == "order":
                    perturb(a["screen"], "SCREEN", 2)
                elif bad == "missing action":
                    a["screen"].pop()
                elif bad == "extra action":
                    meta["baseline"]["reports"][0]["screen"].append(a["screen"][0])
                elif bad == "normal":
                    a["screen"].append(a["screen"][1])
                elif bad == "gas":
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
