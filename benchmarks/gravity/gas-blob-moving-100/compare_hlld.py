#!/usr/bin/env python3
"""Compare the pressure-blend baseline with the preregistered HLLD cloud pair."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from check import COUNT, PARAMETERS, parse, require, summarize

HERE = Path(__file__).resolve().parent
METHOD = json.loads((HERE / "hlld-registration.json").read_text())
HALF_WIDTHS = METHOD["comparison"]["fixed_centered_cube_half_widths_in_cloud_radii"]
BOX_LENGTH = PARAMETERS["box_length"]


def fixed_cube_density(cells, half):
    overlaps = []
    for c in cells:
        lengths = []
        for center, width in zip(c[:3], c[3:6]):
            lengths.append(math.fsum(
                max(0., min(half, center + offset + width / 2)
                    - max(-half, center + offset - width / 2))
                for offset in (-BOX_LENGTH, 0., BOX_LENGTH)
            ))
        overlaps.append(math.prod(lengths))
    volume = (2 * half) ** 3
    require(math.isclose(math.fsum(overlaps), volume, rel_tol=1e-12),
            f"Cells do not exactly cover sampled cube of half-width {half}")
    return math.fsum(c[8] * overlap for c, overlap in zip(cells, overlaps)) / volume


def trajectory(record, cohort, contact):
    _, metrics, frames, steps = record
    samples = []
    for t, step, cells in frames:
        require(len(cells) == COUNT, "Incomplete owner inventory")
        core = summarize(cells, cohort)
        samples.append(dict(time=t, steps=step, mean_core_density=core["core_mean_density"],
                            mean_core_cell_volume=core["core_mean_volume"],
                            core_mass=math.fsum(cells[i][7] for i in cohort),
                            core_inward_speed=core["core_inward_speed"],
                            fixed_cube_density=[fixed_cube_density(cells, half) for half in HALF_WIDTHS]))
    start, end = samples[0], samples[-1]
    result = dict(samples=samples, accepted_steps=len(steps))
    for name in ("mean_core_density", "mean_core_cell_volume", "core_mass"):
        result[name + "_fractional_change"] = end[name] / start[name] - 1
    result["fixed_cube_density_fractional_change"] = [
        final / initial - 1 for initial, final in
        zip(start["fixed_cube_density"], end["fixed_cube_density"])
    ]
    require(metrics.get("unmagnetized_hlld") == (1 if contact else None),
            "Wrong face flux selection")
    if contact:
        counts = {name: metrics["faces_" + name] for name in ("hlld", "hll_fallback", "upwind")}
        require(all(type(n) is int and n >= 0 for n in counts.values())
                and counts["hlld"] > 0 and sum(counts.values()) == 2 * 3 * COUNT * len(steps),
                "Incomplete old and predictor face counts")
        result["face_counts"] = counts
    return result


def plot(cases, destination):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    fig, panels = plt.subplots(1, 3, figsize=(11.4, 3.8), sharex=True, layout="constrained")
    for ax, (field, title) in zip(panels, (
        ("mean_core_density", "Mass-weighted core density"),
        ("mean_core_cell_volume", "Mean core cell volume"),
        ("core_mass", "Mass in the core cell cohort"),
    )):
        for key, case in cases.items():
            samples = case["samples"]
            tff = samples[-1]["time"] / PARAMETERS["free_fall_fraction"]
            start = samples[0][field]
            contact = key.startswith("hlld")
            gravity = key.endswith("_gravity")
            ax.plot([row["time"] / tff for row in samples],
                    [row[field] / start - 1 for row in samples],
                    color="#0072B2" if contact else "#B84D00",
                    linestyle="-" if gravity else "--", marker="o", markersize=2.6,
                    label=("Unblended HLLD" if contact else "Pressure blend")
                    + (" · gravity" if gravity else " · gravity off"))
        ax.axhline(0, color="#4d5966", linewidth=0.7)
        ax.grid(axis="y", alpha=0.19)
        ax.set_title(title, fontsize=11, loc="left")
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.set_xlabel("Time / initial free-fall time")
    panels[0].set_ylabel("Change from the initial state")
    handles, labels = panels[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncols=4, frameon=False, fontsize=9)
    fig.savefig(destination, dpi=165)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plot", type=Path)
    for name in ("baseline_gravity", "baseline_control", "hlld_gravity", "hlld_control"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    base = (HERE / METHOD["baseline_registration"]).read_bytes()
    require(hashlib.sha256(base).hexdigest() == METHOD["baseline_registration_sha256"],
            "Baseline registration digest differs")
    inputs = vars(args).copy()
    destination = inputs.pop("plot")
    records = {name: parse(path) for name, path in inputs.items()}
    for key, record in records.items():
        require(key.split("_", 1)[1] == record[0], f"Wrong case for {key}")
    frame0 = records["baseline_gravity"][2][0]
    require(all(record[2][0] == frame0 for record in records.values()),
            "The methods did not start from the same state")
    times = [frame[0] for frame in records["baseline_gravity"][2]]
    require(len(times) == PARAMETERS["snapshots"]
            and all(len(record[2]) == len(times) and all(
                math.isclose(t, frame[0], rel_tol=0., abs_tol=1e-14)
                for t, frame in zip(times, record[2])
            ) for record in records.values()),
            "The time grids differ")
    cohort = [i for i, c in enumerate(frame0[2]) if math.hypot(*c[:3]) < PARAMETERS["core_radius"]]
    compared = {key: trajectory(record, cohort, key.startswith("hlld_"))
                for key, record in records.items()}
    if destination:
        plot(compared, destination)
    print(json.dumps(dict(id=METHOD["id"], identical_initial_snapshots=True,
                          fixed_cube_half_widths=HALF_WIDTHS, core_ids=cohort,
                          stdout_sha256={k: hashlib.sha256(p.read_bytes()).hexdigest()
                                         for k, p in inputs.items()},
                          cases=compared), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
