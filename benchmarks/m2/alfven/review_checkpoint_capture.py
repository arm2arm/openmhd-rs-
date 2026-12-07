"""Replay a captured C02 checkpoint window in its original REANA workspace."""

import argparse
from contextlib import ExitStack
import gzip
import hashlib
import json
from pathlib import Path
import time
import traceback

from checkpoint_pair_data import PairWriter, file_pin
from evolution_inputs import sha
from review_checkpoint_window import SCHEMA, checkpoint_snapshots, measure_checkpoint_group
from review_evolution import RawLines
from review_initial import require


PART_BYTES = 700_000


def pinned(path, pin):
    body = path.read_bytes()
    require(pin == dict(bytes=len(body), sha256=sha(body)), "different staged bytes for " + path.name)
    return body


def split_pair_records(path, pin):
    digest = hashlib.sha256()
    parts = []
    size = 0
    with path.open("rb") as stream:
        for body in iter(lambda: stream.read(PART_BYTES), b""):
            part = path.with_name(f"pair-records.part{len(parts):05d}")
            with part.open("xb") as output:
                output.write(body)
            parts.append([part.name, len(body), sha(body)])
            size += len(body)
            digest.update(body)
    require(parts and size == pin["bytes"] and digest.hexdigest() == pin["sha256"],
            "compact parts differ from the independently measured records")
    return dict(pair_records=pin, parts=parts)


def capture_inputs(root, plan):
    require(plan["readers"], "exact independently imported replay sources are required")
    for name, pin in plan["readers"].items():
        require(Path(name).name == name and name.endswith(".py"), "invalid staged reader name")
        pinned(root / name, pin)
    case = json.loads(pinned(root / "case.json", plan["case"]))
    native = json.loads((root / "result.json").read_bytes())
    saved = json.loads((root / "checkpoint.json").read_bytes())
    require(native["case"] == case and native["returncode"] == 0 and native["timed_out"] is False
            and saved["schema"] == "m2c-oblique-checkpoint-capture-v1" and saved["complete"] is True
            and saved["stdout_sha256"] == native["stdout_sha256"]
            and (saved["window"], saved["event_level"], saved["parent_sha256"])
                == (case["window"], case["event_level"], case["parent_sha256"]),
            "complete original native invocation and its checkpoint")
    checkpoint = pinned(root / "checkpoint.bin", saved["checkpoint"])
    parent = prior = None
    if plan["parent"] is not None:
        parent = pinned(root / "parent.bin", plan["parent"]["checkpoint"])
        prior = json.loads(pinned(root / "parent-review.json", plan["parent"]["review"]))
    require((sha(parent) if parent is not None else None) == case["parent_sha256"],
            "same reviewed parent for the native invocation")
    catalog = pinned(root / "catalog.txt", plan["catalog"])
    return native, saved, catalog, checkpoint, parent, prior


