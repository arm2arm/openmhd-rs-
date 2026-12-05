import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evolution_inputs import sha
from review_checkpoint_capture import PART_BYTES, main, main_group, split_pair_records


def write(path, body):
    if isinstance(body, dict):
        body = json.dumps(body).encode()
    path.write_bytes(body)
    return dict(bytes=len(body), sha256=sha(body))


class CheckpointCaptureReviewTests(unittest.TestCase):
    def test_group_rejects_mismatched_review_allocations_before_creating_records(self):
        with TemporaryDirectory() as directory:
            roots = [Path(directory) / level for level in ("coarse", "fine")]
            for root, workers in zip(roots, (4, 8)):
                root.mkdir()
                write(root / "review-plan.json", dict(workers=workers, readers={}))
            self.assertEqual(main_group(roots), 1)
            for root in roots:
                report = json.loads((root / "review.json").read_bytes())
                self.assertIs(report["passed"], False)
                self.assertEqual(report["error"], "same pinned reviewer and review allocation")
                self.assertEqual(json.loads((root / "pair-parts.json").read_bytes()),
                                 dict(pair_records=None, parts=[]))
                self.assertFalse((root / "pair-records.gz").exists())

    def test_exact_compact_parts_preserve_record_inventory(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            body = b"a" * PART_BYTES + b"b" * PART_BYTES + b"c"
            pin = write(root / "pair-records.gz", body)
            result = split_pair_records(root / "pair-records.gz", pin)
            self.assertEqual(result["pair_records"], pin)
            self.assertEqual([row[1] for row in result["parts"]], [PART_BYTES, PART_BYTES, 1])
            self.assertEqual(result["parts"][-1], ["pair-records.part00002", 1, sha(b"c")])
            self.assertEqual(b"".join((root / name).read_bytes() for name, _, _ in result["parts"]), body)

    def test_changed_parent_leaves_failed_review_and_no_complete_parts(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            parent = write(root / "parent.bin", b"parent")
            checkpoint = write(root / "checkpoint.bin", b"checkpoint")
            case = dict(window=4, event_level=8, parent_sha256=parent["sha256"])
            arguments = dict(
                case=write(root / "case.json", case),
                readers={"review.py": write(root / "review.py", b"# independent review")},
                parent=dict(checkpoint=parent, review=write(root / "parent-review.json", {"passed": True})),
                catalog=write(root / "catalog.txt", b"registered"),
                workers=4,
            )
            write(root / "review-plan.json", arguments)
            write(root / "result.json", dict(case=case, returncode=0, timed_out=False, stdout_sha256="trace"))
            write(root / "checkpoint.json", dict(complete=True, schema="m2c-oblique-checkpoint-capture-v1",
                                                 stdout_sha256="trace", checkpoint=checkpoint, **case))
            write(root / "parent.bin", b"edited")
            main(root)
            result = json.loads((root / "review.json").read_bytes())
            self.assertIs(result["passed"], False)
            self.assertEqual(result["error"], "different staged bytes for parent.bin")
            self.assertEqual(json.loads((root / "pair-parts.json").read_bytes()), dict(pair_records=None, parts=[]))
            self.assertFalse((root / "pair-records.gz").exists())
