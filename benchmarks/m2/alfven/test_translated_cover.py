"""Exercise the B01 handoff using the published reader and compressed plan inventory."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from adopt_translated_cover import (MODULE, NEW, OLD, PRIOR, encode, lineage, pin, qualification,
                                     resume_args, select_cover)
from translated_cover import WAVES, qualified_reader

PROOF = Path(__file__).resolve().parents[3] / "tests/reference/m2c_oblique_wave/b01-translated-w36-20261214"


class CoverHandoff(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.inputs = json.loads((PROOF / "inputs.json").read_bytes())
        self.translated = qualified_reader(PROOF.parent / PRIOR)
        # Reconstruct the frozen reader without keeping a second copy in Git.
        i = self.translated.index(b"    # Translating the original periodic bins")
        j = self.translated.index(b"    geometry = PeriodicCover(", i)
        self.legacy = self.translated[:i] + self.translated[j:].replace(b" translation=translation,", b"", 1)
        self.assertEqual(pin(self.legacy), OLD)

    def parents(self, wave="standing", window=36, first=None):
        frames, plans = [], []
        for i in range(3):
            stage = self.root / f"{wave}-{i}"
            inputs = stage / "inputs"
            inputs.mkdir(parents=True, exist_ok=True)
            data = deepcopy(self.inputs["common"])
            parent = self.inputs["parents"][stage.name]
            case = dict(data["case"], wave=wave, window=window, boost=i,
                        parent_sha256=parent["checkpoint"]["sha256"], args=resume_args(wave, i))
            plan = dict(data["plan"], case=pin(encode(case)), workers=12 if i == 2 else 8, parent=parent)
            if first is not None:
                plan["translated_cover"] = deepcopy(lineage(first))
                plan["readers"][MODULE] = deepcopy(NEW)
            (inputs / MODULE).write_bytes(self.legacy if first is None else self.translated)
            frames.append((stage, None, {"case": case}, None, None))
            plans.append(plan)
        return frames, plans

    def test_six_archived_plans_and_one_module_change(self):
        self.assertEqual(pin(qualification(PROOF)), NEW)
        for wave in WAVES:
            frames, plans = self.parents(wave)
            cover = select_cover(PROOF, frames, plans, wave, 36)
            self.assertEqual(cover.receipt, lineage(37))
            for (stage, *_), plan in zip(frames, plans):
                old = deepcopy(plan)
                cover.stage(stage / "inputs", plan)
                self.assertEqual((stage / "inputs" / MODULE).read_bytes(), self.translated)
                self.assertEqual(plan.pop("translated_cover"), lineage(37))
                self.assertEqual(plan["readers"].pop(MODULE), NEW)
                del old["readers"][MODULE]
                self.assertEqual(plan, old)

    def test_inheritance_does_not_replace_a_reader_twice(self):
        frames, plans = self.parents(window=39, first=38)
        cover = select_cover(None, frames, plans, "standing", 39)
        self.assertIsNone(cover.candidate)
        before = deepcopy(plans)
        for (stage, *_), plan in zip(frames, plans):
            cover.stage(stage / "inputs", plan)
        self.assertEqual(plans, before)
        with self.assertRaises(ValueError):
            select_cover(PROOF, frames, plans, "standing", 39)

    def test_refuse_mixed_or_relabelled_frames(self):
        for mutation in ("reader", "receipt", "scope", "missing"):
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                frames, plans = self.parents(window=39, first=38)
                if mutation == "reader":
                    (frames[1][0] / "inputs" / MODULE).write_bytes(self.legacy)
                elif mutation == "receipt":
                    plans[1]["translated_cover"]["first_window"] = 39
                elif mutation == "scope":
                    plans[1]["translated_cover"]["replays"] = "0" * 64
                else:
                    del plans[1]["translated_cover"]
                select_cover(None, frames, plans, "standing", 39)

    def test_refuse_changed_profile_even_with_matching_case_pin(self):
        for field in ("binary", "workers", "args", "reuse_vertex_supports", "reader", "parent"):
            frames, plans = self.parents()
            case, plan = frames[2][2]["case"], plans[2]
            if field == "binary":
                case["binary"] = "0" * 64
            elif field == "args":
                case["args"][4] = "64"
            elif field == "workers":
                plan["workers"] = 8
            elif field == "reader":
                plan["readers"]["run.py"]["sha256"] = "0" * 64
            elif field == "parent":
                case["parent_sha256"] = "0" * 64
            else:
                plan[field] = False
            plan["case"] = pin(encode(case))
            with self.subTest(field=field), self.assertRaises(ValueError):
                select_cover(PROOF, frames, plans, "standing", 36)

    def test_refuse_unknown_proofs_and_premature_change(self):
        frames, plans = self.parents(window=35)
        with self.assertRaises(ValueError):
            select_cover(PROOF, frames, plans, "standing", 35)
        for filename in ("inputs.json", "replays.json"):
            (self.root / filename).write_bytes((PROOF / filename).read_bytes())
        (self.root / "replays.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "evidence"):
            qualification(self.root)
        (self.root / "verification.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "proof"):
            qualified_reader(self.root)


if __name__ == "__main__":
    unittest.main()
