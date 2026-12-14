"""One-time transition for the rounded B01 checkpoint series after window 36."""
from dataclasses import dataclass
import json
from typing import Optional

from translated_cover import (LEGACY, MODULE, QUALIFICATION, TRANSLATED, WAVES, file_pin, pin,
                              qualified_reader, require, sha)

PRIOR = "c02-b01-translated-cover-20261207"
INPUTS = "e2ca1ed08c42dd2f109f0c781096ab11b14e85c334ae44e123b197f54ad9e845"
REPLAYS = "d02fc79c515ba650249d9ffafe8e510fd65c9d7ba3185829ec4c65b4eaaf319c"
PROFILE = "974777e5f875e27863a527b05c9428596da94f233476f05683072f34ca510353"
OLD = dict(bytes=12408, sha256=LEGACY)
NEW = dict(bytes=12671, sha256=TRANSLATED)


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def resume_args(wave, boost):
    return ["metric-event-split-resolved-limiters-resume", wave, "catalog.txt", "4", "128", "8",
            str(boost), "parent.bin", "checkpoint.bin"]


def qualification(proof):
    """Match the six archived review plans, including all their other readers."""
    inputs = (proof / "inputs.json").read_bytes()
    replays = (proof / "replays.json").read_bytes()
    require(sha(inputs) == INPUTS and sha(replays) == REPLAYS, "unknown window-36 evidence")
    source, results = json.loads(inputs), json.loads(replays)
    profile = source["common"]
    require(sha(encode(profile)) == PROFILE and len(results) == 6, "six window-36 replays")
    for wave in WAVES:
        for i in range(3):
            label = f"{wave}-{i}"
            record = results[label]
            parent = source["parents"][label]
            case = dict(profile["case"], wave=wave, boost=i, window=36, args=resume_args(wave, i),
                        parent_sha256=parent["checkpoint"]["sha256"])
            plan = dict(profile["plan"], case=pin(encode(case)), parent=parent, workers=12 if i == 2 else 8)
            require(record["label"] == label and record["original"]["passed"] is True
                    and record["original"]["plan"] == pin(encode(plan))
                    and record["workers"] == plan["workers"] and record["native_executed"] is False
                    and record["previous"] == plan["readers"][MODULE] == OLD and record["candidate"] == NEW
                    and record["intervals"] == (256 if i == 1 else 257), "original replay profile " + label)
    return qualified_reader(proof.parent / PRIOR)


def lineage(first_window):
    return dict(first_window=first_window, qualification=QUALIFICATION, inputs=INPUTS,
                replays=REPLAYS, previous=OLD, replacement=NEW)


def check_profile(case, plan, wave, boost, window):
    """Only parent receipts, window, wave, boost and the recorded handoff may vary."""
    require(case["window"] == window and case["wave"] == wave and case["boost"] == boost
            and case["args"] == resume_args(wave, boost)
            and case["parent_sha256"] == plan["parent"]["checkpoint"]["sha256"]
            and plan["case"] == pin(encode(case))
            and type(plan["workers"]) is int and plan["workers"] == (12 if boost == 2 else 8),
            "unchanged B01 frame and review workers")
    fixed_case = {k: v for k, v in case.items() if k not in ("args", "wave", "boost", "window", "parent_sha256")}
    fixed_plan = {k: v for k, v in plan.items() if k not in ("case", "workers", "parent", "translated_cover")}
    fixed_plan["readers"] = {**plan["readers"], MODULE: OLD}
    require(sha(encode(dict(case=fixed_case, plan=fixed_plan))) == PROFILE, "unchanged window-36 profile")


def select_cover(proof, frames, plans, wave, window):
    require(wave in WAVES and len(frames) == len(plans) == 3 and window >= 36, "reviewed window 36 or later")
    if proof is not None:
        candidate = qualification(proof)
        receipt = lineage(window + 1)
        expected = OLD
    else:
        first = plans[0].get("translated_cover", {}).get("first_window")
        require(type(first) is int and 37 <= first <= window, "translated cover start window")
        candidate = None
        receipt = lineage(first)
        expected = NEW
    for boost, ((stage, _, review, _, _), plan) in enumerate(zip(frames, plans)):
        require(("translated_cover" not in plan if candidate else plan.get("translated_cover") == receipt)
                and plan["readers"][MODULE] == file_pin(stage / "inputs" / MODULE) == expected,
                "same qualified cover in all three frames")
        check_profile(review["case"], plan, wave, boost, window)
    return Cover(receipt, candidate)


@dataclass(frozen=True)
class Cover:
    receipt: dict
    candidate: Optional[bytes]

    def stage(self, inputs, plan):
        """Only overwrite the copy in the new, unsubmitted stage."""
        candidate, receipt = self.candidate, self.receipt
        path = inputs / MODULE
        if candidate is not None:
            require(file_pin(path) == OLD and pin(candidate) == NEW, "verified reader transition")
            path.write_bytes(candidate)
            plan["readers"][MODULE] = NEW
            plan["translated_cover"] = receipt
        require(plan["translated_cover"] == receipt and plan["readers"][MODULE] == file_pin(path) == NEW,
                "qualified translated reader staged")
