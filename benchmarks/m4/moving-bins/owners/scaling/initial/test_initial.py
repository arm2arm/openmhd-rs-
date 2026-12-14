"""Audit REANA receipts and check the analytic wave in physical and Fourier space."""
import hashlib
import json
import math
from pathlib import Path
import unittest

from check_initial import LIMIT, SIDES, expected_rms, review

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
DATA = ROOT / "tests/reference/m3_moving_owners/628eb9b642"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sampled_rms(n):
    # On a cubic grid all n phase classes have n² representatives.
    # Integrate each coordinate by averaging its complex exponential
    # between cell walls, then difference the real magnetic components.
    k = (1, 2, 3)
    s = math.prod(n*math.sin(math.pi*i/n)/(math.pi*i) for i in k)
    field = []
    for j in range(n):
        theta = math.tau*(j+3)/n
        a = 0.1*s*math.sin(theta)/math.sqrt(5)
        b = 0.1*s*math.cos(theta)/math.sqrt(70)
        field.append((2*a+3*b, -a+6*b, -5*b))
    divergence = [n/2*math.fsum(field[(j+m)%n][i] - field[(j-m)%n][i]
                                for i, m in enumerate(k)) for j in range(n)]
    return math.sqrt(math.fsum(d*d for d in divergence)/n)


class InitialFieldChecks(unittest.TestCase):
    def test_symbol_against_sampled_grid(self):
        for n in SIDES:
            self.assertAlmostEqual(sampled_rms(n), expected_rms(n), delta=LIMIT)

    def test_frozen_records(self):
        info = json.loads((DATA/"checks.json").read_bytes())
        self.assertEqual(info["source"], "628eb9b642565abc2589d3b66a99721bca206c59")
        self.assertEqual(info["checker"], sha(HERE/"check_initial.py"))
        self.assertEqual(set(info["runs"]), set(map(str, SIDES)))
        seen = {info["build"]["uuid"]}
        for n in SIDES:
            receipt = info["runs"][str(n)]
            self.assertNotIn(receipt["uuid"], seen)
            seen.add(receipt["uuid"])
            log, summary = DATA/f"n{n}.txt", DATA/f"n{n}.json"
            for name, path in (("trace.txt", log), ("summary.json", summary)):
                pin = receipt["outputs"][name]
                self.assertEqual(sha(path), pin["sha256"])
                self.assertEqual(path.stat().st_size, pin["bytes"])
            record = json.loads(summary.read_bytes())
            self.assertEqual(record["binary_sha256"], info["binary"])
            self.assertEqual(record["source"], info["source"])
            self.assertEqual(record["checker"], info["checker"])
            self.assertEqual(record["trace"], sha(log))
            self.assertEqual(record["side"], n)
            actual = review(n, log.read_text())
            self.assertAlmostEqual(actual.pop("symbol"), record["results"].pop("symbol"), delta=LIMIT)
            self.assertEqual(actual, record["results"])

    def test_reject_incomplete_or_wrong_grid(self):
        data = (DATA/"n8.txt").read_text()
        with self.assertRaisesRegex(ValueError, "records"):
            review(8, "\n".join(data.splitlines()[:-1]))
        with self.assertRaisesRegex(ValueError, "grid"):
            review(16, data)

    def test_reject_wrong_symbol_and_nonfinite_projection(self):
        for i, value, reason in ((1, "0.0", "symbol"), (6, "nan", "statistics")):
            lines = (DATA/"n8.txt").read_text().splitlines()
            words = lines[i].split()
            words[4] = value
            lines[i] = " ".join(words)
            with self.assertRaisesRegex(ValueError, reason):
                review(8, "\n".join(lines))


if __name__ == "__main__":
    unittest.main()
