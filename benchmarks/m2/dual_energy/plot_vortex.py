"""Plot the frozen C03 pressure, energy ledger and common-grid magnetic field."""

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


COLORS = {'fixed': '#17638c', 'rigid-rest': '#b35c17'}
LABELS = {'fixed': 'Fixed mesh', 'rigid-rest': 'Rigid mesh, rest frame'}


def history(runs, output):
    fig, axes = plt.subplots(2, 1, figsize=(7.6, 6), sharex=True, layout='constrained')
    pressure, budget = axes
    for folder, report in runs:
        motion = report['motion']
        color = COLORS[motion]
        label = LABELS[motion]
        with (folder / 'stages.csv').open() as stream:
            rows = list(csv.DictReader(stream))
        times = [float(row['time']) for row in rows]
        pressure.semilogy(times, [float(row['pressure_min']) for row in rows], color=color, label=label)
        energy = [abs(float(row['energy_raw'])) for row in rows]
        corrected = [float(row['budget_corrected_max']) for row in rows]
        budget.semilogy(times, energy, color=color, label=label + ' raw energy')
        budget.semilogy(times, corrected, color=color, linestyle='--', label=label + ' corrected maximum')
    pressure.axvline(0.1774, linewidth=1, color='0.5', linestyle=':', label='Historical rigid failure')
    pressure.set_ylabel('Minimum thermal pressure')
    pressure.legend(loc='best', fontsize=8)
    pressure.set_title('64³ Orszag–Tang vortex with dual energy')
    budget.axhline(1e-10, color='0.45', linewidth=1, linestyle=':', label='Frozen budget limit')
    budget.set_xlabel('Simulation time')
    budget.set_ylabel('Absolute normalized residual')
    budget.legend(loc='best', fontsize=8)
    for ax in axes:
        ax.grid(alpha=0.2)
        ax.set_xlim(0, 1)
    fig.savefig(output / 'vortex-stage-history.png', dpi=180)
    plt.close(fig)


def midplanes(runs, output):
    complete = [d for _, d in runs if 'midplanes' in d]
    if not complete:
        return
    ref = complete[0]['midplanes']['ct128']['fields']['magnetic_energy']
    images = [('Athena++ CT 128³', np.asarray(ref))]
    images.extend((LABELS[d['motion']], np.asarray(d['midplanes']['voronoi']['fields']['magnetic_energy']))
                  for d in complete)
    vmin = min(float(a.min()) for _, a in images)
    vmax = max(float(a.max()) for _, a in images)
    fig, axes = plt.subplots(1, len(images), figsize=(3 * len(images) + 0.6, 3.5), layout='constrained')
    for ax, (title, plane) in zip(axes, images):
        colors = ax.imshow(plane, extent=(0, 1, 0, 1), origin='lower', vmin=vmin, vmax=vmax, cmap='viridis')
        ax.set_title(title, fontsize=10)
        ax.set_xlabel('x')
    axes[0].set_ylabel('y')
    fig.colorbar(colors, ax=axes, label='Magnetic energy density', shrink=0.8)
    fig.suptitle('Orszag–Tang at t = 1 on the common 16³ grid, central z slab')
    fig.savefig(output / 'vortex-magnetic-midplanes.png', dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('reports', type=Path, nargs='+', help='directories holding review.json and stages.csv')
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True)
    runs = [(folder, json.loads((folder / 'review.json').read_text())) for folder in args.reports]
    history(runs, args.output)
    midplanes(runs, args.output)


if __name__ == '__main__':
    main()
