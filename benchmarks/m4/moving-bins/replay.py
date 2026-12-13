"""Replay archived numerical data and cross-check the cluster summaries offline."""
import gzip
from pathlib import Path
import zipfile

import archive
import profile as compression
import review_blob
import review_irregular
import review_planar
from review import read, require

ROOT = Path(__file__).resolve().parents[3] / "tests/reference/m4_moving_bins"


def bound(directory, name, build):
    result = read(directory/name)
    receipt = read(directory/"checks.json")[build]
    require(result["passed"] and result["source"].startswith(directory.name)
            and result["source"] == receipt["source"] and result["parent"] == receipt["workflow"]
            and not receipt["tests"]["failed"], f"build mismatch in {directory.name}/{name}")
    return result


def ranks(directory, revision):
    report = read(directory/"newton-1728.json")
    expected = {(q, m) for q in ("gas", "wave") for m in ("mixed", "equal")}
    require(report["revision"] == revision and len(report["cases"]) == 4, "Newton run identity")
    for case in report["cases"]:
        expected.remove((case["problem"], case["mode"]))
        mixed = case["mode"] == "mixed"
        sweeps = {"direct":8 if mixed else 4}
        if mixed:
            sweeps.update(prefix=2, restart=6)
            require(case["restart"]["checkpoint"] == case["direct"]["checkpoint"],
                    "changed endpoint after resumption")
        for stage, count in sweeps.items():
            r = case[stage]
            prefix = stage == "prefix"
            require(r["ranks"] == (4 if prefix else 96) and r["ranks"]*r["threads"] == 96
                    and r["same_as_serial"] and (r["pending"] > 0) == prefix
                    and r["pressure"] > 0 and 0 <= r["budget"] <= 1e-10
                    and 0 <= r["gcl"] <= 1e-12 and r["work"] == 1536*count
                    and 0 < r["work_range"][0] <= r["work"]/r["ranks"] <= r["work_range"][1]
                    and r["received"] > 0, "rank work and equality")
    require(not expected, "missing rank comparison")
    print("Newton summary agrees on four endpoints and both pending restarts")


def main():
    first = ROOT/"de9d7a3a59"
    archive.replay(first, "short")
    history = read(first/"short.json")
    require(not history["passed"] and [k for k, v in history["tests"].items() if not v]
            == ["free-deep-rest-8"], "original four-level failure missing")

    earlier, current = ROOT/"dd981fad88", ROOT/"330acffa06"
    archive.replay(current, "refine")
    a, b = [bound(d, "refine.json", "motion-release") for d in (earlier, current)]
    require(a["pairs"] == b["pairs"] and a["tests"] == b["tests"]
            and {k:v["trace"] for k, v in a["cases"].items()} ==
                {k:v["trace"] for k, v in b["cases"].items()}, "changed physical stream")
    with zipfile.ZipFile(current/"traces.zip") as data:
        raw = gzip.decompress(data.read("cfl-auto-rest-1.gz"))
    require(archive.compare(read(current/"profile.json"), compression.from_trace(b, raw)),
            "changed density or volume profile")

    gravity = []
    for source in (earlier, current):
        review_blob.replay(source/"gravity.json")
        g = bound(source, "gravity.json", "motion-release")
        gravity.append({k:{field:v for field, v in row.items()
                           if field not in ("trace", "workflow", "checkpoint")}
                        for k, row in g["cases"].items()})
    require(gravity[0] == gravity[1], "changed gravity measurements")
    ranks(current, b["source"])

    irregular, gas = ROOT/"d3ab12e5b1", ROOT/"2a65959a15"
    bound(irregular, "irregular.json", "motion-build")
    review_irregular.replay(irregular)
    bound(gas, "planar.json", "motion-build")
    review_planar.replay(gas)
    bridge = read(ROOT/"f5168c3f6d/checks.json")["motion-build"]
    selector = "event::mixed_clocks_bracket_a_reviewed_synchronous_interval"
    require(bridge["source"].startswith("f5168c3f6d")
            and bridge["tests"] == dict(passed=1, failed=0, ignored=0)
            and all(c["status"] == 0 for c in bridge["commands"])
            and any(selector in c["command"] for c in bridge["commands"]), "clock switch receipt")
    print("All current replay checks passed. The earlier failed test is preserved.")


if __name__ == "__main__":
    main()
