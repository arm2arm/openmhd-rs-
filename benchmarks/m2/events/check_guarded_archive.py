"""Join the four original P28 archives and audit the guarded clock and exposure."""
import argparse
from fractions import Fraction
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import review_guarded_area as area
import review_single_moving_site as census
from review_contact_path import require

ROOT = Path(__file__).resolve().parents[3] / "tests/reference"
WAVES = ROOT / "m2c_oblique_wave"
CLOCK = WAVES / "c02-guarded-clock-6e33c7c9c1"
BRANCHES = WAVES / "c02-p28-three-level-review-6373b4b620"
CASE = "p-28-1-012"


def digest(body):
    return hashlib.sha256(body).hexdigest()


def read_members(folder, expected, *names):
    raw = (folder / "evidence.tar.gz").read_bytes()
    require(digest(raw) == expected, "different evidence archive")
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
        # Read named regular files only, with no extraction to disk.
        members = [archive.getmember(name) for name in names]
        require(all(m.isfile() for m in members), "expected regular file")
        return [archive.extractfile(m).read() for m in members]


def inputs():
    path = CLOCK.name + "/p28/"
    selection, native, clock_review = read_members(
        CLOCK, "2e52d217efd906bbfcc0975b403ad914120a4fc56e21b6a13ccdb6b788ff080e",
        path + "review/stage/selection.json", path + "state/native.gz",
        path + "review/state/outputs/report.json")
    (branches,) = read_members(
        BRANCHES, "a7a2c26ceab914764010b44b42906cf70d787a60d5c57e7563ae1f22fea6ca9d",
        "review/state/outputs/report.json")
    (literal,) = read_members(
        ROOT / "m2_transient_face", "8b153e4b4f282ddb63362d667b6f6e90da4a6c49534c1341d760a527c153bc2e",
        CASE + "/literal.json")
    (reference,) = read_members(
        ROOT / "m2_transient_face_area", "50f07877842c7b59c834fcbadeb30cac850116ad3c94bb9e9a5d737b5435cf3c",
        CASE + "/area.json")
    summary = (CLOCK / "verification.json").read_bytes()
    require(digest(summary) == "f5444c88a7cac7e2b31d25d1962641c4a0d0ba578edbc274ef39435fe7381926",
            "different clock summary")
    previous = json.loads(summary)["independent"]
    plan = json.loads(clock_review)
    require(plan == previous["report"] and plan["planning_replay_passed"] is True
            and json.loads(selection)["case"] == CASE, "different guarded trajectory")
    pins = dict(plan["origins"], clock_replay=previous["workflow"])
    require(pins["selection_sha256"] == digest(selection), "selection")
    return dict(pins=pins, native=native, selection=selection, literal=literal,
                reference=reference, branches=branches, plan=plan)


def evaluate(inputs):
    selected = json.loads(inputs["selection"])
    with gzip.GzipFile(fileobj=io.BytesIO(inputs["native"])) as stream:
        clock = census.inspect(stream, selected["literal"], inputs["pins"])
    plan = inputs["plan"]
    # The native clock reader uses integer level keys. JSON uses strings.
    clock["schedules"] = {str(k): v for k, v in clock["schedules"].items()}
    require(clock["schedules"] == plan["schedules"]
            and clock["rounded_witnesses"] == plan["declared_components"], "schedule or census")
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        bodies = {"selection.json": inputs["selection"], "literal.json": inputs["literal"],
                  "clock.json": json.dumps(clock, sort_keys=True, allow_nan=False).encode(),
                  "area.json": inputs["reference"], "refinements.json": inputs["branches"]}
        for name, body in bodies.items():
            (folder / name).write_bytes(body)
        pins = {k: digest(v) for k, v in bodies.items()}
        (folder / "origins.json").write_text(json.dumps(dict(sha256=pins)))
        result = area.compare(folder)
    require(result["coupled_pair_gates_passed"] is True and result["area_and_coverage_passed"] is True,
            "paired exchange or integrated exposure")
    require(sum(c["face"] == result["face"] and c["tick"] == plan["de_tick"]
                for c in clock["components"]) == 1, "wrong transient witness")
    # Keep a portable, deterministic receipt. The complete endpoints and
    # interior witnesses are reconstructed every time from the four archives.
    return dict(case=CASE, faces=clock["faces"], components=clock["rounded_witnesses"],
                interior_births=sum(Fraction(c["endpoints"][0][0]) > 0 for c in clock["components"]),
                interior_deaths=sum(Fraction(c["endpoints"][1][1]) < 1 for c in clock["components"]),
                schedules=clock["schedules"], coverage_passed=clock["coverage_passed"],
                transient_tick=plan["de_tick"], exposure=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path)
    parser.add_argument("--check", type=Path)
    options = parser.parse_args()
    require(census.control()["passed"] and area.control()["passed"], "control")
    measured = evaluate(inputs())
    if options.check:
        require(json.loads(options.check.read_bytes()) == measured, "different archived result")
    if options.record:
        with options.record.open("x") as handle:
            json.dump(measured, handle, sort_keys=True, indent=2, allow_nan=False)
            handle.write("\n")
    print(measured["faces"], "faces,", measured["components"], "components,",
          measured["interior_births"], "births,", measured["interior_deaths"], "retirements")
    for level, row in measured["exposure"]["levels"].items():
        print(level, float(Fraction(row["scaled_error_upper"])), row["relative_area_passed"])


if __name__ == "__main__":
    main()

