"""Replay a captured C02 checkpoint window in its original REANA workspace."""

from contextlib import ExitStack
import gzip
import hashlib
import json
from pathlib import Path
import time
import traceback

from checkpoint_pair_data import PairWriter
from evolution_inputs import sha
from review_checkpoint_window import SCHEMA, measure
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


def replay(root, plan):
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
    pair = root / "pair-records.gz"
    with ExitStack() as stack:
        raw = stack.enter_context((root / "stdout.raw").open("rb"))
        output = stack.enter_context(pair.open("xb"))
        writer = PairWriter(stack.enter_context(gzip.GzipFile(filename="", fileobj=output, mode="wb", mtime=0)))
        report = measure(RawLines(raw), native, catalog, checkpoint, plan["workers"], parent, prior,
                         pair_writer=writer)
    require(report["intervals"] == saved["intervals"] and report["checkpoint"]["sha256"] == saved["checkpoint"]["sha256"],
            "same complete native and independently measured endpoint")
    report["pair_records"] = writer.identity(pair, native)
    parts = split_pair_records(pair, report["pair_records"])
    return dict(report, case=case, raw_sha256=native["stdout_sha256"]), parts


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
    for name, body in (("pair-parts.json", parts), ("review.json", report)):
        with (root / name).open("x") as stream:
            json.dump(body, stream, sort_keys=True, indent=2, allow_nan=False)
            stream.write("\n")


if __name__ == "__main__":
    main()
