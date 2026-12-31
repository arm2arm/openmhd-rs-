"""Magnitudes of the paired terms, gauge responses and analytic compression errors."""

import argparse
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator, NullLocator

from reduce import load

INK, MUTED, GRID = '#182e43', '#496276', '#dce6ec'
BLUE, GREEN, RUST, PURPLE = '#255d93', '#007d6c', '#ba5424', '#74509b'


def panel(ax):
    ax.set_axisbelow(True)
    ax.grid(axis='x', color=GRID, linewidth=.85)
    ax.spines[:].set_visible(False)
    ax.tick_params(pad=6, length=0)


def dots(ax, labels, rows, series, bounds, ticks):
    panel(ax)
    ax.set_xscale('log')
    ax.set_xlim(*bounds)
    ax.set_yticks(range(len(labels)), labels)
    ax.set_xticks(ticks, [f'{t:g}' for t in ticks])
    ax.xaxis.set_minor_locator(NullLocator())
    ax.set_ylim(len(labels)-.6, -.65)
    ax.set_xlabel('Mean absolute magnitude (%, log scale)', labelpad=6)
    for j, (name, color, marker) in enumerate(series):
        y = [i+(j-.5)*.24 for i in range(len(labels))]
        x = [r[j] for r in rows]
        ax.scatter(x, y, s=48, c=color, marker=marker, label=name, zorder=4)
    ax.legend(loc='lower left', bbox_to_anchor=(-.05, 1.0), frameon=False, ncol=2,
              handletextpad=.1, borderaxespad=0, columnspacing=1.5)


def plot(runs, out):
    plt.rcParams.update({'font.size': 11, 'text.color': INK, 'axes.labelcolor': MUTED,
                         'xtick.color': MUTED, 'ytick.color': MUTED})
    fig, grid = plt.subplots(2, 2, figsize=(13.2, 9.0))
    fig.subplots_adjust(left=.195, right=.965, bottom=.141, top=.765, wspace=.66, hspace=.94)
    fig.text(.052, .933, 'The same gas step, two potential arrays, two meshes', size=20, weight='bold')
    fig.text(.052, .886, 'Heated shock at N = 192   •   Central 30% of the shocked layer   •   F = Bz / (0.8ρ)',
             color=MUTED, size=12)
    fig.text(.052, .830, 'Changes in field per mass', size=15, weight='bold')
    labels = ['Potential samples', 'Fit geometry', 'Density', 'Total change', 'Tracer with stretching', 'Residual']
    keys = ('P', 'M', 'D', 'delta', 'T', 'residual')
    samples = [runs['heat-192', t] for t in (.32, .45)]
    top = max(s.values[k].absolute for s in samples for k in keys)*100
    for ax, sample in zip(grid[0], samples):
        panel(ax)
        x = [100*sample.values[k].absolute for k in keys]
        ax.barh(range(len(keys)), x, height=.61, color=[BLUE, GREEN, PURPLE, INK, BLUE, RUST])
        ax.set_yticks(range(len(keys)), labels)
        ax.invert_yaxis()
        ax.set_xlim(0, top*1.28)
        ax.xaxis.set_major_locator(MaxNLocator(5))
        ax.set_xlabel('Mean absolute magnitude (%)', labelpad=6)
        ax.set_title(f't = {sample.time:.4f}    ·    Δt = {sample.dt:.5f}    ·    {sample.count:,} cells',
                     size=11, loc='left', weight='bold', color=INK, pad=11)
        for i, val in enumerate(x):
            ax.text(val+.02*top, i, f'{val:.4f}', va='center', size=10)
    fig.text(.052, .431, 'Ordering and gauge sensitivity', size=14, weight='bold')
    fig.text(.558, .431, 'Prescribed smooth compression', size=14, weight='bold')
    series = [(f't = {s.time:.3f}', c, mark) for s, c, mark in zip(samples, [BLUE, RUST], ['o', 'D'])]
    controls = ('J', 'gauge_delta', 'gauge_update', 'source_effect')
    values = [[100*s.values[key].absolute for s in samples] for key in controls]
    dots(grid[1, 0], ['Order effect', 'Periodic gauge on ΔF', 'Gauge update', 'Source transport'],
         values, series, (.000003, 1.), [.00001, .0001, .001, .01, .1, 1])
    controls = ('initial_error', 'final_error', 'fit_change', 'sample_error')
    values = [[100*runs[f'smooth-{n}', 0.].values[key].absolute for n in (8, 16)] for key in controls]
    dots(grid[1, 1], ['Initial field error', 'Final field error', 'Change of fit error', 'Transport error'],
         values, [('8³', BLUE, 'o'), ('16³', GREEN, 'D')], (.001, 30), [.001, .01, .1, 1, 10])
    fig.text(.052, .054, 'The signed sample, geometry and density terms sum to the change in F. Magnitudes are taken before averaging and need not add.',
             size=10.4, color=MUTED)
    fig.text(.052, .026, 'The residual is the field change minus the tracer change. The compression control uses exact potential samples at both sets of centroids.',
             size=10.4, color=MUTED)
    fig.savefig(out, dpi=160)
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    args = parser.parse_args()
    plot(load(), args.path)
