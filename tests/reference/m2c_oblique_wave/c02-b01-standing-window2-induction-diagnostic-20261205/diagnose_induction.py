"""Compare saved B01 standing-wave induction on exactly matching intervals."""

import argparse
from contextlib import ExitStack
from fractions import Fraction
import hashlib
import json
import math
import mmap
from pathlib import Path

from advance_b01_slurm import closed_frame
from evolution_inputs import require, split_checkpoint_translation
from oblique_wave import AMPLITUDE, LENGTH
from review_boost import BOOST_LIMIT, compare_snapshot
from review_evolution import number, snapshot_header


OWNERS = 512
SAMPLE_INDICES = {0, 1, 16, 64, 96, 128, 129, 131, 132, 160, 192, 226, 258}


def subtract(left, right):
    return tuple(x - y for x, y in zip(left, right))


def weighted_l1(vectors, weights):
    return math.fsum(weights[o] * math.hypot(*v) for o, v in vectors.items()) / math.fsum(weights.values())


class Trace:
    def __init__(self, resources, root, job, frame):
        _, output, review, verified, _ = closed_frame(root, f"standing-{frame}", job)
        raw = resources.enter_context((output / "stdout.raw").open("rb"))
        mapped = resources.enter_context(mmap.mmap(raw.fileno(), 0, access=mmap.ACCESS_READ))
        require(hashlib.sha256(mapped).hexdigest() == review["raw_sha256"], "complete retained raw digest")
        self.mapped = mapped
        self.review = review
        self.origin = dict(
            workflow=verified["workflow"],
            review=verified["review"],
            raw=dict(sha256=review["raw_sha256"], bytes=len(mapped)),
            boost=split_checkpoint_translation(review["case"]),
        )
        self.next = 0

    def read(self, index):
        mapped = self.mapped
        position = mapped.find(f"\nSNAPSHOT {index} ".encode("ascii"), self.next)
        require(position >= self.next, "one ordered archived snapshot")
        ledger = self.review["ledgers"][index - 1] if index else None
        tick = ledger["last"] if ledger else 0
        clock = self.review["clock"]
        when = float(Fraction(clock["start"]) + Fraction(clock["duration"]) * Fraction(tick, clock["ticks"]))
        mapped.seek(position + 1)
        snapshot_header(mapped.readline(), index, OWNERS, when)
        cell_offset = mapped.tell() - 1
        end = mapped.find(f"\nEND_SNAPSHOT {index}\n".encode("ascii"), cell_offset)
        require(end > cell_offset, "ordered snapshot closure")
        cells = {}
        while (p := mapped.find(b"\nCELL ", cell_offset, end)) >= 0:
            mapped.seek(p + 1)
            tag, owner, x, y, z, *fields = mapped.readline().split()
            require(tag == b"CELL" and owner not in cells and len(fields) == 35, "unique full owner row")
            cells[owner] = ((int(x), int(y), int(z)), [number(value) for value in fields])
            cell_offset = mapped.tell() - 1
        require(len(cells) == OWNERS, "all persistent owners retained")
        terms = self.read_exchange(self.next, position, ledger, cells) if ledger else None
        self.next = end
        return cells, tick, when, terms

    def read_exchange(self, previous, following, ledger, cells):
        mapped = self.mapped
        start = mapped.find(b"\nEVENT_STEP ", previous, following)
        require(start >= previous and mapped.find(b"\nEVENT_STEP ", start + 1, following) < 0,
                "one accepted event ledger before the snapshot")
        mapped.seek(start + 1)
        row = mapped.readline().split()
        require(len(row) == 16 and tuple(map(int, row[6:8])) == (ledger["first"], ledger["last"]),
                "accepted interval joins the reviewed clock")
        step = number(row[14])
        stages = {}
        for stage in ("predictor", "corrector"):
            row = mapped.readline().split()
            require(len(row) == 12 and row[:2] == [b"EVENT_STAGE", stage.encode()]
                    and number(row[5]) == ledger["stages"][stage]["solve"], "reviewed stage rows")
            stages[stage] = dict(iterations=int(row[3]), relative_residual=number(row[5]))

        by_owner = {owner: ([], [], []) for owner in cells}
        faces = set()
        for _ in range(ledger["ledger"]["union"]):
            row = mapped.readline().split()
            require(len(row) == 60 and row[0] == b"EVENT_EXCHANGE", "eight conserved components per face")
            lo, hi = row[1:3]
            key = tuple(row[1:6])
            require(key not in faces and lo in cells and hi in cells, "unique face and actual owners")
            faces.add(key)
            if lo != hi:
                # Final three words are the accepted corrector's integrated
                # induction exchange, including the GCL correction. The
                # canonical exchange leaves lo and enters hi.
                for left, right, value in zip(by_owner[lo], by_owner[hi], map(number, row[-3:])):
                    left.append(-value)
                    right.append(value)
        require(not mapped.readline().startswith(b"EVENT_EXCHANGE "), "complete union of faces")
        return dict(first=ledger["first"], last=ledger["last"], step=step, stages=stages,
                    induction={o: tuple(map(math.fsum, v)) for o, v in by_owner.items()})


