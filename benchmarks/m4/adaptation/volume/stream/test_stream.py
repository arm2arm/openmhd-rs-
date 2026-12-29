"""Small synthetic packet controls for the streamed assignment comparison."""

from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from inspect_stream import parse, review


def trace(scenario, n, method):
    """Each owner visits 128 unwrapped nodes and retains 16 entries."""
    lines = [f"STREAM_V1 {scenario} {n} {method} 4096"]
    static = scenario == "product"
    counts = [n**3] if static else ([65, 64, 65, 64] if scenario == "mixed" else [64] * 4)
    for i, count in enumerate(counts, 1):
        nodes, entries = 128 * count, 16 * count
        work = (f"1 {nodes} {entries} 0" if method == "cached"
                else f"{(count + 31) // 32} 4096 512 128")
        for stage in range(1 if static else 2):
            seconds = 0.125 if method == "cached" else 0.5
            lines.append(f"FORCE {count} {count if static else 64} {nodes} {entries} {work} "
                         f"1e-10 {seconds} {2*i + stage:064x}")
        if not static:
            lines.append(f"STEP {i} {i / 1048576} {count} 0.9 1e-11 0 1e-10 {i:064x}")
    lines.append("END 1000" if method == "cached" else "END 1200")
    return ("\n".join(lines) + "\n").encode("ascii")


def archive(folder, transform=None):
    binary = "b" * 64
    runs = {"unit-control": {}}
    for scenario, sizes in (("fixed", [8]), ("mixed", [4, 8, 16]), ("product", [8, 16, 32])):
        for n in sizes:
            for method in ("cached", "stream"):
                key = f"{scenario}-{n}-{method}"
                body = trace(scenario, n, method)
                if transform and key == "mixed-8-stream":
                    body = transform(body)
                (folder / (key + ".txt")).write_bytes(body)
                args = ["timeout", "900", "./solver", "stream-volume", scenario, str(n), method, "4"]
                runs[key] = dict(args=args, cpu=4, threads=4, memory="6Gi", inputs={"solver": binary},
                                 return_code=0, archived_sha256=sha256(body).hexdigest(),
                                 output_sha256=sha256(body + b"\n").hexdigest(), trailing_lfs_removed=1)
    receipt = dict(revision="a" * 40, binaries={"adaptive-gravity": binary}, runs=runs)
    (folder / "provenance.json").write_text(json.dumps(receipt))
    return receipt


class Stream(unittest.TestCase):
    def test_matrix(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive(Path(tmp))
            result = review(Path(tmp))
        self.assertEqual((len(result["pairs"]), result["matched_forces"], result["matched_steps"]), (7, 35, 16))
        self.assertEqual(result["worst_net"], 1e-10)
        pair = result["pairs"]["mixed-8"]
        self.assertEqual(pair["peak_cached_over_stream"]["peak_nodes"], 65 / 32)
        self.assertEqual(pair["stream_over_cached"], {"seconds": 4, "peak_rss_kib": 1.2})
        self.assertEqual(pair["stream"]["seconds"], 4)
        self.assertEqual(result["pairs"]["product-32"]["max_entries"], 16 * 32**3)

    def test_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            data = archive(folder)
            job = data["runs"]["mixed-4-cached"]
            for field, value in (("threads", 3), ("memory", "3Gi"), ("inputs", {"solver": "f" * 64}),
                                 ("args", []), ("return_code", 124), ("output_sha256", "0" * 64),
                                 ("archived_sha256", "0" * 64)):
                with self.subTest(field=field):
                    previous, job[field] = job[field], value
                    (folder / "provenance.json").write_text(json.dumps(data))
                    with self.assertRaises(ValueError):
                        review(folder)
                    job[field] = previous
            del data["runs"]["product-32-stream"]
            (folder / "provenance.json").write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                review(folder)

    def test_batch_bounds(self):
        for method, before, after in (
            ("cached", b"1 8320 1040 0", b"1 8320 1040 128"),
            ("stream", b"3 4096 512 128", b"3 4097 512 128"),
            ("stream", b"3 4096 512 128", b"2 4096 512 128"),
            ("stream", b"3 4096 512 128", b"3 4096 512 4097"),
            ("stream", b"3 4096 512 128", b"3 4096 300 128"),
            ("stream", b"1e-10 0.5", b"2e-10 0.5"),
            ("stream", b"1e-10 0.5", b"1e-10 nan"),
            ("stream", b"0.9 1e-11 0 1e-10", b"0 1e-11 0 1e-10"),
            ("stream", b"0.9 1e-11 0 1e-10", b"0.9 1e-11 0 2e-10"),
            ("stream", b"FORCE 65 64", b"FORCE 64 64"),
            ("stream", b"STEP 1 ", b"STEP 2 "),
            ("stream", b"END 1200\n", b""),
        ):
            with self.subTest(after=after), self.assertRaises(ValueError):
                parse(trace("mixed", 8, method).replace(before, after, 1), "mixed", 8, method)

    def test_force_and_step_identity(self):
        # Re-seal each altered but individually valid log, forcing the paired check.
        with tempfile.TemporaryDirectory() as tmp:
            for before, after in ((b"0002\n", b"000e\n"), (b"0001\n", b"000f\n"),
                                  (b"1e-10 0.5", b"1e-11 0.5"), (b"0.9 1e-11", b"0.8 1e-11"),
                                  (b"8320 1040", b"8319 1039")):
                with self.subTest(before=before):
                    archive(Path(tmp), lambda data: data.replace(before, after, 1))
                    with self.assertRaisesRegex(ValueError, "different force|different step"):
                        review(Path(tmp))


if __name__ == "__main__":
    unittest.main()
