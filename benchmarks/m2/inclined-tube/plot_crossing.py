#!/usr/bin/env python3
"""Plot measured transport and the visible N = 16 samples from Figure 15."""

import csv
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FormatStrFormatter, LogLocator


HERE = Path(__file__).resolve().parent
BLUE, TEAL, ORANGE, INK, SLATE = '#225ba6', '#007867', '#b24619', '#11293c', '#475d6f'
ENERGY = 'energy_over_initial'
LEAK = 'mean_abs_axial_over_initial_rms'
STYLES = {
    'fixed': dict(label='Fixed mesh', color=BLUE, marker='o', ms=3.0, lw=1.8),
    'boost': dict(label='Joint boost', color=INK, marker='o', mfc='none', ms=6.0, lw=0),
    'comoving': dict(label='Comoving mesh', color=TEAL, marker='s', ms=3.8, lw=1.8),
}


def reference(panel, readings):
    """Use only the printed N = 16 fixed-grid segment, including clipped endpoints."""
    with (HERE / 'figure-15/figure-15.csv').open(newline='') as stream:
        points = [(float(r['t']), float(r['ratio'])) for r in csv.DictReader(stream)
                  if r['panel'] == panel and r['mesh'] == 'fixed' and r['N'] == '16']
    if (len(points) != {'B2': 40, 'Bz': 64}[panel] or
            not all(a[0] < b[0] for a, b in zip(points, points[1:]))):
        raise ValueError(f'{panel}: incomplete printed trace')
    for sample in readings:
        t = sample['time']
        (a, y), (b, z) = next((p, q) for p, q in zip(points, points[1:]) if p[0] <= t <= q[0])
        f = (t-a)/(b-a)
        value = y+f*(z-y) if panel == 'B2' else y*math.pow(z/y, f)
        low, high = sample['reading_range']
        if not low <= value <= high:
            raise ValueError(f'{panel}: disagrees with page reading at {t}')
    return zip(*points)


def main():
    report = json.loads((HERE / 'crossing/summary.json').read_text())
    paper = json.loads((HERE / 'figure15.json').read_text())
    short = json.loads((HERE / 'summary.json').read_text())
    if report['schema'] != 'inclined-tube-crossing-v1' or report['failed']:
        raise ValueError('check crossing result before plotting')
    plt.rcParams.update({'font.size': 10, 'font.family': 'DejaVu Sans',
                         'text.color': INK, 'axes.labelcolor': SLATE, 'axes.spines.top': False,
                         'axes.spines.right': False, 'axes.edgecolor': '#bccbd3',
                         'xtick.color': SLATE, 'ytick.color': SLATE})
    fig, axes = plt.subplots(1, 3, figsize=(13.2, 5.2))
    fig.subplots_adjust(left=.077, right=.982, top=.69, bottom=.22, wspace=.34)
    fig.text(.045, .905, 'Magnetic transport over one crossing', fontsize=18, weight='bold')
    fig.text(.045, .85, 'Inclined tube   /   16 × 16 × 32 cells   /   1,024 equal steps',
             color=SLATE, fontsize=11)
    times = [k/16 for k in range(17)]
    for name, style in STYLES.items():
        history = report['cases'][name]['history']
        if [r['time'] for r in history] != times:
            raise ValueError(f'{name}: unexpected times')
        first = short['cases'][name]['history'][-1]
        if history[1] != first:
            raise ValueError(f'{name}: sample at t = 1/16 differs from the short run')
        for ax in axes[:2]:
            ax.plot(times, [r[ENERGY] for r in history], **style)
        # No zero on a log axis. Every trajectory starts at exactly zero.
        if history[0][LEAK] or any(r[LEAK] <= 0 for r in history[1:]):
            raise ValueError(f'{name}: review log scale')
        axes[2].plot(times[1:], [r[LEAK] for r in history[1:]], **style)
    for ax, key in [(axes[0], ENERGY), (axes[2], LEAK)]:
        rows = paper[key]['readings']
        ax.plot(*reference('B2' if key == ENERGY else 'Bz', rows), color=ORANGE, lw=1.5,
                label='Published fixed mesh, Fig. 15')
        y = [r['estimate'] for r in rows]
        errors = [[abs(r['estimate'] - r['reading_range'][i]) for r in rows] for i in (0, 1)]
        ax.errorbar([r['time'] for r in rows], y, yerr=errors, fmt='D', ms=5, elinewidth=1.0,
                    capsize=3, color=ORANGE)
    for ax, title in zip(axes, ('Magnetic energy ratio', 'Energy ratio, enlarged', 'Axial field / initial RMS')):
        ax.set_title(title, fontsize=11, loc='left', weight='bold', color=INK, pad=10)
        ax.set(xlabel='Time', xlim=(-.023, 1.023), xticks=[0, .25, .5, .75, 1])
        ax.tick_params(length=0, pad=5, labelsize=9)
        ax.grid(axis='y', color='#dfe6ea', linewidth=.7)
        ax.set_axisbelow(True)
    axes[0].set(ylim=(.824, 1.014), yticks=[.85, .90, .95, 1.])
    axes[1].set_yticks([.9980, .9984, .9988, .9992, .9996, 1.0])
    axes[1].yaxis.set_major_formatter(FormatStrFormatter('%.4f'))
    axes[2].set_yscale('log')
    axes[2].yaxis.set_major_locator(LogLocator(base=10, numticks=8))
    axes[2].minorticks_off()
    axes[2].set_ylim(2e-7, 1.2e-2)
    fig.legend(*axes[0].get_legend_handles_labels(), loc='upper left', frameon=False,
               bbox_to_anchor=(.036, .827), ncol=4, handletextpad=.6, columnspacing=2.2)
    fig.text(.045, .082, 'Energy uses each run’s own initial value. The published N = 16 fixed-mesh curve leaves the energy panel near t = 0.605.',
             fontsize=9, color=SLATE)
    fig.text(.045, .041, 'Open circles overlap the fixed run. The initial axial field is zero and omitted from the log scale. Orange diamonds show page readings and stroke ranges.',
             fontsize=9, color=SLATE)
    fig.savefig(HERE / 'crossing/history.png', dpi=150, metadata={
        'Description': 'Orange traces adapted from Springel, Mayer & Pakmor (2026), '
                       'arXiv 2609.35989v1, Fig. 15, https://creativecommons.org/licenses/by/4.0/'})
    plt.close(fig)


if __name__ == '__main__':
    main()
