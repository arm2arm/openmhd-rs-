"""Compare two reviewed S20 MHD branches on the finer branch's physical time bins."""

import gzip
import hashlib
import json
from dataclasses import dataclass
from fractions import Fraction as F
from functools import lru_cache
from math import lcm
from pathlib import Path

from review_contact_path import require, sampling_code, sqrt_bounds
from review_event_initial import number

CHANNELS = (
    "mass",
    "momentum_x",
    "momentum_y",
    "momentum_z",
    "energy",
    "induction_x",
    "induction_y",
    "induction_z",
    "area",
)
LIMIT = F(1, 10000)
ZERO = (F(0),) * len(CHANNELS)


@lru_cache(maxsize=8192)
def exact(word):
    return F.from_float(number(word.decode("ascii")))


class Bounds:
    """Directed sums on a fixed grid keep unrelated zero-crossing denominators bounded."""

    grid = 1 << 160

    def __init__(self):
        self.lo = self.hi = 0

    def add(self, value, scale=1, *, shared=None):
        self.add_ratio(value.numerator * scale.denominator, value.denominator * scale.numerator, shared=shared)

    def add_ratio(self, numerator, denominator, *, shared=None):
        if not numerator:
            return
        floor, remainder = divmod(numerator * self.grid, denominator)
        ceiling = floor + bool(remainder)
        self.lo += floor
        self.hi += ceiling
        if shared is not None:
            shared.lo += floor
            shared.hi += ceiling

    def interval(self):
        return F(self.lo, self.grid), F(self.hi, self.grid)

    def add_weighted(self, ratio, weight):
        self.add_ratio(ratio[0] * weight.numerator, ratio[1] * weight.denominator)

    def add_difference(self, coarse, fine, weights, *, shared=None):
        coarse_weight, fine_weight = weights
        coarse_den = coarse[1] * coarse_weight.denominator
        fine_den = fine[1] * fine_weight.denominator
        coarse_num = coarse[0] * coarse_weight.numerator
        fine_num = fine[0] * fine_weight.numerator
        self.add_ratio(abs(coarse_num * fine_den - fine_num * coarse_den), coarse_den * fine_den, shared=shared)


