"""Negative controls for the original checkpoint-free start and strict W2–9 links."""
import gzip
from io import BytesIO
import json
import unittest

from archive import DEFAULT, reduce_rows, reduce_start
from early import STRICT
from initial_review import opening
from prefix import measure
from initial import RECORDER, arguments, check_replay, links
from replay import BINARY, SOURCE, sha
from test_replay import envelope, seal


class StrictWaves(unittest.TestCase):
    def test_origin_and_initial_old_scalar(self):
        case = dict(window=1, parent=None)
        self.assertEqual(opening(DEFAULT, case, "standing-0"), (0.0, (0.0, 0.0, 0.0, 0, 0, 0)))
        sample = DEFAULT/"current"/"standing-1.json.gz"
        rows = json.loads(gzip.decompress(sample.read_bytes()))["intervals"]
        self.assertEqual(len(rows), 256)
        with self.assertRaises(ValueError):
            reduce_start(rows, 256)
        rows[0]["phi_span"] = 0.0
        self.assertEqual(reduce_start(rows, 256)["intervals"], 256)
        with self.assertRaises(ValueError):
            reduce_rows(rows, 256)
        rows[1]["phi_span"] = 0.0
        with self.assertRaises(ValueError):
            reduce_start(rows, 256)

    def test_w10_after_chart_change(self):
        folder = DEFAULT.parent/"b01-early-w10-20261215"
        result = measure(folder/"scalar", folder/"origins", 10)
        self.assertEqual(result, json.loads((folder/"decision.json").read_bytes()))
        self.assertEqual(result["scalar"]["intervals"], 1544)
        self.assertEqual(result["origins"]["endpoints"], 6)
        self.assertFalse(result["joins_w36"] or result["full_period"])

    def test_signed_window_sum_is_per_owner_and_keeps_cancellation(self):
        from initial_integral import totals

        rows = [dict(full=[1.e16, 1., -1.e16], omit_divergence=[1.], omit_damping=[1.]),
                dict(full=[1., -1.], omit_divergence=[2.e-12], omit_damping=[1.e-14]*256)]
        result = totals([1., 0.], rows)
        self.assertEqual(result["maxima"]["full"], 0.)
        self.assertTrue(all(result["distinguishes"].values()))
        rows[1]["omit_damping"] = [1.e-12, -1.e-12]
        self.assertFalse(totals([1., 0.], rows)["distinguishes"]["omit_damping"])
        with self.assertRaises(ValueError):
            totals([1.], rows)
        with self.assertRaises(ValueError):
            totals([float("nan"), 0.], rows)

    def test_preserve_insensitive_start(self):
        from chain import require_sensitive

        for missing in ("omit_divergence", "omit_damping"):
            flags = {"omit_divergence": True, "omit_damping": True}
            require_sensitive(dict(distinguishes=flags))
            flags[missing] = False
            with self.assertRaisesRegex(ValueError, "insensitive"):
                require_sensitive(dict(distinguishes=flags))

    def test_retained_local_failure_cannot_release_the_next_window(self):
        from initial_archive import ROOT, measure as review_failure
        from initial_review import verify_frame
        from early import manifest

        data = review_failure(ROOT)
        self.assertEqual(data, json.loads((ROOT/"verification.json").read_bytes()))
        self.assertFalse(data["passed"])
        self.assertEqual(data["intervals"], 1536)
        self.assertFalse(any(row["complete"] for row in data["signed_attempts"].values()))
        cases, frames = manifest()
        for label in frames:
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "insensitive"):
                verify_frame(ROOT, label, 1, cases[1][label], frames[label], None)

    def test_registered_mode(self):
        for n in range(1, 10):
            case = dict(window=n, parent=None if n == 1 else "a"*64)
            args = arguments(case, "travelling-2")
            self.assertEqual(args[0].split("-")[-1], "checkpoint" if n == 1 else "resume")
            self.assertEqual("parent.bin" in args, n != 1)
            self.assertEqual(args[-1], "checkpoint.bin")
        for n, parent in ((0, None), (1, "b"*64), (2, None), (10, "a"*64), (True, None)):
            with self.assertRaises(ValueError):
                arguments(dict(window=n, parent=parent), "standing-0")

    def test_only_the_terminal_link_changes_at_startup(self):
        def raw(digest, parent="-"):
            return f"EVENT_WINDOW_BEGIN 1 {parent}\nCELL 1\nEVENT_CHECKPOINT 1 82500 {digest}\n".encode()

        old, new = "a"*64, "b"*64
        case = dict(window=1, parent=None, checkpoint=old)
        self.assertEqual(links(BytesIO(raw(new)), case, None, new), (sha(raw(new)), sha(raw(old))))
        for data in (raw(old), raw(new, "0"*64), raw(new)+raw(new), raw(new).split(b"\n", 1)[1]):
            with self.assertRaises(ValueError):
                links(BytesIO(data), case, None, new)
        with self.assertRaises(ValueError):
            links(BytesIO(raw(new)), case, "0"*64, new)

    def test_incoming_strict_link(self):
        begin, end, parent, target = (c*64 for c in "abcd")
        case = dict(window=9, parent=begin, checkpoint=end)
        data = f"EVENT_WINDOW_BEGIN 9 {parent}\nEVENT_CHECKPOINT 9 82500 {target}\n".encode()
        expected = f"EVENT_WINDOW_BEGIN 9 {begin}\nEVENT_CHECKPOINT 9 82500 {end}\n".encode()
        self.assertEqual(links(BytesIO(data), case, parent, target), (sha(data), sha(expected)))
        for candidate in (begin, None):
            with self.assertRaises(ValueError):
                links(BytesIO(data), case, candidate, target)

    def test_resealed_payload_and_wrong_build(self):
        old = envelope(*map(bytes.fromhex, STRICT))
        recorded = envelope(*map(bytes.fromhex, RECORDER))
        rounded = envelope(*map(bytes.fromhex, (SOURCE, BINARY)))
        self.assertEqual(check_replay(old, sha(old), recorded), sha(recorded))
        for index in (32, 55, 136, 310, 82001, 82467):
            changed = bytearray(recorded[:-32])
            changed[index] ^= 1
            with self.assertRaises(ValueError):
                check_replay(old, sha(old), seal(bytes(changed)))
        for a, b in ((old, rounded), (rounded, recorded), (recorded, old)):
            with self.assertRaises(ValueError):
                check_replay(a, sha(a), b)


if __name__ == "__main__":
    unittest.main()
