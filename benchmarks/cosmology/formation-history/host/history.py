"""Visualize rates and discrete birth masses in the dense 64³ REANA histories."""
import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import MaxNLocator

from measure import HERE, rates, read, require, table


def series(tables):
    rows = table(tables["sources.tsv"])
    def column(key):
        return np.array([float(row[key]) for row in rows])
    time = column("elapsed_s")/(rates.YEAR*1.e6)
    require(np.all(np.diff(time) > 0) and time[0] > 0, "time order")
    require(np.allclose(column("expected"), np.cumsum(column("expected_step")),
                        rtol=2.e-14, atol=0), "integrated mass")
    return (time, column("expected_sfr_msun_yr"), column("expected")*10.,
            column("drawn")*10.)


def render(out):
    data = read(HERE/"dense/evidence/results.json")
    histories = data["tables"]
    time, rate, locked, drawn = series(histories["z4adaptive"])
    prior = read(HERE/"dense/evidence/z4adaptive-rejected.json")["tables"]
    require(histories["z4adaptive"]["sources.tsv"].startswith(prior["sources.tsv"]),
            "original six steps")
    stop = series(prior)[0][-1]
    require(all(v["state"]["a"] == .205 for v in data["cases"].values()
                if "rates" in v), "final scale factor")
    ink, gray = "#172D40", "#455e72"
    teal, orange, grid = "#007d75", "#bc5016", "#dce6ec"
    fig, (left, right) = plt.subplots(1, 2, figsize=(12, 5.85), dpi=160)
    fig.subplots_adjust(left=.077, right=.97, top=.734, bottom=.242, wspace=.28)
    fig.text(.04, .91, "Star formation after the redshift-four start",
             fontsize=21, color=ink, weight="bold")
    fig.text(.04, .846, "Entire 50 cMpc/h box   ·   64³ gas cells and 64³ dark particles   ·   Adaptive gravity, η = 0.001",
             fontsize=11.8, color=gray)
    for ax, title in ((left, "Expected rate   [M☉ / yr]"),
                      (right, "Cumulative stellar mass   [10⁹ M☉ / h]")):
        ax.set_title(title, loc="left", fontsize=12, color=ink, weight="bold", pad=10)
        ax.set_xlim(0, time[-1]*1.012)
        ax.set_xlabel("Time since transfer  [Myr]", color=gray, fontsize=11, labelpad=8)
        ax.xaxis.set_major_locator(MaxNLocator(6))
        ax.grid(axis="y", color=grid, linewidth=.75)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color(grid)
        ax.tick_params(axis="both", colors=gray, labelsize=10, length=0, pad=6)
        ax.axvline(stop, color=gray, lw=1.2, ls=(0, (3, 3)))
    left.set_ylim(-.9, max(rate)*1.21)
    left.stairs(rate, np.r_[0, time], baseline=None, color=teal, lw=2.4)
    left.text(stop-1.6, max(rate)*1.095, "Seed", ha="right", fontsize=10, color=gray)
    right.set_ylim(-.02, max(max(locked), max(drawn))*1.28)
    right.plot(np.r_[0, time], np.r_[0, locked], lw=2.2, c=teal, marker="o",
               markersize=3.6, label="Expected")
    right.step(np.r_[0, time], np.r_[0, drawn], where="post", lw=2.3, color=orange,
               label="Star particles")
    events = np.diff(np.r_[0, drawn]) > 0.
    right.scatter(time[events], drawn[events], color=orange, zorder=5, s=35)
    right.legend(loc="upper left", frameon=False, labelcolor=ink, fontsize=10)
    fig.text(.04, .084, "The dashed line marks black hole seeding and the final accepted step of the original run.",
             fontsize=10.6, color=gray)
    fig.text(.04, .041, "The expected rate accounts for prompt gas return. The particle mass changes only at a sampled birth.",
             fontsize=10.6, color=gray)
    fig.savefig(out)
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    render(cli.parse_args().out)