def changes(previous, current, induction):
    # This avoids subtracting two order-one magnetic fields to compute the
    # small change in the finite-volume target over a single step.
    intended, realized = {}, {}
    for owner, (_, old) in previous.items():
        _, new = current[owner]
        old_volume, new_volume = old[6], new[6]
        intended[owner] = tuple(
            math.fsum((delta, (old_volume - new_volume) * b)) / new_volume
            for delta, b in zip(induction[owner], old[16:19])
        )
        realized[owner] = subtract(new[16:19], old[16:19])
    return intended, realized


def fields(base, shifted, when, boost, weights):
    paired = compare_snapshot(base, shifted, when, boost, 1)
    potential = {o: subtract(shifted[o][1][12:15], base[o][1][12:15]) for o in base}
    total = math.fsum(weights.values())
    mean = tuple(math.fsum(weights[o] * potential[o][i] for o in base) / total for i in range(3))
    ac = {o: subtract(value, mean) for o, value in potential.items()}
    return dict(
        magnetic_L1_over_amplitude=paired["measures"]["magnetic"]["vector_L1_over_amplitude"],
        maximum_geometry=paired["maximum_geometry"],
        pressure_L1_over_reference=paired["measures"]["pressure"]["vector_L1_over_amplitude"],
        potential_L1_over_wave_scale=weighted_l1(potential, weights) * math.tau * LENGTH / AMPLITUDE,
        mean_removed_potential_L1_over_wave_scale=weighted_l1(ac, weights) * math.tau * LENGTH / AMPLITUDE,
        volume_mean_potential_difference=mean,
        cleaning_L1=math.fsum(weights[o] * abs(shifted[o][1][15] - base[o][1][15]) for o in base) / total,
    )


def norm(vectors, weights):
    return weighted_l1(vectors, weights) / AMPLITUDE


def main(args):
    with ExitStack() as stack:
        traces = [Trace(stack, args.root, job, i) for i, job in enumerate(args.jobs)]
        require(all(traces[0].review["clock"][k] == traces[1].review["clock"][k]
                    for k in ("start", "end", "duration", "bits", "ticks")), "same physical clock")
        require(len(traces[0].review["ledgers"]) == len(traces[1].review["ledgers"]) == 258,
                "measure the original complete second window")
        results, split = [], []
        prior = None
        first_crossing = None
        cumulative = {}
        initial_difference = None
        for index in range(259):
            (a, tick, time, a_terms), (b, b_tick, b_time, b_terms) = [source.read(index) for source in traces]
            require(a.keys() == b.keys(), "matched persistent owners on both frames")
            weights = {o: a[o][1][6] for o in a}
            aligned = (tick, time) == (b_tick, b_time)
            field_difference = {o: subtract(b[o][1][16:19], a[o][1][16:19]) for o in a}
            record = dict(index=index, tick=tick)
            if not index:
                initial_difference = field_difference
                cumulative = {o: ([], [], []) for o in a}
            else:
                keys = ("first", "last", "step")
                if all(a_terms[k] == b_terms[k] for k in keys):
                    a_target, a_change = changes(prior[0], a, a_terms["induction"])
                    b_target, b_change = changes(prior[1], b, b_terms["induction"])
                    target = {o: subtract(b_target[o], a_target[o]) for o in a}
                    realized = {o: subtract(b_change[o], a_change[o]) for o in a}
                    difference = {o: subtract(realized[o], target[o]) for o in a}
                    record.update(dict(
                        interval=[a_terms["first"], a_terms["last"]],
                        target_increment_difference=norm(target, weights),
                        actual_increment_difference=norm(realized, weights),
                        field_minus_target_increment_difference=norm(difference, weights),
                        stages=[x["stages"] for x in (a_terms, b_terms)],
                    ))
                    if not split:
                        for owner, delta in target.items():
                            for terms, component in zip(cumulative[owner], delta):
                                terms.append(component)
                else:
                    split.append(dict(index=index, intervals=[
                        [source["first"], source["last"]] for source in (a_terms, b_terms)
                    ]))

            if aligned:
                magnetic = norm(field_difference, weights)
                if magnetic > BOOST_LIMIT and first_crossing is None:
                    first_crossing = index
                if index in SAMPLE_INDICES or index == first_crossing:
                    record.update(fields(a, b, time, traces[1].origin["boost"], weights))
                    if not split:
                        target_sum = {o: tuple(map(math.fsum, terms)) for o, terms in cumulative.items()}
                        cumulative_change = {o: subtract(field_difference[o], initial_difference[o]) for o in a}
                        residual = {o: subtract(cumulative_change[o], target_sum[o]) for o in a}
                        record.update(dict(
                            cumulative_actual_difference=norm(cumulative_change, weights),
                            cumulative_target_difference=norm(target_sum, weights),
                            cumulative_field_minus_target_difference=norm(residual, weights),
                        ))
                    results.append(record)
            prior = a, b

        require(0 < first_crossing < split[0]["index"], "recorded crossing before the clock split")
        return dict(
            schema="m2c-b01-window2-standing-induction-diagnostic-v1",
            origins=[t.origin for t in traces],
            case_count=2, interval_count=258, first_state_crossing_index=first_crossing,
            differing_intervals=split, samples=results,
            normalization=dict(magnetic_scale=AMPLITUDE, potential_scale=AMPLITUDE / (math.tau * LENGTH),
                               volumes="baseline accepted cell volumes"),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--jobs", nargs=2, default=("550", "551"))
    print(json.dumps(main(parser.parse_args()), indent=2, sort_keys=True))
