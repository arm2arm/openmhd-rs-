"""Plot the measured central errors and the paired late-interval changes."""

import argparse
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

from reduce import change, load

STYLE = {
    ('box', 'force'): ('#794397', '--', '6, force alone'),
    ('box', 'heat'): ('#164970', '-', '6, heat'),
    ('long', 'force'): ('#ba551c', '--', '9, force alone'),
    ('long', 'heat'): ('#00856a', '-', '9, heat'),
}


def plot(runs, n, path):
    ink, grey = '#192c42', '#506275'
    plt.rcParams.update({'font.size': 11, 'text.color': ink, 'axes.labelcolor': grey,
                         'xtick.color': grey, 'ytick.color': grey, 'mathtext.default': 'regular'})
    fig, grid = plt.subplots(2, 3, figsize=(12, 8.3))
    fig.subplots_adjust(left=.085, right=.972, top=.756, bottom=.131, wspace=.23, hspace=.61)
    fig.text(.046, .93, f'Magnetic shock at N = {n}', weight='bold', size=21)
    fig.text(.046, .886, 'Volume-weighted errors in the central 30% of the shocked layer.', size=12, color=grey)
    fig.text(.046, .83, 'Box length and model', color=grey, weight='bold')
    fig.text(.046, .420, 'Change in mean absolute error from t ≈ 0.45 to 0.60', weight='bold', size=14)
    for i, label in enumerate(('Field per mass  $B_z/ρ$', 'Total pressure', 'Entropy proxy  $p/ρ^γ$')):
        top, bottom = grid[:, i]
        for ax in (top, bottom):
            ax.set_axisbelow(True)
            ax.grid(axis='y', color='#d9e3eb', linewidth=.8)
            ax.spines[:].set_visible(False)
            ax.tick_params(pad=5, length=0)
            ax.yaxis.set_major_locator(MaxNLocator(5))
        top.set_title(label, fontsize=12, loc='left', weight='bold', pad=9, color=ink)
        top.set_xticks([.15, .30, .45, .60])
        top.set_xlim(.145, .605)
        top.set_xlabel('Gas substep end time', labelpad=5)
        top.axvspan(.45, .60, color='#f2f6f9', zorder=0)
        bottom.set_xticks(range(3), ['Transport', 'Heat', 'Between'])
        bottom.axhline(0, color='#8297a6', lw=1.2)
        for j, ((case, mode), (color, style, text)) in enumerate(STYLE.items()):
            bins = runs[case, mode, n].steps
            steps = [step for interval in bins for step in interval]
            t = [step.time + step.dt for step in steps]
            y = [100 * step.stages[-1].fields[i].absolute for step in steps]
            top.plot(t, y, style, color=color, label=text, lw=1.8)
            increments = change(bins[-1], i)
            bottom.bar([x + (j-1.5)*.19 for x in range(3)], [100*increments[k] for k in (2, 4, 5)],
                       width=.17, color=color)
        top.set_ylim(bottom=0)
    grid[0, 0].set_ylabel('Mean absolute error (%)', labelpad=9)
    grid[1, 0].set_ylabel('Percentage points', labelpad=9)
    fig.legend(*grid[0, 0].get_legend_handles_labels(), loc='upper left', bbox_to_anchor=(.259, .86),
               ncol=4, frameon=False, handlelength=3, columnspacing=2.2)
    fig.text(.046, .057, 'Shading marks the late interval. “Between” includes changing cells, volume weights and outer gravity kicks.',
             color=grey, size=10.5)
    fig.text(.046, .028, 'Both magnetic kicks change kinetic energy. Their immediate contributions to these three errors are below plotting precision.',
             color=grey, size=10.5)
    fig.savefig(path, dpi=160)
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    parser.add_argument('--n', type=int, choices=[96, 192], default=192)
    args = parser.parse_args()
    plot(load(), args.n, args.path)
