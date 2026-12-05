import json
from pathlib import Path
import tempfile
import unittest

from review_adaptive_box import verify_recovered_fine
from run_adaptive_interval import pin


class AdaptiveRecoveryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        self.original = base / "original"
        self.recovery = base / "recovery"
        self.selection = "adaptive512-fine"
        settings = {"mesh": 512, "eta": 0.0025}
        self.plan = dict(finest_rust_selection=self.selection, scale_factors=[0.35, 0.59, 1.0],
                         selections={self.selection: settings})
        self.old_jobs = ["140", "141", "142"]
        self.new_jobs = ["208", "209", "210"]
        for root, jobs in ((self.original, self.old_jobs), (self.recovery, self.new_jobs)):
            (root / "submissions").mkdir(parents=True)
            self.write(root / "plan.json", self.plan)
            for name in ("original-protocol.json", "revision", "cosmology-box",
                         "particles.csv.gz", "run_adaptive_interval.py"):
                (root / name).write_bytes(name.encode())
            for epoch, job in enumerate(jobs, 1):
                (root / "submissions" / f"{self.selection}-{epoch}").write_text(job + "\n")

        (self.original / "restart-canary").mkdir()
        canary = self.original / "restart-canary/verified.json"
        self.write(canary, {"passed": True})
        (self.recovery / "original").mkdir()
        log = self.recovery / "original/interrupted.log"
        log.write_text("original job interrupted before checkpoint\n")
        seed = self.recovery / "seed.sha256"
        seed.write_text("original selection input manifest\n")
        prepared = self.recovery / "prepared.json"
        self.write(prepared, dict(schema="openmhd-c1-finest-chain-recovery-v1",
                                  selection=self.selection, parameters=settings,
                                  plan=pin(self.original / "plan.json"), seed=pin(seed),
                                  restart_proof=pin(canary), interrupted_log=pin(log),
                                  prior_jobs=self.old_jobs))
        self.submission = dict(preparation=pin(prepared), prior_jobs=self.old_jobs,
                               jobs={str(epoch): job for epoch, job in enumerate(self.new_jobs, 1)})
        self.write(self.recovery / "submissions.json", self.submission)

    @staticmethod
    def write(path, value):
        path.write_text(json.dumps(value, sort_keys=True) + "\n")

    def test_receipt_pins_the_separately_submitted_finest_chain(self):
        route = verify_recovered_fine(self.original, self.recovery, self.plan)
        self.assertEqual(route, dict(selection=self.selection, jobs=self.new_jobs,
                                    preparation=pin(self.recovery / "prepared.json"),
                                    submissions=pin(self.recovery / "submissions.json")))

    def test_rejects_a_changed_recovery_input_or_an_original_job(self):
        catalogue = self.recovery / "particles.csv.gz"
        catalogue.write_bytes(b"other initial particles")
        with self.assertRaisesRegex(ValueError, "same recovered C1 input particles.csv.gz"):
            verify_recovered_fine(self.original, self.recovery, self.plan)
        catalogue.write_bytes((self.original / catalogue.name).read_bytes())
        self.submission["jobs"]["2"] = self.old_jobs[1]
        self.write(self.recovery / "submissions.json", self.submission)
        (self.recovery / "submissions" / f"{self.selection}-2").write_text(self.old_jobs[1] + "\n")
        with self.assertRaisesRegex(ValueError, "distinct submitted recovery allocations"):
            verify_recovered_fine(self.original, self.recovery, self.plan)


if __name__ == "__main__":
    unittest.main()
