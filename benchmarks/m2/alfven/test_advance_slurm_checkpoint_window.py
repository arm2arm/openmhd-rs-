from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from advance_slurm_checkpoint_window import LIMIT, closed_parent, file_pin, write
from oblique_wave import END
from review_checkpoint_window import SCHEMA


class ContinuationParentTests(unittest.TestCase):
    def test_completed_window_is_validated_as_parent_of_the_successor(self):
        case = dict(wave="travelling", window=4, event_level=10, binary="a" * 64, n=8,
                    mesh="regular", motion="deforming", cap_count=128, catalog_sha256="b" * 64, threads=4)
        endpoint = END / 32
        ticks = 1 << 20
        levels = [8, 9, 10]
        intervals = [258, 514, 1026]
        runs = [dict(level=level, intervals=count) for level, count in zip(levels, intervals)]
        origins = [dict(workflow=f"slurm/{job}") for job in (582, 612, 613)]
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            finest = root / "10"
            checkpoint_file = finest / "output/checkpoint.bin"
            checkpoint_file.parent.mkdir(parents=True)
            checkpoint_file.write_bytes(b"persisted checkpoint")
            checkpoint = dict(file_pin(checkpoint_file), window=4, level=10, time=endpoint)
            prior = dict(schema=SCHEMA, passed=True, case=case, checkpoint=checkpoint,
                         clock=dict(end=endpoint, ticks=ticks), final=dict(time=endpoint),
                         initial_gas=[1., 0., 0., 0., 1.])
            for i, label in enumerate(("8-9", "9-10")):
                write(root / f"{label}-comparison.json",
                      dict(schema="m2c-oblique-wave-refinement-pair-v1", levels=levels[i:i + 2],
                           intervals=intervals[i:i + 2], last_tick=ticks,
                           inputs=dict(coarse=origins[i], fine=origins[i + 1]),
                           threshold=str(LIMIT), passed=True, final_state=dict(within_pair_tolerance=True),
                           exchanges=dict(within_pair_tolerance=True)))
            with (patch("advance_slurm_checkpoint_window.reviewed_window",
                        side_effect=[(None, None, prior, origin) for origin in origins] * 2),
                  patch("advance_slurm_checkpoint_window.read_checkpoint", return_value=dict(checkpoint)) as load):
                plan = dict(comparison_jobs=["614", "615"])
                parent = closed_parent(root, root, plan, runs, finest, case)
                load.assert_called_once_with(checkpoint_file.read_bytes(), case)
                self.assertEqual((parent["window"], parent["next_window"]), (4, 5))
                self.assertEqual(parent["checkpoint"], file_pin(checkpoint_file))

                load.return_value["window"] = 3
                with self.assertRaisesRegex(ValueError, "same previously reviewed checkpoint at the required parent level"):
                    closed_parent(root, root, plan, runs, finest, case)