def replay_group(selections, *, compressed=False):
    """Review distinct, closed native captures and retain a separate compact stream for each."""
    selections = list(selections)
    roots = [root.resolve() for root, _ in selections]
    require(roots and len(roots) == len(set(roots)), "distinct capture directories")
    plans = [plan for _, plan in selections]
    workers, readers = plans[0]["workers"], plans[0]["readers"]
    require(all(plan["workers"] == workers and plan["readers"] == readers for plan in plans),
            "same pinned reviewer and review allocation")
    if len(roots) > 1:
        # Every selected trace uses this running source bundle. Check the
        # shared copy as well as each capture's own sealed reviewer files.
        running = Path(__file__).resolve().parent
        for name, identity in readers.items():
            require(Path(name).name == name and name.endswith(".py"), "invalid staged reader name")
            pinned(running / name, identity)
    captures = [capture_inputs(root, plan) for root, plan in selections]

    streams = []
    writers = []
    with ExitStack() as stack:
        for root, (native, _, catalog, checkpoint, parent, prior) in zip(roots, captures):
            if compressed:
                trace = root / "stdout.gz"
                require(file_pin(trace) == native["compression"], "different original compressed native trace")
                raw = stack.enter_context(gzip.open(trace, "rb"))
            else:
                raw = stack.enter_context((root / "stdout.raw").open("rb"))
            pair = root / "pair-records.gz"
            output = stack.enter_context(pair.open("xb"))
            writer = PairWriter(stack.enter_context(gzip.GzipFile(filename="", fileobj=output, mode="wb", mtime=0)))
            streams.append(checkpoint_snapshots(RawLines(raw), native, catalog, checkpoint, parent, prior,
                                                pair_writer=writer))
            writers.append((pair, writer))
        reports = measure_checkpoint_group(streams, workers)

    for (native, saved, *_), report, (pair, writer) in zip(captures, reports, writers):
        require(report["intervals"] == saved["intervals"]
                and report["checkpoint"]["sha256"] == saved["checkpoint"]["sha256"],
                "same complete native and independently measured endpoint")
        report.update(case=native["case"], raw_sha256=native["stdout_sha256"],
                      pair_records=writer.identity(pair, native))
    return [(report, split_pair_records(pair, report["pair_records"]))
            for report, (pair, _) in zip(reports, writers)]


def replay(root, plan):
    return replay_group([(root, plan)])[0]


def save_reports(root, report, parts):
    for name, body in (("pair-parts.json", parts), ("review.json", report)):
        with (root / name).open("x") as stream:
            json.dump(body, stream, sort_keys=True, indent=2, allow_nan=False)
            stream.write("\n")


def main(root=Path(".")):
    plan_bytes = (root / "review-plan.json").read_bytes()
    report = dict(schema=SCHEMA, passed=False, whole_C02=False, input_plan_sha256=sha(plan_bytes))
    parts = dict(pair_records=None, parts=[])
    start = time.monotonic()
    with (root / "review-stderr.txt").open("x") as errors:
        try:
            facts, parts = replay(root, json.loads(plan_bytes))
            report.update(facts, passed=True)
        except Exception as error:
            traceback.print_exc(file=errors)
            report.update(error_type=type(error).__name__, error=str(error))
    report["review_seconds"] = time.monotonic() - start
    save_reports(root, report, parts)


def main_group(roots, *, compressed=False):
    require(len(roots) >= 2 and len({root.resolve() for root in roots}) == len(roots),
            "at least two distinct staged checkpoint captures")
    plans = [(root / "review-plan.json").read_bytes() for root in roots]
    selections = [(root, json.loads(body)) for root, body in zip(roots, plans)]
    destination_names = ("review-stderr.txt", "pair-records.gz", "pair-parts.json", "review.json")
    require(all(not (root / name).exists() for root in roots for name in destination_names),
            "fresh group review destinations")
    start = time.monotonic()
    with ExitStack() as stack:
        errors = [stack.enter_context((root / "review-stderr.txt").open("x")) for root in roots]
        try:
            results = replay_group(selections, compressed=compressed)
            passed = True
        except Exception as error:
            for stream in errors:
                traceback.print_exc(file=stream)
            results = [(dict(error_type=type(error).__name__, error=str(error)),
                        dict(pair_records=None, parts=[])) for _ in roots]
            passed = False
    elapsed = time.monotonic() - start
    for root, plan, (facts, parts) in zip(roots, plans, results):
        report = dict(schema=SCHEMA, passed=passed, whole_C02=False, input_plan_sha256=sha(plan),
                      review_seconds=elapsed, **facts)
        save_reports(root, report, parts)
    return 0 if passed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", nargs="+", type=Path)
    parser.add_argument("--compressed", action="store_true")
    args = parser.parse_args()
    if args.group:
        raise SystemExit(main_group(args.group, compressed=args.compressed))
    require(not args.compressed, "compressed input requires a group of staged checkpoint captures")
    main()
