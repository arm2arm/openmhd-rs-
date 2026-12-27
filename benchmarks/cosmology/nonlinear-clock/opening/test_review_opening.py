"""Small standard-library controls for the matched opening review."""
import csv
import io
import unittest

import review_opening as audit


def records():
    a, sha = audit.EPOCHS["initial"]
    rows = []
    for order, angle in audit.LADDER:
        # The tightest angle opens every node. The two orders share geometry.
        active = angle > .15
        groups = 2 if active else 0
        error = angle / (10 if order == "Quadrupole" else 1) if active else 0.
        energy = -100*(1+error)
        rows.append(dict(epoch="initial", a=a, sha256=sha, particles=audit.N, pm_side=512,
                         census_pairs=1000, direct_net=1e-16, order=order, theta=angle, nodes=20,
                         accepted_groups=groups, exact_pairs=1000-50*groups, covered_pairs=1000,
                         short_l2_open=error, total_l2_open=error/2, total_l2_direct=error/2 + 1e-14,
                         short_net=1e-15, total_net=1e-15, short_energy=energy,
                         energy_error_open=abs(energy/(-100.)-1), energy_closure=1e-15,
                         short_seconds=.1, passed="true"))
    return rows


def encode(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, audit.COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


class OpeningReview(unittest.TestCase):
    def test_active_and_exact_rows(self):
        result = audit.summarize(audit.parse(encode(records()), "initial"))
        self.assertEqual(result["rows"][1]["grouped_pairs"], 100)
        self.assertEqual(result["rows"][1]["grouped_fraction"], .1)
        for series in result["by_order"].values():
            self.assertEqual(series["exact_only"], [.15])
            self.assertTrue(series["trends"]["total_l2_open"]["strictly_decreasing_active"])
        comparisons = result["order_comparison"]
        self.assertAlmostEqual(comparisons[0]["quadrupole_over_monopole"]["short_l2_open"], .1)
        self.assertIsNone(comparisons[-1]["quadrupole_over_monopole"]["short_l2_open"])
        rows = records()
        for row in rows:
            row.update(rows[0], order=row["order"], theta=row["theta"])
        series = audit.summarize(audit.parse(encode(rows), "initial"))["by_order"]["Monopole"]
        self.assertEqual(series["active_angles"], [])
        self.assertIsNone(series["trends"]["short_l2_open"]["strictly_decreasing_active"])

    def test_ties_and_reversals(self):
        rows = records()
        rows[2]["short_l2_open"] = rows[1]["short_l2_open"]
        rows[3]["short_l2_open"] = 1.
        report = audit.summarize(audit.parse(encode(rows), "initial"))
        trend = report["by_order"]["Monopole"]["trends"]["short_l2_open"]
        self.assertEqual(trend["successive_changes"], ["tie", "increase", "decrease"])
        self.assertFalse(trend["strictly_decreasing_active"])

    def test_invalid_measurements(self):
        for i, field, value in [
            (0, "total_l2_direct", 1e-11), (1, "energy_closure", 1e-11),
            (2, "short_net", 1e-11), (2, "total_net", 1e-11), (1, "exact_pairs", 1000),
            (3, "accepted_groups", 0), (1, "covered_pairs", 999), (8, "short_l2_open", 1e-12),
            (1, "energy_error_open", 0.), (3, "short_energy", float("nan")),
            (4, "passed", "false"), (3, "theta", .15), (5, "order", "Monopole"),
            (3, "sha256", "0"*64), (6, "a", 1.), (1, "short_seconds", -1.),
        ]:
            rows = records()
            rows[i][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                audit.parse(encode(rows), "initial")
        with self.assertRaises(ValueError):
            audit.parse(encode(records()[:-1]), "initial")

    def test_receipt_binding(self):
        raw = encode(records())
        key = "initial"
        job = dict(args=["timeout", "1800", "./solver", "--threads", "8", key, "initial.csv"],
                   inputs={"solver": audit.BINARIES["matched-opening"], "initial.csv": audit.EPOCHS[key][1]},
                   return_code=0, cpu=8, threads=8, memory="20Gi",
                   image_sha256=audit.IMAGE, output_sha256=audit.sha(raw), archived_sha256=audit.sha(raw),
                   trailing_lfs_removed=0)
        job["command_sha256"] = audit.command_digest(job["args"], job["inputs"], 8)
        audit.receipt(key, job, raw)
        for field, value in [
            ("inputs", dict(job["inputs"], solver="0"*64)),
            ("inputs", dict(job["inputs"], **{"initial.csv": audit.EPOCHS["epoch1"][1]})),
            ("args", job["args"][2:]), ("threads", 1), ("return_code", 1),
            ("command_sha256", "0"*64), ("output_sha256", "1"*64), ("archived_sha256", "2"*64),
            ("trailing_lfs_removed", 1),
        ]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                audit.receipt(key, dict(job, **{field: value}), raw)

        # Independently pinned execution script from the release-harness job.
        key = "registered_arguments"
        raw = (b"\nrunning 1 test\ntest tests::registered_arguments ... ok\n\n"
               b"test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 3 filtered out; finished in 0.00s\n")
        job = dict(args=["./solver", "tests::" + key, "--exact", "--nocapture"],
                   inputs={"solver": audit.BINARIES["matched-opening-tests"]},
                   command_sha256="b04273cc5a2cb4148a39346fc64a64c5dabf0672123674158572ff945f640153",
                   return_code=0, cpu=4, threads=1, memory="6Gi", image_sha256=audit.IMAGE,
                   output_sha256=audit.sha(raw+b"\n"), archived_sha256=audit.sha(raw), trailing_lfs_removed=1)
        audit.receipt(key, job, raw)
        with self.assertRaises(ValueError):
            audit.receipt(key, dict(job, trailing_lfs_removed=0), raw)


if __name__ == "__main__":
    unittest.main()
