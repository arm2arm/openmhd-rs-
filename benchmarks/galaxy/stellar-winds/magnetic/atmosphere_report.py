"""Verify the binding to the sampled disc and preserve a rejected site budget."""

import json
import re

from graded_controls import HERE, digest, require
from layered_report import verify


ROOT = HERE / "layered"


def read(prefix, revision, exe, test):
    sample = verify(json.loads((ROOT / "sample.json").read_bytes()))
    data = json.loads((ROOT / (prefix + "-budget.json")).read_bytes())
    pre, run = data["build"], data["sites"]
    for record, field, job in ((pre, "pilot", "laycostpre" + revision[:7] + "-build"),
                               (run, "cost", "laycost" + revision[:7] + "-atmosphere")):
        script = (ROOT / (prefix + "-" + field + ".sh")).read_bytes()
        require(record["workflow"] == "oc3-" + job + ".1", job)
        require(digest(script) + "  solver" in record["receipt"].splitlines(), field)
        require(exe + "  budget" in record["progress"].splitlines(), field)
    require(pre["status"] == "finished" and pre["receipt"].splitlines()[-1] == "status 0"
            and pre["progress"].splitlines()[-1] == "verified"
            and revision in pre["progress"].splitlines() and test + ": test" in pre["progress"], "preflight")
    output = run["progress"]
    require("test " + test + " ..." in output, "selected test")
    for field in ("bodies", "gas"):
        require("OPENMHD_LAYERED_" + field.upper() + " " + sample[field + "_sha256"] in output, field)
    counts = dict(re.findall(r"^(\w+) (\d+)$", output, re.MULTILINE))
    require(counts["disc_sites"] == sample["disc_sites"], "disc count")
    return run, {k: int(v) for k, v in counts.items()}


def rejected(record, counts):
    require(record["status"] == "failed" and record["receipt"].splitlines()[-1] == "status 101"
            and 'REJECT Limit("atmospheric sites", 999999)' in record["progress"].splitlines()
            and "test result: FAILED. 0 passed; 1 failed;" in record["progress"]
            and "SITES ONLY" not in record["progress"] and "atmosphere_sha256" not in record["progress"]
            and counts["atmospheric_points_retained"] == 999_999, "budget refusal")


def first():
    record, counts = read("first", "06aba4ff6bd5059b89ddc00c56ce7d5720ac9701",
                          "c262ef978f7e04e543eb2dc95670a3861120655150a85d9cb0084636cefff131",
                          "models::graded::readiness::layered_atmosphere_budget")
    rejected(record, counts)
    small, total = counts["below_half_original_mass_target"], counts["disc_sites"]
    print(f"Of {total:,} disc sites, {small:,} ({small/total:.2%}) are below half the original mass target.")
    print("The original sizing rule stopped at 999,999 atmospheric sites. The fill was incomplete.")


if __name__ == "__main__":
    first()
