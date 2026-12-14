"""Check timing coverage, work ownership, transport accounting and exact restart."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from analyze_opening import PHASES, SOURCE, read, sha, verify

ROOT = Path(__file__).resolve().parents[6]
DATA = ROOT / "tests/reference/m3_moving_owners" / SOURCE[:10]


class OpeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seal = json.loads((DATA/"checks.json").read_bytes())
        cls.runs = {name: read(DATA/f"{desc['job']}.json.gz") for name, desc in cls.seal["runs"].items()}

    def test_scientific_replay(self):
        self.assertEqual(self.seal["source"], SOURCE)
        self.assertEqual(set(self.runs), set(PHASES))
        for path, digest in self.seal["tools"].items():
            self.assertEqual(sha(ROOT/path), digest)
        for name, run in self.runs.items():
            entry = self.seal["runs"][name]
            self.assertEqual(run["binary"], self.seal["binaries"]["driver"])
            self.assertEqual(run["job"], entry["job"])
            self.assertEqual(entry["sha256"], sha(DATA/f"{entry['job']}.json.gz"))
        results = verify(self.runs)
        self.assertEqual(results, self.seal["results"])
        for name in ("wave", "gas"):
            changes = [r[-1] for r in results[name]["window"]["cuts"]]
            self.assertEqual(changes, [0, 0, 320, 0] if name == "wave" else [0]*4)
        for name, ranks, count in (("prefix", 2, 1), ("restart", 4, 3),
                                   ("window", 4, 4), ("wide", 8, 4)):
            row = results[name][name]
            self.assertEqual(row["opening_tasks"], [count*192//ranks]*ranks)
            self.assertGreater(row["prediction_bytes"], 0)
            self.assertGreater(row["proof_bytes"], 0)
            self.assertFalse(any(cut[-1] for cut in row["cuts"]))

    def test_endpoints_and_rollback(self):
        native = self.seal["native"]
        self.assertGreater(native["pending_bytes"], native["endpoint_bytes"])
        self.assertNotEqual(native["pending"], native["endpoint"])
        for name in ("serial", "clip", "window", "wide", "restart", "prefix"):
            part = self.runs[name]["runs"][name]
            self.assertEqual(part["checkpoint"], native["pending" if name == "prefix" else "endpoint"])
        for job, route in (("2290", "direct"), ("2291", "relay")):
            rows = [f"WINDOW {rank} modes prediction proof retry" for rank in range(4)]
            self.assertEqual(self.seal["controls"][job], [route, *rows, f"COMPLETE {job}"])

    def test_against_previous_solver(self):
        previous = json.loads((DATA.parent / "c828e21ce1/images.json").read_bytes())
        path = DATA / "images.json"
        self.assertEqual(self.seal["images"]["sha256"], sha(path))
        current = json.loads(path.read_bytes())
        sources = set()
        for phase, job in (("wave", "2270"), ("gas", "2271"), ("serial", "2274")):
            self.assertEqual(previous[job], current[job])
            run = self.runs[phase]
            trial = current[str(run["job"])]
            sources.add(trial["source_id"])
            self.assertEqual(trial["serial"]["file"], run["runs"]["serial"]["checkpoint"])
            for key in ("sha256", "compared_bytes"):
                self.assertEqual(trial["serial"][key], previous[job]["serial"][key])
        self.assertEqual(len(sources), 1)

    def test_reject_missing_or_duplicated_tasks(self):
        for name, rank, field in (("window", 0, 3), ("wide", 7, 4), ("prefix", 1, 5),
                                  ("restart", 2, 7), ("window", 1, 8)):
            with self.subTest(case=name, field=field):
                runs = deepcopy(self.runs)
                report = runs[name]["runs"][name]["reports"][rank]
                tick = 2 if name == "restart" else 0
                fields = report["window"][tick].split()
                fields[field] = str(int(fields[field])+1)
                report["window"][tick] = " ".join(fields)
                with self.assertRaisesRegex(ValueError, "opening work split|opening inventory"):
                    verify(runs)

    def test_reject_changed_packet_size_on_all_ranks(self):
        runs = deepcopy(self.runs)
        for r in runs["window"]["runs"]["window"]["reports"]:
            fields = r["window"][0].split()
            fields[6] = str(int(fields[6])-1)
            r["window"][0] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "unexplained advance bytes"):
            verify(runs)

    def test_reject_opening_between_syncs(self):
        runs = deepcopy(self.runs)
        lines = runs["window"]["runs"]["window"]["reports"][0]["window"]
        fields = lines[1].split()
        fields[3:9] = lines[0].split()[3:9]
        lines[1] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "spurious opening exchange"):
            verify(runs)

    def test_reject_bad_timer(self):
        runs = deepcopy(self.runs)
        lines = runs["clip"]["runs"]["clip"]["reports"][0]["window"]
        fields = lines[0].split()
        fields[-1] = "9999.000000000"
        lines[0] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "unaccounted opening time"):
            verify(runs)

    def test_reject_changed_restart(self):
        runs = deepcopy(self.runs)
        part = runs["restart"]["runs"]["restart"]["reports"][3]
        rows = part["trace"].splitlines()
        fields = rows[1].split()
        fields[-1] = "0"*64
        rows[1] = " ".join(fields)
        part["trace"] = "\n".join(rows)
        with self.assertRaisesRegex(ValueError, "serial divergence"):
            verify(runs)


if __name__ == "__main__":
    unittest.main()
