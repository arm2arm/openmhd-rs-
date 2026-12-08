import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import NAMESPACE_URL, uuid5

from evolution_inputs import (RESOLVED_FACE_CHECKPOINT_MODE, RESOLVED_LIMITERS_CHECKPOINT_MODE,
                              RESOLVED_WINDOW_MODES, ROUNDED_CHART, ROUNDED_CHART_FIRST_WINDOW,
                              ROUNDED_CHART_MIGRATION, sha)
from oblique_wave import END
from review_b01_period import CAP, LIMITERS_MANIFEST, LIMITERS_SCHEMA, MANIFEST, ROUNDED_MANIFEST, ROUNDED_SCHEMA, WAVES, measure


def store(root, path, report):
    raw = json.dumps(report, sort_keys=True).encode()
    (root / path).write_bytes(raw)
    return dict(path=path, bytes=len(raw), sha256=sha(raw))


def campaign(root, windows=None, *, slurm=False, profile=MANIFEST):
    manifest = dict(schema=profile, waves={})
    first_mode = (RESOLVED_LIMITERS_CHECKPOINT_MODE if profile in (LIMITERS_MANIFEST, ROUNDED_MANIFEST)
                  else RESOLVED_FACE_CHECKPOINT_MODE)
    for wave_index, wave in enumerate(WAVES):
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
                mode = first_mode if parent is None else RESOLVED_WINDOW_MODES[first_mode]
                digest = None if parent is None else parent["state"]
                case = dict(wave=wave, mesh="regular", motion="deforming", n=8, threads=4,
                            cap_count=CAP, event_level=8, window=index, boost=boost, args=[mode],
                            source="1" * 40, binary="2" * 64, catalog_sha256="3" * 64, parent_sha256=digest)
                migration = None
                if profile == ROUNDED_MANIFEST and index >= ROUNDED_CHART_FIRST_WINDOW:
                    case.update(periodic_chart=ROUNDED_CHART, source="4" * 40, binary="5" * 64)
                    if index == ROUNDED_CHART_FIRST_WINDOW:
                        digest = sha((name + "-migrated-parent").encode())
                        case["parent_sha256"] = digest
                        migration = dict(schema=ROUNDED_CHART_MIGRATION, original_checkpoint_sha256=parent["state"],
                                         checkpoint_sha256=digest, original_source="1" * 40, original_binary="2" * 64,
                                         source=case["source"], binary=case["binary"])
                state = sha((name + "-checkpoint").encode())
                snapshot = sha((name + "-snapshot").encode())
                workflow = (f"slurm/{1 + 1000 * wave_index + 3 * index + boost}"
                            if slurm else str(uuid5(NAMESPACE_URL, name)))
                report = dict(
                    schema="m2c-oblique-metric-checkpoint-review-v1", passed=True, case=case,
                    workflow=workflow, raw_sha256=sha((name + "-raw").encode()),
                    parent_sha256=digest, initial_gas=totals, snapshot_sha256=snapshot,
                    initial=dict(time=start), final=dict(time=stop), intervals=256, ledgers=[None] * 256,
                    compulsory_face_samples=3036 if parent is None else 0,
                    clock=dict(start=start, end=stop, duration=duration, counts={"8": 256}),
                    checkpoint=dict(window=index, level=8, time=stop, bytes=82496, sha256=state),
                )
                if parent is not None:
                    report.update(parent_review_sha256=parent["review"],
                                  initial_snapshot_sha256=parent["snapshot"])
                if migration is not None:
                    report["parent_migration"] = migration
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
    def test_rounded_period_binds_the_original_handoff_and_the_new_executable(self, _compare):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = campaign(root, windows=ROUNDED_CHART_FIRST_WINDOW+1, slurm=True, profile=ROUNDED_MANIFEST)
            partial = measure(root, manifest)
            self.assertEqual(partial["schema"], ROUNDED_SCHEMA)
            self.assertEqual(partial["binary"], "2" * 64)
            self.assertEqual(partial["rounded_chart_family"]["binary"], "5" * 64)
            self.assertFalse(partial["complete"])
            with self.assertRaisesRegex(ValueError, "selected period chart"):
                measure(root, dict(manifest, schema=LIMITERS_MANIFEST))

            entries = manifest["waves"]["travelling"][ROUNDED_CHART_FIRST_WINDOW-1]
            path = entries[2]["path"]
            original = json.loads((root / path).read_bytes())
            wrong = dict(original["parent_migration"], original_checkpoint_sha256="0" * 64)
            entries[2] = store(root, path, dict(original, parent_migration=wrong))
            with self.assertRaisesRegex(ValueError, "same previous checkpoint"):
                measure(root, manifest)
            entries[2] = store(root, path, original)

            entries = manifest["waves"]["travelling"][ROUNDED_CHART_FIRST_WINDOW]
            path = entries[1]["path"]
            original = json.loads((root / path).read_bytes())
            entries[1] = store(root, path, dict(original, case=dict(original["case"], binary="6" * 64)))
            with self.assertRaisesRegex(ValueError, "one executable and source per chart"):
                measure(root, manifest)

    @patch("review_b01_period.deforming_pair", side_effect=measured_pair)
    def test_limiters_period_keeps_its_own_checkpoint_chain(self, _compare):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = campaign(root, windows=2, slurm=True, profile=LIMITERS_MANIFEST)
            result = measure(root, manifest)
            self.assertEqual(result["schema"], LIMITERS_SCHEMA)
            self.assertEqual(result["native_windows"], 12)
            self.assertFalse(result["passed"])
            with self.assertRaisesRegex(ValueError, "registered resolved-face wave"):
                measure(root, dict(manifest, schema=MANIFEST))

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
    def test_slurm_windows_keep_native_identity_and_pinned_handoffs(self, _compare):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = campaign(root, windows=2, slurm=True)
            partial = measure(root, manifest)
            self.assertFalse(partial["complete"])
            self.assertEqual(partial["native_windows"], 12)
            frames = partial["waves"]["standing"]["windows"][1]["frames"]
            self.assertEqual([frame["workflow"] for frame in frames], ["slurm/7", "slurm/8", "slurm/9"])
            entry = manifest["waves"]["standing"][1][1]
            report = json.loads((root / entry["path"]).read_bytes())
            report["workflow"] = "slurm/4"
            manifest["waves"]["standing"][1][1] = store(root, entry["path"], report)
            with self.assertRaisesRegex(ValueError, "distinct native windows and independent reviews"):
                measure(root, manifest)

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
