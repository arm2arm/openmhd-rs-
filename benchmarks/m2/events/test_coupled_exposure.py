"""Controls for measuring the coupled net face rate on an independently dated contact."""
import gzip
import json
import tempfile
import unittest
from fractions import Fraction as F
from pathlib import Path

from compare_coupled_branches import Face, Step
from measure_coupled_exposure import bind_inputs, measure_steps, observed_bins, total_dose
from review_exchange_path import sha

KEY = (b"D", b"E", (0, 0, 0))
UNIT = 1 << 20
EDGES = [(F(0), F(0)), (F(3, 16), F(3, 16)), (F(13, 16), F(13, 16)), (F(1), F(1))]
HEADER = dict(duration=F(1), bits=4, roots=[4, 3, 3, 13, 13])


def rates(mass, area):
    return (F(mass),) + (F(0),) * 7 + (F(area),)


def interval(a, b, old, predicted, *, key=KEY, width=None):
    actual = F(b - a, 16) if width is None else width
    visits = tuple((t, F(t, 16)) for t, value in ((a, old), (b, predicted)) if key == KEY and value[-1])
    return Step(a, b, actual, {key: Face(old, predicted, (F(3),) * 8)}, {}, visits)


def path(end=16, other_key=KEY, central_old=2, central_width=None):
    z, p, m = rates(0, 0), rates(2, 1), rates(-2, 1)
    return [interval(0, 4, z, p, key=other_key), interval(4, 12, rates(central_old, 1), m, key=other_key, width=central_width),
            interval(12, end, m, z, key=other_key)]


def measure(steps, scope="full", edges=EDGES):
    count = sum(len(step.positive_de) for step in steps)
    end = steps[-1].right
    m = dict(last_tick=end, ticks=16, whole_branch=end == 16, intervals=len(steps), positive_stage_incidents=count)
    return measure_steps(HEADER, iter(steps), m, KEY, edges, UNIT, scope)


def values(rows, channel, field):
    a, b = total_dose([row[channel] for row in rows])[field]
    return F(int(a, 16), UNIT), F(int(b, 16), UNIT)


def write_origins(folder):
    inputs = dict(literal=sha(b"literal"))
    packed = gzip.compress(b'{"reference":{}}', mtime=0)
    native = gzip.compress(b"coupled stream", mtime=0)
    (folder / "native.gz").write_bytes(native)
    (folder / "spacetime.json.gz").write_bytes(packed)

    def save(n, doc):
        raw = json.dumps(doc, sort_keys=True).encode()
        (folder / n).write_bytes(raw)
        return dict(bytes=len(raw), sha256=sha(raw))

    save("native-acquisition.json", dict(complete=True, compressed_sha256=sha(native), raw_sha256=sha(b"coupled stream"), uuid="native", parent="build"))
    origin = dict(candidate="native", build="build", stdout=sha(b"coupled stream"), original_initial_stdout=sha(b"initial"), original_literal_uuid="presence",
                  original_initial_uuid="initial", literal=inputs["literal"], native_source="native-source", review_source="review-source")
    r = save("branch-review.json", dict(origins=origin, measurements={}))
    save("branch-receipt.json", dict(uuid="review", outputs={"review.json":r}))
    job = dict(source="oracle-source", inputs={"literal.json":inputs["literal"]}, originals=dict(workflows=dict(p="presence")))
    ledger = dict(raw_bytes=len(gzip.decompress(packed)), raw_sha256=sha(gzip.decompress(packed)), gzip_bytes=len(packed), gzip_sha256=sha(packed))
    w = save("witness.json", dict(job=job, ledger=ledger, passed=True, reference_ok=True, gaussian_ok=True, snapshot_checks=138, relative_issues=[]))
    save("spacetime-receipt.json", dict(uuid="spacetime", outputs={"witness.json":w}))
    return inputs


