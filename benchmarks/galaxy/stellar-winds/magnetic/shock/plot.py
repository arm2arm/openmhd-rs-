"""Plot the signed biases beside the cell-by-cell errors for all four series."""

import argparse
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

from convergence import SERIES, profiles

STYLE = {
    'force': ('#814f98', '^', '-.', 'Force alone'),
    'heat': ('#13456d', 'o', '-', 'With heat'),
    'half': ('#bf5421', 'x', '--', 'Heat, half CFL'),
    'long': ('#00836b', 'D', '-', 'Heat, longer box'),
}


def plot(rows, path):
    ink = '#182d42'
    grey = '#485f70'
    plt.rcParams.update({'font.size': 11, 'text.color': ink, 'axes.labelcolor': grey,
                         'xtick.color': grey, 'ytick.color': grey, 'mathtext.default': 'regular'})
    fig, grid = plt.subplots(2, 2, figsize=(10, 8.6), sharex=True)
    fig.subplots_adjust(left=.095, right=.97, top=.78, bottom=.135, wspace=.21, hspace=.19)
    fig.text(.055, .932, 'Magnetic shock at t = 0.6', size=21, weight='bold')
    fig.text(.055, .887, 'Volume-weighted errors in the inner 60% of the shocked layer.', color=grey, size=12)
    for col, quantity in enumerate(['Gas pressure', 'Tangential field $B_z$']):
        grid[0, col].set_title(quantity, loc='left', fontsize=13, pad=10, color=ink, weight='bold')
        for row, metric in enumerate(('bias', 'mae')):
            ax = grid[row, col]
            ax.set_axisbelow(True)
            ax.grid(axis='y', color='#e0e6ea')
            ax.spines[:].set_visible(False)
            ax.tick_params(length=0, pad=7)
            ax.axhline(0, color='#7d909f', lw=1.05)
            ax.set_xticks(SERIES['heat'])
            ax.set_xlim(80, 400)
            ax.margins(y=.16)
            ax.yaxis.set_major_locator(MaxNLocator(5))
            for mode, (color, marker, style, text) in STYLE.items():
                sizes = [n for n in SERIES[mode] if (mode, n) in rows]
                values = [getattr(rows[mode, n][-1].windows['primary'], metric)[col + 1] for n in sizes]
                ax.plot(sizes, [100 * v for v in values], marker=marker, markersize=8 if mode == 'heat' else 6,
                        markeredgewidth=1.8, markerfacecolor='white', color=color, linestyle=style,
                        linewidth=2, label=text)
            if row:
                ax.set_ylim(bottom=0)
                ax.set_xlabel('Nominal resolution N', labelpad=8)
    # The force-only pressure excursion stretches this scale. Give exact endpoint labels.
    pressure = grid[0, 0]
    pressure.add_patch(plt.Rectangle((.016, .51), .54, .49, transform=pressure.transAxes,
                                     facecolor='white', edgecolor='none', zorder=2))
    pressure.text(.033, .966, 'At N = 384', transform=pressure.transAxes,
                  va='top', fontsize=10, weight='bold')
    for j, (mode, (color, _, _, label)) in enumerate(STYLE.items()):
        if (mode, 384) in rows:
            y = .85 - .093 * j
            value = rows[mode, 384][-1].windows['primary'].bias[1]
            pressure.text(.033, y, label, transform=pressure.transAxes, va='center', color=color, size=9.6)
            pressure.text(.54, y, f'{100 * value:+.2f}%'.replace('-', '−'), transform=pressure.transAxes,
                          va='center', ha='right', color=color, size=9.6, weight='bold')
    grid[0, 0].set_ylabel('Bias of mean (%)', labelpad=10)
    grid[1, 0].set_ylabel('Mean absolute error (%)', labelpad=10)
    fig.legend(*grid[0, 0].get_legend_handles_labels(), loc='upper left', bbox_to_anchor=(.045, .876),
               ncol=4, frameon=False, handlelength=3, columnspacing=1.55)
    fig.text(.055, .035, 'Spacing h = 6/N in both boxes. The longer box uses 3N/2 cells along the collision axis.',
             size=10, color=grey)
    fig.savefig(path, dpi=160)
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    plot(profiles(), args.output)
