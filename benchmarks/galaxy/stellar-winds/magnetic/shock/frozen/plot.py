"""Show the paired transport magnitudes and local pressure and entropy responses."""

import argparse
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator

from reduce import load


def plot(results, path):
    ink, muted, grid = '#152c41', '#4b6172', '#dce6ec'
    blue, green, rust = '#215888', '#007a68', '#ba5424'
    plt.rcParams.update({'font.size': 11, 'text.color': ink, 'axes.labelcolor': muted,
                         'xtick.color': muted, 'ytick.color': muted, 'mathtext.default': 'regular'})
    fig, axes = plt.subplots(2, 2, figsize=(12.4, 8.6), sharex='row')
    fig.subplots_adjust(left=.18, right=.963, bottom=.131, top=.758, wspace=.16, hspace=.70)
    fig.text(.046, .928, 'One gas step in the magnetic shock', weight='bold', size=21)
    fig.text(.046, .882, 'Heated collision at N = 192   •   Central 30% of the shocked layer   •   Beginning-volume weights',
             color=muted, size=12)
    fig.text(.046, .817, 'Transport', weight='bold', size=15)
    for j, target in enumerate((.32, .45)):
        trial, _, data, _ = results['heat-192', target]
        full = data['full']
        top, bottom = axes[:, j]
        for ax in (top, bottom):
            ax.set_axisbelow(True)
            ax.grid(axis='x', color=grid, linewidth=.8)
            ax.spines[:].set_visible(False)
            ax.tick_params(pad=6, length=0)
            ax.xaxis.set_major_locator(MaxNLocator(5))
            ax.axvline(0, color='#7a91a1', linewidth=1)
        title = f't = {trial.time:.4f}    ·    Δt = {trial.dt:.5f}    ·    {len(trial.cells):,} cells'
        top.set_title(title, fontsize=11, loc='left', pad=12, weight='bold', color=ink)
        x = [100 * full[k].absolute for k in ('magnetic', 'passive', 'gap', 'stretch', 'residual')]
        x.append(100 * data['paired']['f1'].absolute)
        top.barh(range(6), x, height=.60, color=[blue, green, blue, blue, blue, rust])
        top.set_yticks(range(6), ['Field per mass', 'Passive tracer', 'Field − tracer',
                                  'Stretching', 'Gap − stretching', 'Opening kick effect'])
        top.invert_yaxis()
        top.set_xlim(0, .51)
        top.set_xlabel('Mean absolute magnitude (%)', labelpad=5)
        for k, value in enumerate(x):
            top.text(value+.009, k, f'{value:.3f}', va='center', size=10)
        for key, offset, color in [('local', -.17, rust), ('paid', .17, green)]:
            x = [100 * full[f'd_abs_{q}_{key}'].mean for q in ('K', 'p', 'Pt')]
            bottom.barh([i+offset for i in range(3)], x, color=color, height=.28)
            for i, value in enumerate(x):
                # The short negative bars end next to the zero axis.
                bottom.text(max(value, 0)+.004, i+offset, f'{value:+.4f}', va='center', size=10)
        bottom.set_yticks(range(3), ['Entropy proxy', 'Gas pressure', 'Total pressure'])
        bottom.invert_yaxis()
        bottom.set_xlim(-.015, .224)
        bottom.set_xlabel('Change in mean absolute error (percentage points)', labelpad=6)
        if j:
            top.tick_params(labelleft=False)
            bottom.tick_params(labelleft=False)
    fig.text(.046, .421, 'Heat settlement', weight='bold', size=15)
    keys = [Patch(color=rust, label='Local payment on a copy'), Patch(color=green, label='Actual two-ring payment')]
    fig.legend(handles=keys, loc='center left', bbox_to_anchor=(.262, .428), ncol=2,
               handlelength=1.5, columnspacing=3, frameon=False)
    fig.text(.046, .050, 'The gap is the magnetic change minus the tracer change. The kick effect compares two replays of the same state.',
             size=10.5, color=muted)
    fig.text(.046, .023, 'Positive changes in error mean worse agreement with the exact downstream state. The local heat trial ends at settlement.',
             size=10.5, color=muted)
    fig.savefig(path, dpi=160)
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    args = parser.parse_args()
    plot(load(), args.path)
