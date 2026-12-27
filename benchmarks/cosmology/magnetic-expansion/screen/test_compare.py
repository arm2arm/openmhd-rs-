"""Synthetic controls for the crossed screen-scale measurement."""
from hashlib import sha256
import unittest

import compare


def probe(key="strip_32", prefix=True):
    """The unscreened eigenvalue equals the narrow added diagonal at N=32."""
    n, side = compare.CASES[key]
    tag = f"test {compare.PREFIX}{key} ... "
    lines = ["running 1 test", (tag if prefix else "") + f"STRIP {n} {side} 1 64 0 0 -0.75 0.25"]
    original = dict(raw=-0.75, target=0.25)
    for source in ([side] if n == 16 else [side, 12-side]):
        scale = (1/(n*source*source))**(2/3)
        fraction = (1+1/(64*scale))**-2
        bias = original["target"] - fraction
        if source == side:
            original["corrected"] = bias
        lines.append(f"SCREEN {n} {side} {source} {scale} {fraction} {fraction} {bias} 0")
    lines += ["ok" if prefix else tag+"ok",
              "test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 2 filtered out; finished in 0.01s"]
    return ("\n".join(lines)+"\n").encode(), original


class Screen(unittest.TestCase):
    def test_crossed_bias_paths(self):
        # A non-additive contrast with signed contributions that oppose each other.
        x = compare.decompose(-7, 1, -9, 3)
        self.assertEqual(x["scale_first"], dict(scale=8, geometry=2))
        self.assertEqual(x["geometry_first"], dict(scale=12, geometry=-2))
        self.assertEqual(x["interaction"], 4)
        self.assertEqual(x["symmetric"], dict(scale=10, geometry=0))
        self.assertEqual(x["closure"], 0)
        x = compare.decompose(4, 1, 5, 2)
        self.assertEqual(x["signed_share"], dict(scale=1.5, geometry=-0.5))
        x = compare.decompose(1, 0, 3, 1)
        self.assertEqual(x["signed_share"], dict(scale=None, geometry=None))

    def test_screen_prediction(self):
        for key in compare.CASES:
            for prefix in (True, False):
                data = compare.strip(key, *probe(key, prefix))
                self.assertEqual(set(data["by_source_side"]), {"4"} if key == "strip_16" else {"4", "8"})
                for r in data["by_source_side"].values():
                    self.assertAlmostEqual(r["theory"], r["measured"])
                if data["n"] == 32:
                    self.assertAlmostEqual(data["by_source_side"]["4"]["measured"], 0.25)
                    self.assertLess(data["by_source_side"]["8"]["measured"], 0.25)

    def test_invalid_records(self):
        body, reference = probe()
        lines = body.splitlines(keepends=True)
        for line, column, value in [(1, -8, b"16"), (1, -6, b"-1"), (1, -5, b"0"),
                                    (1, -4, b"2e-9"), (1, -3, b"1e-8"), (1, -2, b"nan"),
                                    (1, -2, b"0.25"), (2, 3, b"8"), (3, 3, b"4"),
                                    (3, 4, b"1"), (2, 5, b"0"), (3, 6, b"0"),
                                    (3, 7, b"0"), (3, 8, b"1e-8"), (2, 8, b"inf")]:
            altered = lines.copy()
            tokens = altered[line].split()
            tokens[column] = value
            altered[line] = b" ".join(tokens) + b"\n"
            with self.subTest(line=line, column=column, value=value), self.assertRaises(ValueError):
                compare.strip("strip_32", b"".join(altered), reference)
        for log in (body.replace(lines[2], b""), body.replace(lines[3], 2*lines[3]),
                    body.replace(b"strip_32", b"strip_16"), body.replace(b"ok. 1", b"ok. 0")):
            with self.assertRaises(ValueError):
                compare.strip("strip_32", log, reference)
        for key in reference:
            with self.assertRaises(ValueError):
                compare.strip("strip_32", body, {**reference, key: reference[key]+2e-11})

    def test_archive_identity(self):
        body, _ = probe()
        name = compare.PREFIX + "strip_32"
        solver = "a"*64
        job = dict(args=["./solver", name, "--exact", "--nocapture"],
                   inputs={"solver": solver}, return_code=0, threads=1, cpu=1, memory="2Gi",
                   trailing_lfs_removed=1, archived_sha256=sha256(body).hexdigest(),
                   output_sha256=sha256(body+b"\n").hexdigest())
        compare.receipt(job, solver, name, body)
        for key, value in [("args", job["args"][:-1]), ("return_code", 1), ("cpu", 2),
                           ("threads", 2), ("memory", "1Gi"), ("inputs", {"solver": "b"*64}),
                           ("trailing_lfs_removed", 0), ("archived_sha256", "0"*64),
                           ("output_sha256", "0"*64)]:
            with self.subTest(field=key), self.assertRaises(ValueError):
                compare.receipt({**job, key: value}, solver, name, body)


if __name__ == "__main__":
    unittest.main()
