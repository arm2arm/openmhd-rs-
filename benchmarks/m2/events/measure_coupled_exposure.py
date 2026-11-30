"""Measure actual coupled D–E face exposure against the independently integrated face area."""
import argparse
import gzip
import hashlib
import json
from fractions import Fraction as F
from pathlib import Path

from compare_coupled_branches import ABSENT, CHANNELS, event_coverage, records
from compare_event_bins import Dose, add, project, reference_rows, summarize_channel
from review_exchange_path import original_bodies, require, sha, word_number


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as body:
        for part in iter(lambda: body.read(1 << 20), b""):
            digest.update(part)
    return digest.hexdigest()


def bind_inputs(folder, hashes):
    """Join a native acquisition, its independent stage review and the original spacetime job."""
    def body(name):
        return (folder / name).read_bytes()

    def identity(raw):
        return dict(bytes=len(raw), sha256=sha(raw))

    native = json.loads(body("native-acquisition.json"))
    branch = json.loads(body("branch-receipt.json"))
    spacetime = json.loads(body("spacetime-receipt.json"))
    raw_review, raw_witness = body("branch-review.json"), body("witness.json")
    prior = json.loads(raw_review)
    origin = prior["origins"]
    witness = json.loads(raw_witness)
    job = witness["job"]
    packed = body("spacetime.json.gz")
    document = gzip.decompress(packed)
    ledger = witness["ledger"]
    require(
        native["complete"] is True
        and origin["candidate"] == native["uuid"]
        and origin["build"] == native["parent"]
        and origin["stdout"] == native["raw_sha256"]
        and native["compressed_sha256"] == file_hash(folder / "native.gz")
        and branch["outputs"]["review.json"] == identity(raw_review),
        "original native stream and separate branch review",
    )
    require(
        spacetime["outputs"]["witness.json"] == identity(raw_witness)
        and all(witness[name] is True for name in ("passed", "reference_ok", "gaussian_ok"))
        and witness["snapshot_checks"] == 138 and witness["relative_issues"] == []
        and (len(packed), sha(packed)) == (ledger["gzip_bytes"], ledger["gzip_sha256"])
        and (len(document), sha(document)) == (ledger["raw_bytes"], ledger["raw_sha256"])
        and all(job["inputs"][k + ".json"] == h for k, h in hashes.items())
        and job["originals"]["workflows"]["p"] == origin["original_literal_uuid"]
        and hashes["literal"] == origin["literal"],
        "original spacetime integral on the same literal trajectory",
    )
    workflows = dict(
        native=native["uuid"], branch_review=branch["uuid"], spacetime=spacetime["uuid"],
        initial=origin["original_initial_uuid"], presence=origin["original_literal_uuid"],
    )
    require(len(set(workflows.values())) == len(workflows), "distinct original workflows")
    return prior, json.loads(document), dict(
        workflows=workflows, native_source=origin["native_source"], stage_reviewer=origin["review_source"],
        spacetime_source=job["source"], raw_sha256=native["raw_sha256"], review_sha256=sha(raw_review),
        spacetime_sha256=sha(packed), reference_witness_sha256=sha(raw_witness),
        initial_raw_sha256=origin["original_initial_stdout"], inputs=hashes,
    )


def observed_bins(header, measured, boundaries, scope):
    duration = header["duration"]
    grid = 1 << header["bits"]
    end = duration * F(measured["last_tick"], grid)
    root_bits, *root_words = header["roots"]
    root_times = [duration * F(t, 1 << root_bits) for t in root_words]
    require(
        all(max(lo, a) <= min(hi, b) for (lo, hi), a, b in
            zip((boundaries[1], boundaries[-2]), root_times[::2], root_times[1::2])),
        "candidate and independent roots enclose the same two events",
    )
    require(
        scope in ("contact-prefix", "full") and grid == measured["ticks"]
        and measured["whole_branch"] is (scope == "full")
        and (end == duration if scope == "full" else end < duration)
        and boundaries[0] == (0, 0) and boundaries[-1] == (duration, duration)
        and boundaries[-2][1] < end <= duration,
        "observed domain extends past the independent death bracket",
    )
    # The independent face is absent beyond death. The last observed bin stops
    # at the real endpoint even for a partial run.
    return [*boundaries[:-1], (end, end)]


