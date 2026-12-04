"""Capture the native C02 trace and its restart sidecar from one frozen workflow."""

import json
from pathlib import Path

from run import digest, main as run_native


SCHEMA = "m2c-oblique-checkpoint-capture-v1"
PROFILE = "m2c-oblique-metric-event-checkpoint-v1"
RESOLVED_FACE_RESUME = "metric-event-split-resolved-face-resume"
SPLIT_PROFILES = {
    "metric-event-split-boost-checkpoint": "m2c-oblique-metric-split-boost-checkpoint-v1",
    "metric-event-split-resolved-face-checkpoint": "m2c-oblique-metric-split-resolved-face-checkpoint-v1",
    RESOLVED_FACE_RESUME: "m2c-oblique-metric-split-resolved-face-checkpoint-v1",
}
CHECKPOINT = "checkpoint.bin"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_inputs(case):
    window, level = case["window"], case["event_level"]
    require(type(window) is int and window > 0 and level in (8, 9, 10)
            and case["wave"] in ("travelling", "standing"), "selected metric wave window")
    first = window == 1
    mode = "metric-event-checkpoint" if first else "metric-event-resume"
    if case["args"] and case["args"][0] in SPLIT_PROFILES:
        mode = case["args"][0]
        require((case["n"], case["mesh"], case["motion"], level,
                 case["cap_count"], case["threads"]) == (8, "regular", "deforming", 8, 128, 4)
                and first == (mode != RESOLVED_FACE_RESUME)
                and type(case.get("boost")) is int and case["boost"] in (0, 1, 2),
                "registered split B01 window")
    elif "boost" in case:
        require(first and type(case["boost"]) is int and case["boost"] in (1, 2),
                "registered first-window B01 boost")
        mode = "metric-event-boost-checkpoint"
    command = [mode, case["wave"], "catalog.txt", str(case["threads"]), str(case["cap_count"]), str(level)]
    if "boost" in case:
        command.append(str(case["boost"]))
    parent = Path("parent.bin")
    if first:
        require(case.get("parent_sha256") is None and not parent.exists(), "first window has no parent")
    else:
        require(digest(parent.read_bytes()) == case["parent_sha256"], "same staged parent checkpoint")
        command.append(parent.name)
    require(case["args"] == command + [CHECKPOINT], "same declared metric-window invocation")
    require(digest(Path("catalog.txt").read_bytes()) == case["catalog_sha256"]
            and digest(Path("run.py").read_bytes()) == case["runner"], "original motion catalog and native runner")
    require(not Path(CHECKPOINT).exists() and not Path("checkpoint.json").exists(), "fresh checkpoint destination")


def capture(case, native):
    require(native["case"] == case, "same captured native invocation")
    report = dict(schema=SCHEMA, window=case["window"], event_level=case["event_level"],
                  parent_sha256=case.get("parent_sha256"), stdout_sha256=native["stdout_sha256"],
                  complete=False)
    target = Path(CHECKPOINT)
    data = target.read_bytes() if target.is_file() else None
    pin = dict(bytes=len(data), sha256=digest(data)) if data is not None else None
    counts = native["counts"]
    args = case.get("args")
    split_profile = SPLIT_PROFILES.get(args[0]) if args else None
    profile = split_profile or PROFILE
    steps = counts.get("EVENT_STEP", 0)
    if native["returncode"] != 0 or native["timed_out"] is not False:
        reason = "native_return"
    elif (counts.get(profile) != 1 or (split_profile is not None and counts.get("SPLIT_TRANSLATION") != 1)
          or counts.get("EVENT_WINDOW_BEGIN") != 1 or counts.get("CLOCK") != 1
          or counts.get("EVENT_PLAN") != 1 or counts.get("EVENT_LEVEL") != 3
          or counts.get("EVENT_WINDOW_END") != 1 or counts.get("EVENT_CHECKPOINT") != 1
          or steps < 1 << case["event_level"] or counts.get("EVENT_STAGE") != 2 * steps
          or counts.get("SNAPSHOT") != steps + 1 or counts.get("END_SNAPSHOT") != steps + 1
          or counts.get("CELL") != case["n"] ** 3 * (steps + 1)):
        reason = "incomplete_trace"
    elif pin is None or pin["bytes"] < 64:
        reason = "missing_checkpoint"
    else:
        with Path("stdout.raw").open("rb") as stream:
            end = stream.seek(0, 2)
            stream.seek(max(0, end - 256))
            footer = stream.read().splitlines(keepends=True)
        suffix = f"EVENT_CHECKPOINT {case['window']} {pin['bytes']} {pin['sha256']}\n".encode()
        if len(footer) < 2 or not footer[-2].startswith(f"EVENT_WINDOW_END {steps} ".encode()) or footer[-1] != suffix:
            reason = "checkpoint_footer"
        else:
            report.update(complete=True, intervals=steps, checkpoint=pin)
            return report
    report.update(reason=reason, retained_checkpoint=pin)
    return report


def main():
    case = json.loads(Path("case.json").read_bytes())
    verify_inputs(case)
    run_native()
    report = capture(case, json.loads(Path("result.json").read_bytes()))
    with Path("checkpoint.json").open("x") as stream:
        json.dump(report, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
