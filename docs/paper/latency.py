"""Reproduce the elapsed-time findings from the redacted 20 December snapshot."""
import csv
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
DIGESTS = {
    "assistant.csv": "0b4f7719a0e40c98e3a8e542def27cb0d3dc0d6cb9d86a005728aa2c2b51270b",
    "gas.csv": "dc8dbe5cd9500172c7b628b506660c739a52aa566222cfb03b4041fef52fc1a6",
    "recovery.csv": "4b7f5bbe31db6764ba47654a01c9f47924cd0fbf745de5f4609f1cdbb0b509a1",
    "reviews.csv": "2edf1e84d871d175d529dbf0565cf5cf920392d5885830f378f62661859acb87",
    "waves.csv": "c44a787b0c5b938174eaeca3c02841ffa0702d3fe2ff5c60360e2209dd1f75dc",
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def read(name):
    file = HERE / "latency" / (name + ".csv")
    require(sha256(file.read_bytes()).hexdigest() == DIGESTS[file.name], file.name)
    with file.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def seconds(value):
    return int(datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
               .replace(tzinfo=timezone.utc).timestamp())


def windows(records, recovery):
    require([int(r["window"]) for r in records] == list(range(45, 96)), "window census")
    keys = ["first_release", "review_io_error", "preflight_complete",
            "second_release", "next_window"]
    require([r["event"] for r in recovery] == keys, "event order")
    events = [seconds(r["time_utc"]) for r in recovery]
    require(all(a < b for a, b in zip(events, events[1:])), "recovery chronology")
    points = []
    for r in records:
        a, b, c, d = (seconds(r[k+"_utc"]) for k in
                      ("released", "standing_verified", "travelling_verified", "next_release"))
        require(r["standing_cases"] == r["travelling_cases"] == "3", "six simulations")
        require(a < min(b, c) <= max(b, c) <= d, "release before review")
        if points and int(r["window"]) < 95:
            require(points[-1][-1] == a, "disconnected windows")
        points.append((a, b, c, d))
    require(points[-2][-1] == events[0] and points[-1][0] == events[3]
            and points[-1][-1] == events[4], "window 95 identity")
    return points, events


def wave_table(points, events):
    previous = points[:-1]
    duration = [d-a for a, _, _, d in previous]
    lag = [d-max(b, c) for _, b, c, d in previous]
    gap = events[3]-events[0]
    return f"""| Measurement | Elapsed time |
| --- | ---: |
| 50 consecutive windows, 45–94 | {sum(duration)/3600:.2f} h |
| Per window, median (range) | {median(duration)/60:.1f} min ({min(duration)/60:.1f}–{max(duration)/60:.1f}) |
| Later review to next release, median | {median(lag):.0f} s |
| Window 95, first release to second release | {gap/3600:.2f} h |
| Window 95, second release to window 96 | {(events[-1]-events[-2])/60:.1f} min |"""


def ci_table(rows):
    require([int(r["pr"]) for r in rows] == list(range(251, 311)), "PR census")
    seen = set()
    for r in rows:
        a, b, c, d = (seconds(r[k+"_utc"]) for k in ("opened", "final_ci", "green", "merged"))
        require(a <= b < c <= d, "CI chronology")
        require(len(bytes.fromhex(r["head"])) == 20, "head")
        require(r["serial_run"].isdigit(), "serial workflow")
        for run in filter(None, (r["serial_run"], r["mpi_run"])):
            require(run.isdigit() and run not in seen, "workflow run")
            seen.add(run)
        if int(r["pr"]) >= 290:
            q, job, tests = (int(r[k]) for k in ("queue_s", "serial_job_s", "workspace_tests_s"))
            require(0 <= q and 0 < tests <= job and q+job <= c-b, "workspace time")
    lines = ["| Merged PRs | Count | Open to merge | Final CI | After CI | Over 1 h after CI |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for sample in (rows[:39], rows[39:59], rows[59:], rows):
        def span(left, right):
            return [seconds(r[right+"_utc"])-seconds(r[left+"_utc"]) for r in sample]

        total = span("opened", "merged")
        final = span("final_ci", "green")
        post = span("green", "merged")
        label = "#"+sample[0]["pr"]
        if len(sample) > 1:
            label += "–"+sample[-1]["pr"]
        lines.append(f"| {label} | {len(sample)} | {median(total)/60:.1f} | {median(final)/60:.1f} | "
                     f"{median(post)/60:.1f} | {sum(t > 3600 for t in post)} |")
    return "\n".join(lines)


def supplemental(rows, gas, assistant):
    batch = rows[39:59]
    queue = median(int(r["queue_s"]) for r in batch)
    job = sum(int(r["serial_job_s"]) for r in batch)
    tests = sum(int(r["workspace_tests_s"]) for r in batch)
    per_test = median(int(r["workspace_tests_s"]) for r in batch)
    clocks = [(n, sub, mode, rep) for n in (8, 16, 32) for sub in (4, 8, 16)
              for mode in ("equal", "mixed") for rep in range(1, 2 if sub == 4 else 3)]
    require([(int(r["side"]), int(r["subdivisions"]), r["clock"], int(r["repeat"]))
             for r in gas] == clocks, "gas census")
    require(all(0 < int(r["last_trace_s"]) <= int(r["elapsed_s"]) for r in gas), "trace time")
    a, b, c, d = [int(r["elapsed_s"]) for r in gas[-4:]]
    counts = [sum(int(r[k]) for r in assistant)
              for k in ("summaries", "short_calls", "status_matches")]
    gap = sum(float(r["preceding_gap_s"]) for r in assistant)
    return f"""| Sample | Measurement |
| --- | ---: |
| Serial CI runner queue, median | {queue:.0f} s |
| Workspace test step, median | {per_test/60:.1f} min |
| Workspace test step, share of serial execution | {100*tests/job:.1f}% |
| Equal gas clocks, two runs | {a}, {b} s |
| Mixed gas clocks, two runs | {c}, {d} s |
| Ratio of mean elapsed times, mixed to equal | {(c+d)/(a+b):.2f} |
| Context summaries and preceding intervals | {counts[0]} events, {gap/3600:.2f} h |
| Tool calls matching status patterns | {counts[2]:,} of {counts[1]:,} |"""


def tables():
    points, events = windows(read("waves"), read("recovery"))
    rows = read("reviews")
    return {"wave-latency": wave_table(points, events), "ci-latency": ci_table(rows),
            "cost-samples": supplemental(rows, read("gas"), read("assistant"))}


if __name__ == "__main__":
    for table in tables().values():
        print(table, end="\n\n")
