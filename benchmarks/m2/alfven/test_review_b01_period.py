import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import NAMESPACE_URL, uuid5

from evolution_inputs import RESOLVED_FACE_CHECKPOINT_MODE, RESOLVED_FACE_RESUME_MODE, sha
from oblique_wave import END
from review_b01_period import CAP, MANIFEST, WAVES, measure


def store(root, path, report):
    raw = json.dumps(report, sort_keys=True).encode()
    (root / path).write_bytes(raw)
    return dict(path=path, bytes=len(raw), sha256=sha(raw))


def campaign(root, windows=None):
    manifest = dict(schema=MANIFEST, waves={})
    for wave in WAVES:
        rows = manifest["waves"][wave] = []
        previous = [None] * 3
        start = 0.
        index = 0
        while start < END and (windows is None or index < windows):
            index += 1
            duration = min(END / CAP, END - start)
            stop = start + duration
            entries = []
            for boost, parent in enumerate(previous):
                name = f"{wave}-{index}-{boost}"
                totals = [1., float(boost), 0., 0., 1.]
                mode = RESOLVED_FACE_CHECKPOINT_MODE if parent is None else RESOLVED_FACE_RESUME_MODE
                digest = None if parent is None else parent["state"]
                case = dict(wave=wave, mesh="regular", motion="deforming", n=8, threads=4,
                            cap_count=CAP, event_level=8, window=index, boost=boost, args=[mode],
                            source="1" * 40, binary="2" * 64, catalog_sha256="3" * 64, parent_sha256=digest)
                state = sha((name + "-checkpoint").encode())
                snapshot = sha((name + "-snapshot").encode())
                report = dict(
                    schema="m2c-oblique-metric-checkpoint-review-v1", passed=True, case=case,
                    workflow=str(uuid5(NAMESPACE_URL, name)), raw_sha256=sha((name + "-raw").encode()),
                    parent_sha256=digest, initial_gas=totals, snapshot_sha256=snapshot,
                    initial=dict(time=start), final=dict(time=stop), intervals=256, ledgers=[None] * 256,
                    compulsory_face_samples=3036 if parent is None else 0,
                    clock=dict(start=start, end=stop, duration=duration, counts={"8": 256}),
                    checkpoint=dict(window=index, level=8, time=stop, bytes=82496, sha256=state),
                )
                if parent is not None:
                    report.update(parent_review_sha256=parent["review"],
                                  initial_snapshot_sha256=parent["snapshot"])
                entry = store(root, name + ".json", report)
                entries.append(entry)
                previous[boost] = dict(state=state, snapshot=snapshot, review=entry["sha256"])
            rows.append(entries)
            start = stop
    return manifest


def measured_pair(_base, boosted):
    case = boosted["case"]
    ok = not boosted.get("negative_fixture", False)
    return dict(boost=[case["boost"]], passed=ok, scaled_mean_difference=[0., 0.],
                snapshots=[dict(maximum_normalized_L1=0. if ok else 1e-7, maximum_geometry=0.)])


class B01PeriodTests(unittest.TestCase):
    @patch("review_b01_period.deforming_pair", side_effect=measured_pair)
    def test_exact_period_requires_all_windows_and_both_boosts(self, compare):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = campaign(root)
            all_windows = sum(map(len, manifest["waves"].values()))
            result = measure(root, manifest)
            self.assertTrue(result["passed"])
            self.assertTrue(result["complete"])
            self.assertFalse(result["whole_B01"])
            self.assertEqual(compare.call_count, 2 * all_windows)
            self.assertEqual(result["native_windows"], 3 * all_windows)

            last_entries = manifest["waves"]["travelling"][-1]
            last = last_entries[-1]["path"]
            report = json.loads((root / last).read_bytes())
            report["negative_fixture"] = True
            last_entries[-1] = store(root, last, report)
            failed = measure(root, manifest)
            self.assertTrue(failed["complete"])
            self.assertFalse(failed["passed"])
            self.assertEqual(failed["maximum_normalized_L1"], 1e-7)

            manifest["waves"]["travelling"].pop()
            partial = measure(root, manifest)
            self.assertFalse(partial["complete"])
            self.assertFalse(partial["passed"])
            self.assertLess(partial["waves"]["travelling"]["last_time"], END)

    @patch("review_b01_period.deforming_pair", side_effect=measured_pair)
    def test_rejects_resealed_report_that_substitutes_a_parent_or_handoff(self, _compare):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = campaign(root, windows=2)
            entries = manifest["waves"]["standing"][1]
            path = entries[1]["path"]
            original = json.loads((root / path).read_bytes())
            for field in ("parent_review_sha256", "initial_snapshot_sha256", "parent_sha256", "initial_gas"):
                with self.subTest(field=field):
                    entries[1] = store(root, path, dict(original, **{field: None}))
                    with self.assertRaisesRegex(ValueError, "pinned parent review and identical handoff"):
                        measure(root, manifest)

    @patch("review_b01_period.deforming_pair", side_effect=measured_pair)
    def test_rejects_changed_report_bytes_or_reused_workflow(self, _compare):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = campaign(root, windows=1)
            entries = manifest["waves"]["travelling"][0]
            path = entries[2]["path"]
            report = json.loads((root / path).read_bytes())
            report["workflow"] = json.loads((root / entries[0]["path"]).read_bytes())["workflow"]
            modified = store(root, path, report)
            with self.assertRaisesRegex(ValueError, "independent window review bytes"):
                measure(root, manifest)
            entries[2] = modified
            with self.assertRaisesRegex(ValueError, "distinct native windows and independent reviews"):
                measure(root, manifest)