def linear_rate_ratios(left, right, start, end):
    """Signed and absolute trapezoid sums before applying the common time weight.

    Start and end are the integer interpolation coefficients with the
    same implicit denominator. The caller includes that denominator,
    the clipped duration and the factor of two in its time weight.
    """
    denominator = lcm(left.denominator, right.denominator)
    left_num = left.numerator * (denominator // left.denominator)
    right_num = right.numerator * (denominator // right.denominator)
    x = start[0] * left_num + start[1] * right_num
    y = end[0] * left_num + end[1] * right_num
    signed = (x + y, denominator)
    if x < 0 < y or y < 0 < x:
        return signed, (x * x + y * y, denominator * abs(x - y))
    return signed, (abs(signed[0]), denominator)


@dataclass(frozen=True)
class Face:
    old: tuple
    predicted: tuple
    gcl: tuple


ABSENT = Face(ZERO, ZERO, ZERO[:-1])


@dataclass
class Step:
    left: int
    right: int
    h: F
    faces: dict
    cells: dict
    positive_de: tuple = ()


def records(stream, prior):
    """The earlier positive review authenticates each row; consume that exact raw stream."""
    origin, measured = prior["origins"], prior["measurements"]
    digest = hashlib.sha256()

    def line():
        raw = stream.readline()
        digest.update(raw)
        return raw

    initial = b"".join(line() for _ in range(72))
    require(
        hashlib.sha256(initial).hexdigest() == origin["original_initial_stdout"], "initial identity"
    )
    rows = initial.splitlines()
    scales = rows[1].split()
    require(len(scales) == 10 and scales[0] == b"scales" and exact(scales[1]) == 0, "S20 scales")
    owners = {r.split()[1] for r in rows[2:-1]}
    require(len(owners) == 69, "original S20 owners")
    de = (*sorted(owners)[3:5], (0, 0, 0))
    header = line().split()
    require(len(header) == 12 and header[0] == b"BRANCH", "branch header")
    bits, level, witness, chosen, count, total, *roots = map(int, header[1:])
    require(
        2**bits == measured["ticks"]
        and level == origin["level"]
        and witness == measured["witness_tick"]
        and chosen == sampling_code(origin)
        and count == measured["intervals"]
        and 0 < count <= total
        and (count == total) == measured["whole_branch"],
        "reviewed clock",
    )
    dt, bscale = exact(scales[2]), exact(scales[4])
    fixed = tuple(map(exact, scales[5:])) + (bscale,) * 3 + (dt,)
    require(all(x > 0 for x in fixed), "positive fixed global scales")
    yield dict(
        bits=bits,
        level=level,
        duration=dt,
        scales=fixed,
        witness=witness,
        chosen=chosen,
        roots=roots,
        initial=origin["original_initial_stdout"],
    )
    row = line().split()
    while row and row[0] == b"REJECTED_CLOCK":
        row = line().split()
    previous = 0
    for _ in range(count):
        require(len(row) == 11 and row[0] == b"INTERVAL", "interval header")
        left, right = map(int, row[1:3])
        h = exact(row[9])
        times = tuple(map(exact, row[7:9]))
        require(
            previous == left < right and h > 0 and h == 2 * exact(row[10]),
            "ordered physical weights",
        )
        faces, cells = {}, {}
        stages = set()
        row = line().split()
        while row and row[0] not in (b"INTERVAL", b"COVERAGE"):
            if row[0] == b"FACE":
                require(
                    len(row) == 62 and tuple(map(int, row[1:3])) == (left, right), "face interval"
                )
                key = (row[3], row[4], tuple(map(int, row[5:8])))
                require(
                    key not in faces and key[0] in owners and key[1] in owners,
                    "unique owner/image face",
                )
                old = tuple(map(exact, row[14:22])) + (exact(row[8]),)
                pred = tuple(map(exact, row[22:30])) + (exact(row[9]),)
                faces[key] = Face(old, pred, tuple(map(exact, row[38:46])))
            elif row[0] == b"CELL":
                require(
                    len(row) == 49 and int(row[1]) == right and row[2] not in cells, "endpoint cell"
                )
                # Winding, primary position, centroid offset and volume are all geometry, independent of Q.
                cells[row[2]] = (tuple(row[3:13]), tuple(row[25:30]), tuple(row[34:37]))
            elif row[0] == b"STAGE":
                require(
                    len(row) == 22 and int(row[1]) == right and row[2] not in stages,
                    "physical stage",
                )
                stages.add(row[2])
            else:
                raise ValueError("unexpected branch record")
            row = line().split()
        require(faces and cells.keys() == owners and stages == {b"P", b"H"}, "complete step")
        previous = right
        face = faces.get(de, ABSENT)
        positive_de = tuple(
            (k, t)
            for k, t, area in zip((left, right), times, (face.old[-1], face.predicted[-1]))
            if area > 0
        )
        yield Step(left, right, h, faces, cells, positive_de)
    require(
        len(row) == 5
        and row[0] == b"COVERAGE"
        and list(map(int, row[1:]))
        == [
            measured["last_tick"],
            measured["positive_stage_incidents"],
            measured["witness_incidents"],
            int(measured["whole_branch"]),
        ]
        and previous == measured["last_tick"]
        and not line(),
        "reviewed coverage",
    )
    require(digest.hexdigest() == origin["stdout"], "complete original native bytes")


class ExchangeDifference:
    def __init__(self, scales, tick_length):
        require(
            len(scales) == len(CHANNELS) and min(scales) > 0 and tick_length > 0,
            "fixed comparison scales",
        )
        self.scales, self.tick = scales, tick_length
        self.counts = {"face_bins": 0, "coarse_only": 0, "fine_only": 0}
        self.totals = {
            name: [Bounds() for _ in CHANNELS]
            for name in (
                "signed",
                "absolute_net",
                "exact_tag_signed",
                "exact_tag_absolute_net",
                "coarse_clock_bound",
                "fine_clock_bound",
                "coarse_signed_clock_bias",
                "fine_signed_clock_bias",
            )
        }
        self.gcl = [Bounds() for _ in CHANNELS[:-1]]

    def add_bin(self, coarse, fine):
        require(coarse.left <= fine.left < fine.right <= coarse.right, "nested fine time bin")
        coarse_ticks, fine_ticks = coarse.right - coarse.left, fine.right - fine.left
        start = (coarse.right - fine.left, fine.left - coarse.left)
        end = (coarse.right - fine.right, fine.right - coarse.left)
        span = F(fine_ticks, coarse_ticks)
        coarse_unit, fine_unit = span / (2 * coarse_ticks), F(1, 2)
        coarse_tag, fine_tag = self.tick * coarse_ticks, self.tick * fine_ticks
        coarse_clock, fine_clock = coarse.h - coarse_tag, fine.h - fine_tag
        matched_clock = coarse_clock == fine_clock == 0
        native_weights = [(coarse_unit * coarse.h / scale, fine_unit * fine.h / scale) for scale in self.scales]
        if not matched_clock:
            tag_weights = [(coarse_unit * coarse_tag / scale, fine_unit * fine_tag / scale)
                           for scale in self.scales]
            clock_weights = [(coarse_unit * coarse_clock / scale, fine_unit * fine_clock / scale)
                             for scale in self.scales]
            clock_bounds = [(abs(c), abs(f)) for c, f in clock_weights]
        totals = self.totals
        for key in coarse.faces.keys() | fine.faces.keys():
            c, f = coarse.faces.get(key, ABSENT), fine.faces.get(key, ABSENT)
            self.counts["face_bins"] += 1
            self.counts["coarse_only"] += key not in fine.faces
            self.counts["fine_only"] += key not in coarse.faces
            for i, scale in enumerate(self.scales):
                cs, cj = linear_rate_ratios(c.old[i], c.predicted[i], start, end)
                fs, fj = linear_rate_ratios(f.old[i], f.predicted[i], (1, 0), (0, 1))
                # Round each physical face and bin on the original directed grid.
                totals["signed"][i].add_difference(
                    cs, fs, native_weights[i],
                    shared=totals["exact_tag_signed"][i] if matched_clock else None,
                )
                totals["absolute_net"][i].add_difference(
                    cj, fj, native_weights[i],
                    shared=totals["exact_tag_absolute_net"][i] if matched_clock else None,
                )
                if not matched_clock:
                    totals["exact_tag_signed"][i].add_difference(cs, fs, tag_weights[i])
                    totals["exact_tag_absolute_net"][i].add_difference(cj, fj, tag_weights[i])
                    totals["coarse_clock_bound"][i].add_weighted(cj, clock_bounds[i][0])
                    totals["fine_clock_bound"][i].add_weighted(fj, clock_bounds[i][1])
                    totals["coarse_signed_clock_bias"][i].add_weighted(cs, clock_weights[i][0])
                    totals["fine_signed_clock_bias"][i].add_weighted(fs, clock_weights[i][1])
                if i < len(self.gcl):
                    # Allocate the separately recorded full-step correction uniformly on its own interval.
                    self.gcl[i].add(abs(span * c.gcl[i] - f.gcl[i]), scale)

    def finish(self):
        result = {name: [a.interval() for a in group] for name, group in self.totals.items()}
        result["gcl"] = [a.interval() for a in self.gcl]
        for name in ("signed", "absolute_net"):
            result[name + "_with_clock_upper"] = [
                actual[1] + coarse[1] + fine[1]
                for actual, coarse, fine in zip(
                    result[name], result["coarse_clock_bound"], result["fine_clock_bound"]
                )
            ]
        # Area has a separate physical exposure criterion. The registered exchange gate has eight channels.
        passed = all(
            v <= LIMIT
            for name in ("signed", "absolute_net")
            for v in result[name + "_with_clock_upper"][:-1]
        )
        return dict(counts=self.counts, scaled=result, within_pair_tolerance=passed)


def end_difference(coarse, fine, scales):
    require(coarse and coarse.keys() == fine.keys(), "same final owners")
    gas_sum, gas_max, field_sum, field_max = [F(0)] * 5, [F(0)] * 5, [F(0)] * 3, [F(0)] * 3
    magnitude_l1, magnitude_max = [F(0), F(0)], [F(0), F(0)]
    for key in coarse:
        cg, cq, cb = coarse[key]
        fg, fq, fb = fine[key]
        require(cg == fg, "same final geometry words")
        volume = exact(cg[-1])
        require(volume > 0, "positive final volume")
        for i, (x, y) in enumerate(zip(cq, fq)):
            diff = abs(exact(x) - exact(y)) / scales[i]
            gas_sum[i] += diff
            gas_max[i] = max(gas_max[i], diff / volume)
        delta = [abs(exact(x) - exact(y)) / scales[5] for x, y in zip(cb, fb)]
        square = sum((x * x for x in delta), F(0))
        magnitude = sqrt_bounds(square) if square else (F(0), F(0))
        for j in (0, 1):
            magnitude_l1[j] += volume * magnitude[j]
            magnitude_max[j] = max(magnitude_max[j], magnitude[j])
        for i, diff in enumerate(delta):
            field_sum[i] += volume * diff
            field_max[i] = max(field_max[i], diff)
    return dict(
        gas_l1=gas_sum,
        gas_max=gas_max,
        field_l1=field_sum,
        field_max=field_max,
        field_vector_l1=magnitude_l1,
        field_vector_max=magnitude_max,
        within_pair_tolerance=max(
            *gas_sum, *gas_max, *field_sum, *field_max, magnitude_l1[1], magnitude_max[1]
        )
        <= LIMIT,
    )


def event_coverage(header, stages, measured):
    bits, a, b, c, d = header["roots"]
    birth_lo, birth_hi, death_lo, death_hi = (F(x, 1 << bits) for x in (a, b, c, d))
    width_lo, width_hi = death_lo - birth_hi, death_hi - birth_lo
    grid, duration = 1 << header["bits"], header["duration"]
    require(
        0 < width_lo <= width_hi and len(stages) == measured["positive_stage_incidents"],
        "observed positive DE incidences",
    )
    inside, ambiguous = {}, set()
    for tick, physical in stages:
        tag = F(tick, grid)
        require(physical == F.from_float(float(duration * tag)), "actual sampled time")
        if birth_hi < tag < death_lo and birth_hi < physical / duration < death_lo:
            inside[tick] = tag
        else:
            ambiguous.add(tick)
    times = sorted(inside.values())
    if times:
        gaps = [y - x for x, y in zip(times, times[1:])]
        gap_lo = max([times[0] - birth_hi, death_lo - times[-1], *gaps])
        gap_hi = max([times[0] - birth_lo, death_hi - times[-1], *gaps])
        gap = [gap_lo / width_hi, min(F(1), gap_hi / width_lo)]
        span = [(times[-1] - times[0]) / width_hi, min(F(1), (times[-1] - times[0]) / width_lo)]
    else:
        gap, span = [F(1), F(1)], [F(0), F(0)]
    return dict(
        interior_ticks=sorted(inside),
        unconfirmed_positive_ticks=sorted(ambiguous),
        prefix_passed_death=F(measured["last_tick"], grid) > death_hi,
        fraction_spanned_by_interior_knots=span,
        largest_gap_fraction=gap,
    )


def compare(coarse, fine, reviews, mode):
    old, new = next(coarse), next(fine)
    require(
        new["level"] == old["level"] + 1
        and all(
            new[k] == old[k]
            for k in ("bits", "duration", "scales", "chosen", "witness", "roots", "initial")
        ),
        "adjacent levels on identical path",
    )
    mc, mf = [r["measurements"] for r in reviews]
    require(
        mode in ("full", "matched-prefix")
        and mc["last_tick"] == mf["last_tick"]
        and all(m["whole_branch"] == (mode == "full") for m in (mc, mf)),
        "matching physical endpoints and scope",
    )
    acc = ExchangeDifference(old["scales"], old["duration"] / 2 ** old["bits"])
    previous = ncoarse = nfine = 0
    samples = [[], []]
    c = f = None
    for c in coarse:
        require(c.left == previous, "continuous coarse bins")
        samples[0].extend(c.positive_de)
        while previous < c.right:
            f = next(fine, None)
            require(
                f is not None and f.left == previous and f.right <= c.right, "nested fine partition"
            )
            acc.add_bin(c, f)
            samples[1].extend(f.positive_de)
            previous = f.right
            nfine += 1
        ncoarse += 1
    require(
        c
        and f
        and next(fine, None) is None
        and (ncoarse, nfine, previous) == (mc["intervals"], mf["intervals"], mf["last_tick"]),
        "both branches exhausted",
    )
    exchanges = acc.finish()
    state = end_difference(c.cells, f.cells, old["scales"])
    agreement = exchanges["within_pair_tolerance"] and state["within_pair_tolerance"]
    coverage = [
        event_coverage(header, stages, m)
        for header, stages, m in zip((old, new), samples, (mc, mf))
    ]
    covered = all(r["interior_ticks"] and not r["unconfirmed_positive_ticks"] for r in coverage)
    return dict(
        schema="m2c-coupled-refinement-pair-v1",
        mode=mode,
        levels=[old["level"], new["level"]],
        channels=CHANNELS,
        fixed_scales=old["scales"],
        last_tick=previous,
        intervals=[ncoarse, nfine],
        threshold=LIMIT,
        final_state=state,
        exchanges=exchanges,
        thresholds_met=agreement,
        both_sampled_de=covered,
        event_coverage=coverage,
        full_pair_meets_agreement_and_de_coverage=mode == "full" and covered and agreement,
    )


def main():
    pins = json.loads(Path("comparison-inputs.json").read_bytes())
    reviewed = []
    for name in ("coarse", "fine"):
        data = Path(name + ".json").read_bytes()
        require(
            hashlib.sha256(data).hexdigest() == pins[name]["review_sha256"],
            "original branch review",
        )
        prior = json.loads(data)
        require(
            prior["origins"]["candidate"] == pins[name]["candidate"]
            and prior["origins"]["stdout"] == pins[name]["stdout"],
            "native and review joins",
        )
        reviewed.append(prior)
    ca, fa = (r["origins"] for r in reviewed)
    shared = (
        "native_source",
        "review_source",
        "build",
        "controls",
        "literal",
        "original_literal_uuid",
        "original_initial_uuid",
        "original_initial_stdout",
        "initial_review_uuid",
        "initial_review_sha256",
        "reference_import",
        "witness",
    )
    require(
        all(ca[k] == fa[k] for k in shared)
        and sampling_code(ca) == sampling_code(fa)
        and ca["candidate"] != fa["candidate"]
        and pins["coarse"]["review_uuid"] != pins["fine"]["review_uuid"],
        "distinct same-generation trials",
    )
    with gzip.open("coarse.gz", "rb") as c, gzip.open("fine.gz", "rb") as f:
        result = compare(records(c, reviewed[0]), records(f, reviewed[1]), reviewed, pins["mode"])
    Path("comparison.json").write_text(
        json.dumps(
            dict(origins=pins, measurements=result),
            default=str,
            sort_keys=True,
            indent=2,
            allow_nan=False,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
