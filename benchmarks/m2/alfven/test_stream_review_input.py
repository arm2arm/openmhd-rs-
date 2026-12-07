"""Exercise the streaming Alfvén-wave review package on frozen input words."""

from hashlib import sha256
import io
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest

from stream_review_input import pack_review_inputs


def pin(data):
    return {"bytes":len(data), "sha256":sha256(data).hexdigest()}


class StreamReviewInputTests(unittest.TestCase):
    def test_round_trip_preserves_every_original_byte_in_the_split_archive(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            bodies = {"coarse/native.gz": bytes(range(256))*257, "fine/clock.json": b"clock\n"}
            inputs = {}
            for name, body in bodies.items():
                source = root / Path(name).name
                source.write_bytes(body)
                inputs[name] = (source, pin(body))
            parts, result = pack_review_inputs(root/"parts", inputs, part_bytes=257)
            index = result["original.tar.gz"]
            rows = index["parts"]
            self.assertGreater(len(rows), 2)
            self.assertTrue(all(size == 257 for _, size, _ in rows[:-1]))
            joined = b"".join(parts.values())
            self.assertEqual(pin(joined), {"bytes":index["bytes"], "sha256":index["sha256"]})
            with tarfile.open(fileobj=io.BytesIO(joined), mode="r:gz") as archive:
                self.assertEqual({name:archive.extractfile(name).read() for name in archive.getnames()}, bodies)
            _, replay = pack_review_inputs(root/"replay", dict(reversed(list(inputs.items()))), part_bytes=257)
            self.assertEqual(result, replay)

    def test_rejects_a_changed_original_file_or_transfer_part(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root/"trace"
            source.write_bytes(b"abc")
            with self.assertRaisesRegex(ValueError, "original review file identity"):
                pack_review_inputs(root/"bad-original", {"trace":(source,pin(b"abd"))}, part_bytes=257)
            parts, _ = pack_review_inputs(root/"parts", {"trace":(source,pin(b"abc"))}, part_bytes=257)
            name = next(iter(parts))
            (root/"parts"/name).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "review part identity"):
                parts[name]
