"""Verify C02 reproduction and all four C03 restart charts on one Rust build."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import tarfile
import tempfile
import math

from reduce import (ROOT, MOTIONS, PhysicalReview, build_info, digest, outputs, projected_model,
                    read, read_physics, require, unpack)
from review_evolution import initial_scales

ARCHIVE = ROOT / "tests/reference/m2c_c03_initial/c03-campaign-20261208-a02/evidence.tar.gz"
LIBM = "b5970fa979ca23d5ec0a8020b8e9dd28673e86efc0b8e7d1e3929dc28495a0fa"


def unpacked(path):
    body = gzip.decompress(path.read_bytes())
    return hashlib.sha256(body).hexdigest()


def case_outputs(folder, parent, program, output):
    out, uid = outputs(folder)
    result = read(out / output)
    require(result["parent"] == parent["parent"] and result["libm"] == LIBM
            and result["source"] == parent["source"]
            and result.get("binary", result.get("binary_sha256")) == program
            and unpacked(folder / "stage/runtime.gz") == LIBM, "one build and pinned runtime")
    return out, uid, result


def waves(root, archive, parent, program):
    entries = {}
    for member in archive.getnames():
        if not member.startswith("phase0-1/identity/") or not member.endswith("/identity.json"):
            continue
        key = member.split("/")[2]
        case = json.load(archive.extractfile(member.replace("/identity.json", "/case.json")))
        prior = json.load(archive.extractfile(member))
        folder = root / ("fit-wave-" + key)
        out, uid, result = case_outputs(folder, parent, program, "identity.json")
        require(case["args"] == prior["args"] == result["args"] and prior["identical"]
                and digest(folder / "stage/catalog.txt") == case["catalog_sha256"] == result["catalog"]
                and unpacked(folder / "stage/wave.gz") == program, "original wave input")
        observed = unpacked(out / "wave-output.gz")
        require(observed == result["observed"] and prior["archived_stdout_sha256"] == result["expected"],
                "verified native wave output")
        entries[key] = dict(workflow=uid, expected=result["expected"], observed=observed,
                            passed=result["status"] == 0 and result["expected"] == observed)
    require(len(entries) == 8, "eight wave identities")
    return entries


class ControlReview(PhysicalReview):
    """Reuse the reviewed initial totals only after a byte-identical initial export."""

    def __init__(self, archived, initial_hash):
        case = archived["case"]
        old = archived["stitched"]["physical"]
        init = old["initial"]
        self.initial_pin = archived["initial"]
        require(old["passed"] and init["sha256"] == self.initial_pin["sha256"] == initial_hash,
                "identical reviewed initial data")
        self.gamma, _, self.field_scale, *self.mean = projected_model(case["fixture"])
        self.motion = MOTIONS[case["motion"]][0]
        self.initial = {k: v for k, v in archived["initial_review"].items() if k != "conserved_totals"}
        self.totals = archived["initial_review"]["conserved_totals"]
        self.scales = initial_scales(self.totals)
        require(init["totals"] == self.totals and init["scales"] == list(self.scales),
                "reviewed totals and scales")
        self.endpoint = None
        self.stages = {k: math.inf if k.startswith("minimum_") else 0 for k in old["stages"]}
        self.stages["final_shorter_step"] = False


def restarts(root, archive, parent):
    entries = {}
    controls = json.load(archive.extractfile("phase0-1/controls/controls.json"))
    for item in controls["records"]:
        key = item["fixture"], item["motion"]
        require(key not in entries, "one control per fixture and motion")
        entries[key] = item
    verified, flags = {}, set()
    for folder in sorted(root.glob("preserve-*")):
        out, uid, result = case_outputs(folder, parent, parent["binary_sha256"], "control-result.json")
        key = result["fixture"], result["motion"]
        old = entries.pop(key)
        require(old["case"]["targets"] == result["targets"] and old["case"]["end"] == result["end"]
                and unpacked(folder / "stage/driver.gz") == parent["binary_sha256"], "control binding")
        shock = result["targets"] == "-"
        if not shock:
            require(unpacked(folder / "stage/target.gz") == result["targets"].split(":")[1],
                    "original midpoint file")
        flag = result.get("flag", "--cartesian-mass-frame-v1")
        flags.add(flag)
        if flag in ("--cartesian-centered-hlld-v1", "--cartesian-drift-hlld-v1"):
            reference = "--cartesian-slip-hlld-v1"
            identical = True if shock and result["motion"] != "rigid-rest" else None
        elif flag == "--cartesian-slip-hlld-v1":
            reference = "--cartesian-guide-hlld-v1"
            identical = True if shock and result["motion"] != "rigid-rest" else None
        elif flag == "--cartesian-guide-hlld-v1":
            reference = "--cartesian-resolved-hlld-v1"
            identical = result["fixture"] != "periodic-blast-v1"
        elif flag == "--cartesian-resolved-hlld-v1":
            reference = "--cartesian-cold-hlld-v1"
            identical = False if not shock else None
        elif flag == "--cartesian-cold-hlld-v1":
            reference = "--cartesian-mass-frame-v1"
            identical = True if not shock else None
            if result["fixture"] == "periodic-blast-v1":
                identical = False
        else:
            require(flag == "--cartesian-mass-frame-v1", "supported checkpoint profile")
            reference = "--cartesian-adaptive-hlld-v1"
            identical = shock
        calls = result["commands"]
        passed = result["restart_passed"] and len(calls) == 8
        if passed:
            first, baseline, adaptive, full, start, wrong, end, direct = calls
            passed = (first["stdout"] == old["initial"]["sha256"]
                      and baseline["stdout"] == old["trace"]["sha256"]
                      and all(c["status"] == 0 for i, c in enumerate(calls) if i != 5)
                      and wrong["status"] != 0 and "different C03 evolution case" in wrong["stderr"]
                      and unpacked(out / "direct.gz") == direct["stdout"] == full["stdout"]
                      and all(c["args"][1] == flag for c in (full, start, end, direct))
                      and adaptive["args"][1] == wrong["args"][1] == reference
                      and (identical is None or result["same_solution"] == identical))
        stages = None
        if passed:
            with tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                require(unpack(out / "direct.gz", work / "stitched.txt") == direct["stdout"],
                        "direct trace for stage checks")
                case = dict(old["case"], flag=flag, program_sha256=parent["binary_sha256"])
                review = read_physics(work, case, None, ControlReview(old, first["stdout"]))
                stages = review["stages"]
                passed = review["passed"] and stages["count"] == 8
        verified[folder.name] = dict(workflow=uid, stages=stages, initial_match=result.get("initial_match"),
                                     baseline_match=result.get("baseline_match"),
                                     restart_match=result["restart_passed"],
                                     same_solution=result.get("same_solution"),
                                     checkpoint=result.get("checkpoint_sha256"), passed=passed)
    require(not entries and len(verified) == 16, "four fixtures by four charts")
    require(len(flags) == 1, "same checkpoint profile in all charts")
    return verified, flags.pop()


def verify(root):
    build = build_info(root / "compatible")
    meta = read(root / "compatible/state/outputs/outputs/build.json")
    program = meta["wave"]["binary_sha256"]
    require(unpacked(root / "compatible/stage/math.gz") == meta["math_sha256"] == LIBM and unpacked(
        root / "compatible/state/outputs/outputs/wave.gz") == program, "math and wave driver hashes")
    with tarfile.open(ARCHIVE) as archive:
        wave = waves(root, archive, build, program)
        controls, flag = restarts(root, archive, build)
    all_cases = [*wave.values(), *controls.values()]
    require(len({case["workflow"] for case in all_cases}) == 24, "separate workflows")
    return dict(schema="openmhd-c03-recovery-prerequisites-v1", build=build, flag=flag, wave_sha256=program,
                archive_sha256=digest(ARCHIVE), libm_sha256=LIBM, waves=wave, controls=controls,
                passed=all(row["passed"] for row in all_cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    result = verify(parser.parse_args().campaign)
    print(json.dumps(result, indent=2, allow_nan=False))
    if not result["passed"]:
        raise SystemExit(1)