def measure_steps(header, steps, measured, key, boundaries, unit, scope):
    edges = observed_bins(header, measured, boundaries, scope)
    tick = header["duration"] / (1 << header["bits"])
    visits = []
    count = 0
    gcl_signed = [F(0)] * 8
    gcl_absolute = [F(0)] * 8

    def segments():
        nonlocal count
        for step in steps:
            count += 1
            face = step.faces.get(key, ABSENT)
            expected = []
            for t, values in ((step.left, face.old), (step.right, face.predicted)):
                require(values[-1] >= 0 and (values[-1] > 0 or not any(values)), "absent stage flux")
                if values[-1] > 0:
                    expected.append((t, F.from_float(float(t * tick))))
            require(tuple(expected) == step.positive_de, "same observed D–E area and stage time")
            visits.extend(step.positive_de)
            for i, correction in enumerate(face.gcl):
                gcl_signed[i] += correction
                gcl_absolute[i] += abs(correction)
            # A corrector on one interval can give a different old-state flux
            # from the preceding predictor at the same time. Keep both.
            yield step.left * tick, step.right * tick, step.h, face.old, face.predicted

    doses = project(segments(), edges, CHANNELS, unit)
    require(count == measured["intervals"], "complete original interval stream")
    coverage = event_coverage(header, visits, measured)
    birth, death = edges[1], edges[-2]
    confirmed, uncertain = set(), set()
    for t, evaluated in visits:
        if birth[1] < t * tick < death[0] and birth[1] < evaluated < death[0]:
            confirmed.add(t)
        else:
            uncertain.add(t)
    coverage["independent_interior_ticks"] = sorted(confirmed)
    coverage["independent_unconfirmed_ticks"] = sorted(uncertain)
    coverage["confirmed"] = (
        bool(confirmed) and not uncertain and sorted(confirmed) == coverage["interior_ticks"]
        and not coverage["unconfirmed_positive_ticks"] and coverage["prefix_passed_death"]
    )
    correction = {
        name: dict(signed=str(s), sum_absolute=str(j))
        for name, s, j in zip(CHANNELS[:-1], gcl_signed, gcl_absolute)
    }
    return edges, doses, coverage, correction


def total_dose(doses):
    total = Dose()
    for dose in doses:
        total.signed = add(total.signed, dose.signed)
        total.absolute = add(total.absolute, dose.absolute)
        total.tag_signed = add(total.tag_signed, dose.tag_signed)
        total.tag_absolute = add(total.tag_absolute, dose.tag_absolute)
        total.clock += dose.clock
    return total.encoded()


def compare(folder, scope):
    literal, cert, area, _, hashes = original_bodies(folder)
    prior, document, origins = bind_inputs(folder, hashes)
    duration = word_number(literal["dt"])
    require(
        word_number(literal["t0"]) == 0 and list(map(word_number, literal["width"])) == [1, 1, 1],
        "registered S20 time origin and unit periodic volume",
    )
    unit, boundaries, reference, common, roots = reference_rows(document, cert, hashes, duration)
    area_lo, area_hi = map(F, area["area_time"])
    lo, hi = common["Jarea"]
    require(
        0 < area_lo <= area_hi and 0 < lo <= hi
        and max(area_lo, F(lo, unit)) <= min(area_hi, F(hi, unit)),
        "consistent certified positive geometric area integrals",
    )
    left, right = cert["pair"]
    key = (left.encode("ascii"), right.encode("ascii"), tuple(cert["image"]))
    with gzip.open(folder / "native.gz", "rb") as native:
        stream = records(native, prior)
        header = next(stream)
        require(header["duration"] == duration, "same physical macro duration")
        edges, doses, coverage, gcl = measure_steps(header, stream, prior["measurements"], key, boundaries, unit, scope)
    area_report, _ = summarize_channel("area", [row[-1] for row in doses], reference, common, roots, unit, header["scales"][-1])
    flux = {}
    for i, name in enumerate(CHANNELS[:-1]):
        rates = [row[i] for row in doses]
        flux[name] = {
            "observed": total_dose(rates),
            "inside_contact": total_dose(rates[1:-1]),
            "outside_contact": total_dose([rates[0], rates[-1]]),
        }
    return dict(
        schema="m2c-coupled-face-exposure-v1", scope=scope, origins=origins, level=header["level"],
        face=dict(pair=cert["pair"], image=cert["image"]), intervals=prior["measurements"]["intervals"],
        last_tick=prior["measurements"]["last_tick"], ticks=prior["measurements"]["ticks"],
        coverage=coverage, relative_area=area_report,
        coverage_and_area_passed=bool(coverage["confirmed"] and area_report["passed"]),
        flux_rule="coupled numerical net face rate", pointwise_absolute_surface_flux="NotDefinedForNetFaceRule",
        flux=flux, integrated_gcl=gcl, binary_exponent=1 - unit.bit_length(),
        bins=[dict(left=list(map(str, left)), right=list(map(str, right)),
                   candidate={name: dose.encoded() for name, dose in zip(CHANNELS, row)},
                   reference_area=list(map(lambda x: format(x, "x"), ref["Jarea"])))
              for left, right, row, ref in zip(edges, edges[1:], doses, reference)],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("scope", choices=("contact-prefix", "full"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    raw = json.dumps(compare(args.folder, args.scope), sort_keys=True, default=str, separators=(",", ":"), allow_nan=False).encode() + b"\n"
    args.output.write_bytes(gzip.compress(raw, mtime=0))
