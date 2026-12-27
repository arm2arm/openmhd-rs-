"""Standard-library checks for the original C1 epoch review and its Rust subset."""
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import tarfile
import unittest

from review_matched_box import review_decisions, review_inventory


class ReviewInventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The same small archive is staged alongside the scripts on REANA.
        path = Path(__file__).with_name("matched-3dc41ea718.tar.gz")
        if not path.is_file():
            path = path.parents[2] / "tests/reference/c1_nonlinear_clock" / path.name
        body = path.read_bytes()
        if hashlib.sha256(body).hexdigest() != "d27a4a7219f2c0a544fcf755a1a8e99352037125a6c0cfe3ceb4537c267db587":
            raise ValueError("wrong matched archive")
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as archive:
            def read(suffix):
                name, = [name for name in archive.getnames() if name.endswith(suffix)]
                return json.load(archive.extractfile(name))

            cls.examples = [
                (read("selected/validation.json"),
                 [read(f"selected/epoch-{i}/outputs/review.json") for i in range(1, 4)]),
                (read("matched-box64-slurm/resolved-protocol.json"),
                 [read(f"matched-box64-slurm/epoch-{i}.json") for i in range(1, 4)]),
            ]

    def test_archived_scopes(self):
        for plan, reports in self.examples:
            for i, report in enumerate(reports, 1):
                manifest = deepcopy(report["input"])
                selected, pairs = review_inventory(plan, manifest)
                self.assertEqual(set(selected), set(report["receipts"]))
                self.assertEqual(set(pairs), set(report["powers"]))
                verdict = review_decisions("matched", report["powers"], report["halo_tests"], i == 3)
                self.assertEqual(verdict, (report["power_passed"], report["haloes_passed"]))
                manifest["scope"] = "rust-refinement"
                manifest["inputs"] = {k: v for k, v in manifest["inputs"].items()
                                      if not k.startswith("gadget-")}
                selected, pairs = review_inventory(plan, manifest)
                self.assertEqual(set(selected), {k for k in plan["selections"] if k.startswith("rust")})
                self.assertEqual(set(pairs), {k for k in report["powers"] if k.startswith("rust")})
                powers = {k: report["powers"][k] for k in pairs}
                haloes = {"rust_time": report["halo_tests"]["rust_time"]} if i == 3 else None
                expected = all(row["passed"] for k in ("rust_time", "rust_mesh") for row in powers[k])
                self.assertEqual(review_decisions("rust-refinement", powers, haloes, i == 3)[0], expected)

        # The older adaptive run used fine local clocks on both sides of the mesh pair.
        plan, reports = deepcopy(self.examples[1])
        manifest = reports[0]["input"]
        names = {"rust256": "adaptive256-fine", "rust512": "adaptive512", "rust512-half": "adaptive512-fine"}
        for old, new in names.items():
            plan["selections"][new] = plan["selections"].pop(old)
            for ext in (".json", ".gz"):
                manifest["inputs"][new+ext] = manifest["inputs"].pop(old+ext)
        for pair in plan["power"]["comparisons"].values():
            for role in ("candidate", "reference"):
                pair[role] = names.get(pair[role], pair[role])
        plan["haloes"]["finest_rust_selection"] = "adaptive512-fine"
        plan["power"]["comparisons"]["rust_mesh"]["reference"] = "adaptive512-fine"
        self.assertEqual(len(review_inventory(plan, manifest)[1]), 5)

    def test_incomplete_pairs(self):
        for change in (
            lambda p: p["selections"].pop("gadget-force"),
            lambda p: p["selections"]["rust512"].update(engine="gadget"),
            lambda p: p["power"]["comparisons"].clear(),
            lambda p: p["power"]["comparisons"].pop("matched"),
            lambda p: p["power"]["comparisons"]["matched"].pop("relative_power_limit"),
            lambda p: p["power"]["comparisons"]["rust_time"].update(reference="rust512"),
            lambda p: p["power"]["comparisons"]["rust_mesh"].update(reference="rust512-half"),
            lambda p: p["power"]["comparisons"]["rust_time"].update(coherence_min=.98),
        ):
            plan, reports = deepcopy(self.examples[1])
            change(plan)
            with self.assertRaises(ValueError):
                review_inventory(plan, reports[0]["input"])

    def test_modes_bins_and_epochs(self):
        for name, key, value in (("power", "mode_edges", [2, 4, 8, 12]),
                                 ("haloes", "required_bin_lower_edges", []),
                                 ("haloes", "required_bin_lower_edges", [128, 128]),
                                 ("haloes", "comparison_scale_factor", .99)):
            plan, reports = deepcopy(self.examples[1])
            plan[name][key] = value
            with self.assertRaises(ValueError):
                review_inventory(plan, reports[0]["input"])
        for index in (0, -1, 4, True, 1.0):
            plan, reports = self.examples[0]
            with self.assertRaises(ValueError):
                review_inventory(plan, dict(reports[0]["input"], epoch_index=index))

    def test_manifest_pins(self):
        for missing in ("validation.json", "particles.csv.gz", "rust256.json", "gadget-force.gz"):
            plan, reports = deepcopy(self.examples[1])
            manifest = reports[0]["input"]
            del manifest["inputs"][missing]
            with self.assertRaises(ValueError):
                review_inventory(plan, manifest)

    def test_empty_verdicts(self):
        for change in (
            lambda r: r["powers"].clear(),
            lambda r: r["powers"]["matched"].pop(),
            lambda r: r["halo_tests"].clear(),
            lambda r: r["halo_tests"].pop("matched"),
            lambda r: r["halo_tests"]["rust_time"].pop("128"),
        ):
            report = deepcopy(self.examples[1][1][-1])
            change(report)
            with self.assertRaises(ValueError):
                review_decisions("matched", report["powers"], report["halo_tests"], True)


if __name__ == "__main__":
    unittest.main()
