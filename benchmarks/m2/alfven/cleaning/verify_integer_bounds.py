"""Recheck the timing reductions, original build pins and complete W44 links."""
import gzip
import hashlib
import json
import math
from pathlib import Path
from statistics import median

from replay import BINARY, SOURCE, identity, require, sha


ROOT = Path(__file__).resolve().parents[4]/"tests/reference/m2c_oblique_wave"
RECORDS = ROOT/"b01-integer-bounds-20261215"
WAVE = ROOT/"b01-cleaning-w44-20261215"/"44"
LABELS = ["standing-0", "standing-2", "travelling-0", "travelling-2"]
PINS = {"base": "1b0d2733ec5b81f881d4d03d7c879a5015585cd0",
        "candidate": "313704144556e3a55f8068c5b3e630fa7da1906f"}


def load(path):
    return json.loads(path.read_bytes())


def signature(state, hashes):
    require(identity(state) == (SOURCE, BINARY), "signed W44 input")
    h = hashlib.sha256()
    for block in (state[:64], bytes.fromhex(hashes["fingerprint"]), state[96:104],
                  bytes.fromhex(hashes["binary"]), state[136:-32]):
        h.update(block)
    h.update(h.digest())
    return h.hexdigest()


def timing(row, order):
    trials = row["trials"]
    require(row["passed"] is True and [r["build"] for r in trials] == order
            and all(math.isfinite(r["seconds"]) and r["seconds"] > 0 for r in trials), "trial order or time")
    times = {key: median(r["seconds"] for r in trials if r["build"] == key) for key in PINS}
    require(row.get("medians", times) == times and row["ratio"] == times["candidate"]/times["base"],
            "paired timing")
    return row["ratio"]


def verify():
    steps = load(RECORDS/"steps.json")
    windows = load(RECORDS/"windows.json")
    receipt = load(RECORDS/"verification.json")
    cases = load(WAVE/"cases.json")
    require({k: v["source"] for k, v in steps["builds"].items()} == PINS
            and {k: v["revision"] for k, v in windows["builds"].items()} == PINS, "build sources")
    require(len(steps["records"]) == len(windows["records"]) == len(LABELS), "paired inventory")
    for record, item, label in zip(steps["records"], windows["records"], LABELS, strict=True):
        step, frame, probe = record["record"], item["frame"], item["probe"]
        wave, boost = label.split("-")
        case = cases[label]
        require(record["label"] == frame["label"] == probe["label"] == label
                and frame["reference"] == case and probe["input"] == case["parent"]
                and step["catalog"] == case["catalog"], "registered frame")
        require(step["args"] == ["metric-event-split-resolved-limiters-step", wave, "catalog.txt",
                                 "4", "128", "8", boost], "step command")
        timing(step, ["base", "candidate", "candidate", "base"]*2)
        require(len({r["sha256"] for r in step["trials"]}) == 1
                and all(r["status"] == 0 and r["size"] > 0 and r["counts"] ==
                        {"EVENT_STEP": 1, "EVENT_STAGE predictor": 1, "EVENT_STAGE corrector": 1}
                        for r in step["trials"]), "raw step mismatch")
        timing(frame, list(PINS) if boost == "0" else list(reversed(PINS)))
        history = gzip.decompress((ROOT/"b01-origins-w44-20261215"/(label+".bin.gz")).read_bytes())
        require(len(history) == 82500*5, "opening and terminal archive")
        original = json.loads(gzip.decompress((WAVE/(label+"-svd.json.gz")).read_bytes()))
        for trial in frame["trials"]:
            build, hashes = trial["build"], trial["hashes"]
            control = probe["builds"][build]
            require(control["matched"] is True and control["parent"] == hashes["parent"]
                    and control["fingerprint"] == hashes["fingerprint"]
                    and step["binaries"][build] == steps["builds"][build]["binary"]
                    and windows["builds"][build]["binary"] == control["binary"] == hashes["binary"],
                    "executable or probe")
            require(hashes["comparison_native"] == case["native"]
                    and hashes["comparison_checkpoint"] == case["checkpoint"]
                    and hashes["predictors"] == frame["predictors"] == original["record"]["hashes"]["predictors"],
                    "accepted or predicted trajectory")
            for key, state in (("parent", history[-165000:-82500]), ("checkpoint", history[-82500:])):
                require(sha(state) == case[key] and signature(state, hashes) == hashes[key],
                        "different physical checkpoint")
    for data, key in ((steps, "record"), (windows, "frame")):
        ratio = math.exp(math.fsum(math.log(r[key]["ratio"]) for r in data["records"])/len(LABELS))
        require(math.isclose(data["ratio"], ratio, rel_tol=2e-15), "geometric mean")
    failed = receipt["failed_migrations"]
    require(set(failed) == set(LABELS) and all(f["status"] == "failed" and f["steps"] == 0
            and f["reason"] == "3D restart derived-state mismatch" for f in failed.values()),
            "missing cross-runtime failures")
    require(receipt["passed_cross_runtime"] is False and receipt["changed_live_solver"] is False,
            "unsupported scope")
    return steps["ratio"], windows["ratio"]


if __name__ == "__main__":
    print("Candidate / baseline ratios", *verify())
