"""Report merged work by UTC week since adoption, keeping throughput and CI separate."""
import argparse
import csv
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

from latency import ci_table, read, require, seconds

HERE = Path(__file__).parent
START = "2026-12-20T18:23:37Z"
FIELDS = ("opened_utc", "final_ci_utc", "green_utc", "merged_utc")


def rows(path):
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def costs(batch):
    result = []
    jobs, prs, heads = set(), set(), set()
    for r in batch:
        pr = int(r["pr"])
        head = r["head"]
        require(0 < pr and pr not in prs and head not in heads, "duplicate PR or head")
        require(head == bytes.fromhex(head).hex() and len(head) == 40, "head SHA")
        heads.add(head)
        prs.add(pr)
        require(r["serial_run"].isdigit(), "serial workflow")
        for run in filter(None, (r["serial_run"], r["mpi_run"])):
            require(run.isdigit() and int(run) > 0 and int(run) not in jobs, "workflow census")
            jobs.add(int(run))
        a, b, c, d = (seconds(r[k]) for k in FIELDS)
        require(a <= b < c <= d, "CI chronology")
        result.append((d-a, c-b, d-c))
    if not result:
        return ["—"]*3
    return [f"{median(col)/60:.1f}" for col in zip(*result)]


def outcomes(batch, audits):
    """Deduplicate by described outcome, never by test, job, rank or commit count."""
    merged = {r["pr"]: r for r in batch}
    ids = set()
    counts = dict(solver=0, criterion=0)
    fixes = []
    for r in audits:
        require(r["pr"] in merged and r["kind"] in counts, "unmerged outcome or kind")
        key = r["kind"], r["outcome"]
        require(r["outcome"] and key not in ids, "duplicate outcome")
        ids.add(key)
        require(r["evidence"].strip() and r["scope"].strip(), "missing evidence or scope")
        counts[r["kind"]] += 1
        found, checked = r["failed_utc"], r["verified_utc"]
        if found or checked:
            require(found and checked, "missing failure or verification date")
            a, b = seconds(found), seconds(checked)
            require(a <= b <= seconds(merged[r["pr"]]["merged_utc"]), "verification chronology")
            fixes.append((r["outcome"], (b-a)/3600))
    return counts, fixes


def selected(reviews, audits, first, last):
    """Assign the whole attempt to its integration week, even when opened earlier."""
    batch = [r for r in reviews if first <= seconds(r["merged_utc"]) < last]
    ids = {r["pr"] for r in batch}
    notes = [r for r in audits if r["pr"] in ids]
    counts, fixes = outcomes(batch, notes)
    return batch, counts, fixes


def report(reviews, audits, as_of):
    baseline = read("reviews")
    ci_table(baseline)
    costs(reviews)
    outcomes(reviews, audits)
    origin, until = seconds(START), seconds(as_of)
    require(until > origin and all(origin <= seconds(r["merged_utc"]) < until
                                   for r in reviews), "integration outside observation period")
    lines = ["| UTC sample | Merged | Open to merge | Final CI | After CI | Solver | Criteria |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    def add(label, sample, counts=None):
        events = ["—", "—"] if counts is None else [str(counts[k]) for k in ("solver", "criterion")]
        lines.append("| " + " | ".join([label, str(len(sample)), *costs(sample), *events]) + " |")

    add("16–20 Dec, #251–310", baseline)
    add("Earlier subset, #251–289", baseline[:39])
    notes = []
    for first in range(origin, until, 7*86400):
        last = min(first+7*86400, until)
        batch, counts, fixes = selected(reviews, audits, first, last)
        stamp = datetime.fromtimestamp(first, timezone.utc).strftime("%Y-%m-%d")
        add(stamp + (" (partial)" if last-first < 7*86400 else ""), batch, counts)
        for label, hours in fixes:
            notes.append(f"- {label} took {hours:.2f} h from recorded failure to verification.")
    if not notes:
        notes.append("No paired failure and verification times were recorded in this sample.")
    return "\n".join([*lines, "", *notes])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--until", required=True, help="exclusive UTC cutoff in ISO format ending in Z")
    parser.add_argument("--reviews", type=Path, default=HERE / "engineering/reviews.csv")
    parser.add_argument("--outcomes", type=Path, default=HERE / "engineering/outcomes.csv")
    args = parser.parse_args()
    print(report(rows(args.reviews), rows(args.outcomes), args.until))
