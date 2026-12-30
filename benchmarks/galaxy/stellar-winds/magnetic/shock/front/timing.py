"""Descriptive timing analysis on the same six immutable upstream records."""
import argparse
import csv
from itertools import groupby
from pathlib import Path

from sides import MODES, SEEDS, combine, pick, verify


def timing(data):
    for mode in MODES:
        for seed in SEEDS:
            case = dict(mode=mode, seed=seed)
            rows = [q for q in pick(data["stages"], **case, zone="upstream")
                    if q["start"] < .55]
            samples = [("first_old", [rows[0]]), ("first_new", [rows[1]]),
                       ("next_old", [rows[2]])]
            steps = [list(group) for _, group in groupby(rows, key=lambda q:q["step"])]
            for label, sequence in (("stage", [[q] for q in rows]), ("whole", steps)):
                selected = []
                for interval in sequence:
                    q = combine(interval)
                    if q["target"] > 0. > q["target"] + q["native"]:
                        selected = interval
                        break
                samples.append((label, selected))
            for label, samples_at in samples:
                result = dict(case, event=label)
                if samples_at:
                    a, b = samples_at[0], samples_at[-1]
                    q = combine(samples_at)
                    result.update(step=a["step"], end="both" if len(samples_at)==2 else a["end"],
                                  start=a["start"], stop=b["stop"], target=q["target"],
                                  inner_p_mean=q["inner_p_mean"], outer_p_mean=q["outer_p_mean"])
                    for name in ("native", "inner_p", "inner"):
                        result[name] = q["target"] + q[name]
                        result[name+"_abs"] = q[name+"_abs"]
                yield result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory
    rows = list(timing(verify()))
    folder.mkdir(exist_ok=True, parents=True)
    with (folder / "timing.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print(row["mode"], row["seed"], row["event"], row.get("step","absent"),
              row.get("end",""), *(f"{v:+.7f}" for v in list(row.values())[5:]))