class CoupledExposureTests(unittest.TestCase):
    def test_signed_mass_reverses_but_absolute_face_exposure_is_positive(self):
        _, rows, coverage, gcl = measure(path())
        self.assertEqual(values(rows, 0, "signed"), (0, 0))
        self.assertEqual(values(rows, 0, "absolute"), (1, 1))
        self.assertEqual(values(rows, -1, "signed"), (F(3, 4), F(3, 4)))
        self.assertEqual(gcl["mass"], {"signed":"9", "sum_absolute":"9"})
        self.assertEqual(coverage["independent_interior_ticks"], [4, 12])
        self.assertTrue(coverage["confirmed"])

    def test_consecutive_predictor_and_corrected_rates_remain_distinct_at_same_knot(self):
        _, rows, _, _ = measure(path(central_old=4))
        self.assertEqual(values(rows, 0, "signed"), (F(1, 2), F(1, 2)))
        self.assertEqual(values(rows, -1, "absolute"), (F(3, 4), F(3, 4)))

    def test_another_periodic_image_cannot_supply_the_transient_face(self):
        _, rows, coverage, gcl = measure(path(other_key=(b"D", b"E", (1, 0, 0))))
        self.assertEqual(values(rows, -1, "absolute"), (0, 0))
        self.assertEqual(values(rows, 0, "signed"), (0, 0))
        self.assertEqual(gcl["mass"]["signed"], "0")
        self.assertFalse(coverage["confirmed"])

    def test_prefix_ends_at_recorded_time_and_requires_the_contact_to_have_finished(self):
        edges, _, coverage, _ = measure(path(end=14), "contact-prefix")
        self.assertEqual(edges[-1], (F(14, 16), F(14, 16)))
        self.assertTrue(coverage["confirmed"])
        m = dict(ticks=16, last_tick=13, whole_branch=False)
        with self.assertRaisesRegex(ValueError, "observed domain"):
            observed_bins(HEADER, m, EDGES, "contact-prefix")
        m["last_tick"] = 14
        with self.assertRaisesRegex(ValueError, "observed domain"):
            observed_bins(HEADER, m, EDGES, "full")

    def test_clock_weight_and_exact_tag_exposures_are_both_retained(self):
        _, rows, _, _ = measure(path(central_width=F(3, 4)))
        self.assertEqual(values(rows, 0, "absolute"), (F(5, 4), F(5, 4)))
        self.assertEqual(values(rows, 0, "tag_absolute"), (1, 1))
        encoded = total_dose([r[0] for r in rows])
        self.assertEqual(F(int(encoded["clock_upper"], 16), UNIT), F(1, 4))

    def test_uncertain_independent_birth_cannot_certify_a_positive_stage(self):
        edges = [EDGES[0], (F(3, 16), F(1, 4)), EDGES[2], EDGES[3]]
        _, _, coverage, _ = measure(path(), edges=edges)
        self.assertEqual(coverage["interior_ticks"], [4, 12])
        self.assertEqual(coverage["independent_unconfirmed_ticks"], [4])
        self.assertFalse(coverage["confirmed"])
        broken = path()
        broken[0].positive_de = ()
        with self.assertRaisesRegex(ValueError, "same observed"):
            measure(broken)

    def test_mismatched_root_enclosures_cannot_be_assigned_to_the_same_event(self):
        edges = [EDGES[0], (F(4, 16), F(5, 16)), EDGES[2], EDGES[3]]
        with self.assertRaisesRegex(ValueError, "same two events"):
            measure(path(), edges=edges)

    def test_spacetime_and_coupled_run_must_use_the_same_original_literal(self):
        with tempfile.TemporaryDirectory() as temporary:
            d = Path(temporary)
            inputs = write_origins(d)
            _, _, origins = bind_inputs(d, inputs)
            self.assertEqual(origins["workflows"]["spacetime"], "spacetime")
            with self.assertRaisesRegex(ValueError, "same literal trajectory"):
                bind_inputs(d, {"literal":sha(b"another literal")})

    def test_changed_native_stream_or_replaced_branch_review_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            d = Path(temporary)
            inputs = write_origins(d)
            bind_inputs(d, inputs)
            (d / "branch-review.json").write_bytes((d / "branch-review.json").read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "native stream and separate"):
                bind_inputs(d, inputs)
            write_origins(d)
            (d / "native.gz").write_bytes(gzip.compress(b"other stream", mtime=0))
            with self.assertRaisesRegex(ValueError, "native stream and separate"):
                bind_inputs(d, inputs)
