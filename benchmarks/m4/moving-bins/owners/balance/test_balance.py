"""Replay both success and failure controls from the sanitized rank traces."""
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import unittest

from verify import verify

ROOT = Path(__file__).resolve().parents[5]
SOURCE = "d283611f1ad5bf74ed7487daa843e4720af88e77"
DATA = ROOT/"tests/reference/m3_moving_owners"/SOURCE[:10]
CASES = {
    2073: ("wave", "switch", 4, 16),
    2074: ("gas", "mixed", 4, 12),
    2075: ("wave", "deep", 6, 14),
    2076: ("wave", "mixed", 4, 8),
    2079: ("wave", "switch", 4, 48),
}


def packet(job):
    return json.loads(gzip.decompress((DATA/f"{job}.json.gz").read_bytes()))


class BalanceTests(unittest.TestCase):
    def test_matrix(self):
        manifest = json.loads((DATA/"checks.json").read_bytes())
        self.assertEqual(manifest["source"], SOURCE)
        self.assertEqual(set(manifest["archives"]), set(map(str, CASES)))
        for path, digest in manifest["sources"].items():
            self.assertEqual(hashlib.sha256((ROOT/path).read_bytes()).hexdigest(), digest)
        traces = {}
        for job, case in CASES.items():
            run = packet(job)
            entry = manifest["archives"][str(job)]
            data = (DATA/f"{job}.json.gz").read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])
            self.assertEqual((run["job"], run["source"], run["binary"]), (job, SOURCE, manifest["binary"]))
            outcome = verify(run)
            self.assertEqual(outcome, entry["summary"])
            reference = run["segments"]["serial"]["reports"][0]["trace"]
            self.assertEqual(reference, traces.setdefault(case[:2], reference))
            parts = outcome["segments"]
            self.assertEqual((outcome["problem"], outcome["mode"],
                              parts["prefix"]["ranks"], parts["direct"]["ranks"]), case)
            self.assertGreater(parts["forced"]["migration_bytes"], 0)
            for tag in ("direct", "prefix", "restart"):
                self.assertEqual(parts[tag]["migration_bytes"], 0)
            if case[1] != "switch":
                self.assertTrue(all(c[3] == 0 for c in parts["direct"]["cuts"]))
            else:
                self.assertLess(parts["direct"]["peak_closes"][2], parts["penalty"]["peak_closes"][2])

    def test_reject_corruption(self):
        good = packet(2073)
        for bad in ("cost", "tick", "halo", "digest", "binding", "caps",
                    "owner", "closes", "threshold", "penalty", "policy", "resume"):
            with self.subTest(bad=bad):
                run = deepcopy(good)
                parts = run["segments"]
                segment = parts["direct"]
                rows = segment["reports"]
                log = rows[0]["stats"]
                if bad == "cost":
                    log[:] = [v for v in log if not v.startswith("COST ")]
                elif bad == "tick":
                    lines = rows[0]["trace"].splitlines()
                    lines[2] = lines[2][:-64]+"0"*64
                    rows[0]["trace"] = "\n".join(lines)
                elif bad == "halo":
                    parts["forced"]["reports"][0]["halo"].clear()
                elif bad == "digest":
                    segment["checkpoint"] = "0"*64
                elif bad == "binding":
                    rows[1].update(node=rows[0]["node"], cpus=rows[0]["cpus"])
                elif bad == "caps":
                    log.remove("REJECT 0 caps")
                elif bad == "owner":
                    log[:] = [v for v in log if not v.startswith("PLAN 0 3 ")]
                elif bad == "closes":
                    log[:] = ["CLOSE 0 1 0 1" if v.startswith("CLOSE 0 1 ") else v for v in log]
                elif bad == "policy":
                    parts["prefix"]["policy"] = "forced"
                elif bad == "resume":
                    first = parts["restart"]["reports"][0]
                    first["trace"] = first["trace"].replace("RESUME 0 ", "RESUME 8 ")
                else:
                    # Alter every rank together. Agreement between ranks alone
                    # must not suffice to accept an impossible decision.
                    target = parts["penalty"] if bad == "penalty" else segment
                    for row in target["reports"]:
                        for i, line in enumerate(row["stats"]):
                            tokens = line.split()
                            if tokens[0] == "PLAN" and tokens[2] == "2":
                                if bad == "penalty":
                                    tokens[-1] = tokens[-3]
                                else:
                                    tokens[6] = tokens[5]
                                row["stats"][i] = " ".join(tokens)
                with self.assertRaises(ValueError):
                    verify(run)


if __name__ == "__main__":
    unittest.main()
