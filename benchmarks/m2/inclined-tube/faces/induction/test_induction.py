"""Independent arithmetic and corruption controls for the tube observer."""

import unittest

import induction as audit


def line(step=1, stage=0, **changes):
    face = -0.5 if stage == 0 else -0.25
    values = dict(old=1, target=1+face, closed=1, geometry=0, raw=-0.125, correction=0.125,
                  face=face, absolute=-face, cross=-face-0.25, square=0.25, gap_rms=0.5,
                  axis_rms=0.125, target_axial=0.125, closed_axial=0,
                  component_error=0, cell_energy_error=0)
    values.update(zip(audit.HASHES, (c*64 for c in "abacd")))
    values.update(changes)
    fields = [str(values[k]) for k in (*audit.FIELDS, *audit.HASHES)]
    return (f"T {step} {stage} 8192 24576 "+" ".join(fields)+"\n").encode()


def replay(replace=None, axial=0):
    replace = replace or {}
    rows = b"".join(line(i, stage, **replace.get((i, stage), {}))
                    for i in range(1, 65) for stage in (0, 1))
    prior = dict(initial_mean_b2=1, failed=[], history=[
        dict(step=i, energy_over_initial=1, mean_abs_axial_over_initial_rms=axial if i else 0)
        for i in (0, 64)])
    return audit.summarize(rows, prior, 64)


class Induction(unittest.TestCase):
    def test_corrector_only(self):
        record = replay()
        self.assertEqual(record["predictor"]["first"]["face"], -0.5)
        sums = record["history"][0]["transfer_over_initial"]
        self.assertEqual(sums, dict(geometry=0, raw=-8, correction=8, face=-16, absolute=16,
                                    cross=0, square=16, closure=16))

    def test_both_budgets(self):
        for key in ("face", "cross", "square", "raw", "correction", "geometry"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit.parse(line(**{key: 0.125 if key != "correction" else -0.125}), 1, 0, 1)
        with self.assertRaisesRegex(ValueError, "cumulative"):
            replay({(i, 1): dict(face=-0.25+1e-11) for i in range(1, 65)})

    def test_local_checks(self):
        audit.parse(line(component_error=1e-11, cell_energy_error=1e-11), 1, 0, 1)
        for bad in (dict(component_error=1.1e-11), dict(cell_energy_error=1.1e-11),
                    dict(raw="nan"), dict(cross="inf"), dict(gap_rms=-0.5),
                    dict(axis_rms=0.6), dict(axis_rms=0), dict(absolute=0)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                audit.parse(line(**bad), 1, 0, 1)

    def test_schema(self):
        for bad in (line(2), line(stage=1), line(target_field="f"*63), line(old_field="z"*64),
                    line().replace(b"24576", b"24575"), line().replace(b"8192", b"8191"),
                    line()+b"0", line().rsplit(b" ", 1)[0]):
            with self.assertRaises(ValueError):
                audit.parse(bad, 1, 0, 1)

    def test_interleave(self):
        start, first = b"frame\n", b"S 1 0 x\nJ 1 0\nS 1 1 x\nJ 1 1\n"
        second = b"S 2 0 x\nEND 2\n"
        a, b = line()+line(1, 1), line(2)+line(2, 1)
        base = start+first+second
        self.assertEqual(audit.interleave(base, a+b, 2), start+a+first+b+second)
        for bad in (a, a+b+a, b+a, a+b.rstrip(), a.replace(b"\n", b"\r\n")+b):
            with self.assertRaises(ValueError):
                audit.interleave(base, bad, 2)
        with self.assertRaises(ValueError):
            audit.interleave(start+second+first, a+b, 2)

    def test_old_field(self):
        with self.assertRaisesRegex(ValueError, "Heun"):
            replay({(5, 0): dict(old_field="3"*64)})
        with self.assertRaisesRegex(ValueError, "continuity"):
            replay({(5, 1): dict(closed_field="3"*64)})

    def test_archived_frame(self):
        with self.assertRaisesRegex(ValueError, "saved frame"):
            replay(axial=1e-5)

    def test_first_pair(self):
        a, b = replay(), replay({(1, 0): dict(closed_field="9"*64),
                                 (1, 1): dict(target_field="1"*64)})
        pair = audit.paired(a, b)
        self.assertFalse(pair["predictor_identical"]["closed_field"])
        self.assertFalse(pair["corrector_identical"]["target_field"])
        for key in ("old_field", "target_field", "geometry_raw", "exchanges"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit.paired(a, replay({(1, 0): {key: "9"*64}}) if key != "old_field" else
                             replay({(1, i): {key: "9"*64} for i in range(2)}))


if __name__ == "__main__":
    unittest.main()
