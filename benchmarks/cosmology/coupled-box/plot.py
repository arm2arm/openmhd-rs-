"""Static scientific figure from the registered C2 histories and reductions."""
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import NullLocator

root = Path(__file__).resolve().parents[3]
data = root/'tests/reference/c2_coupled_box/017de8dcdf'
out = root/'docs/images/c2_coupled_20261213'
out.mkdir(parents=True, exist_ok=True)
runs = {}
for name in ('amended', 'spacing'):
    record = json.loads((data/(name+'.json')).read_bytes())
    if not record['passed']:
        raise ValueError(name)
    runs.update(record['runs'])

ink, muted, grid = '#152c42', '#4b6074', '#dce4ec'
gas, dm, work = '#007b76', '#ba5320', '#4e53a2'
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11,
                     'text.color': ink, 'axes.labelcolor': muted,
                     'xtick.color': muted, 'ytick.color': muted})
fig, (a, b) = plt.subplots(1, 2, figsize=(14, 6), gridspec_kw={'width_ratios': [1.73, 1]})
fig.subplots_adjust(left=.067, right=.97, bottom=.242, top=.69, wspace=.28)
fig.text(.032, .907, 'Gas and dark matter in a periodic 3D box', weight='bold', size=21)
fig.text(.032, .845, 'Fixed comoving gas sites  /  16% gas by mass  /  One shared timestep  /  Zero magnetic field',
         color=muted, size=12)
for ax in (a, b):
    ax.set_axisbelow(True)
    ax.grid(axis='y', color=grid, linewidth=.85)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=7)
a.set_title('Growth error against linear theory', loc='left', pad=25, size=14, weight='bold')
names = ['mode','mode-spatial','warm','warm-spatial-safe','cold16','cold32']
values = 100*np.array([runs[k]['relative_errors'] for k in names])
x = np.array([0, 1, 2.4, 3.4, 4.8, 5.8])
for i, (color, label) in enumerate([(gas, 'Gas'), (dm, 'Dark matter')]):
    bars = a.bar(x+(i-.5)*.37, values[:, i], width=.33, color=color, label=label)
    a.bar_label(bars, fmt='%.3f', size=8.5, padding=4)
a.set_xticks(x, [runs[k]['config'][1]+'³' for k in names])
a.set_ylim(0, .455)
a.set_yticks([0., .1, .2, .3, .4], ['0', '0.1%', '0.2%', '0.3%', '0.4%'])
a.legend(ncol=2, loc='upper right', frameon=False, handlelength=1, columnspacing=1.5)
for u, txt in zip([.5, 2.9, 5.3], ['Cold   ·   PM 32³','Warm   ·   PM 32³','Cold   ·   PM 64³']):
    a.text(u, -.19, txt, transform=a.get_xaxis_transform(), ha='center', color=ink, size=10)
b.set_title('Mismatch in gravitational work', loc='left', pad=25, size=14, weight='bold')
keys = ['offset-fine', 'offset-spatial-half', 'static16', 'static32']
y = [100*abs(runs[k]['face_mismatch']/runs[k]['face_work']) for k in keys]
b.set_yscale('log')
b.set_ylim(.008, 100)
b.set_xlim(-.45,3.96)
b.yaxis.set_minor_locator(NullLocator())
b.set_yticks([.01, .1, 1, 10, 100], ['0.01%', '0.1%', '1%', '10%', '100%'])
xx = [0, 1, 2.3, 3.3]
b.set_xticks(xx, [runs[k]['config'][1]+'³' for k in keys])
for start, label in ((0, 'PM 32³'), (2, 'PM 64³')):
    b.plot(xx[start:start+2], y[start:start+2], 'o-', color=work, markersize=8)
    b.text(xx[start]+.5, -.19, label, transform=b.get_xaxis_transform(), ha='center', size=10)
for x0, y0 in zip(xx, y):
    b.annotate(f'{y0:.3g}%', (x0, y0), xytext=(14 if x0 in (1, 3.3) else 0, 10), textcoords='offset points',
               ha='center', color=work, size=10, weight='bold')
fig.text(.034, .054, 'Counts are per component. Growth uses a = 0.25 to 0.3125. Work compares the gas energy gain with mass crossing faces in the static run.',
         size=10.4, color=muted)
fig.savefig(out/'controls.png', dpi=165, facecolor='white')

# Compare the measured signed errors at fixed spatial and time sampling
# to the independent pressureless prediction from the continuum force law.
soft = json.loads((data.parent/'b6d8eb52f5/softening.json').read_bytes())['runs']
fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.85))
fig.subplots_adjust(left=.085, right=.97, bottom=.242, top=.68, wspace=.25)
fig.text(.032, .902, 'How gravitational softening changes linear growth', weight='bold', size=20)
fig.text(.032, .835, 'Signed error against the unsoftened reference   /   PM 128³   /   Eight intervals   /   a = 0.25 to 0.3125',
         color=muted, size=12)
x = np.arange(3)
for ax, n in zip(axes, (16, 32)):
    ax.set_axisbelow(True)
    ax.grid(axis='y', color=grid, linewidth=.85)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=7)
    ax.set_title(f'{n}³ gas cells + {n}³ particles', loc='left', pad=12, size=13, weight='bold')
    rec = [soft[f'eps{d}-n{n}'] for d in (16, 32, 64)]
    values = np.array([r['signed_error'] for r in rec])*100
    estimate = np.array([r['pressureless_growth']/1.25-1 for r in rec])*100
    ax.axhline(0, color=muted, lw=.9)
    for i, (color, label) in enumerate([(gas, 'Gas'), (dm, 'Dark matter')]):
        bars = ax.bar(x+(i-.5)*.352, values[:, i], width=.31, color=color, label=label)
        ax.bar_label(bars, fmt='%.3f', size=10, padding=9, bbox=dict(facecolor='white', linewidth=0, pad=.3))
    for i, value in enumerate(estimate):
        ax.plot([i-.41, i+.41], [value, value], lw=1.8, color=ink, linestyle=(0, (3, 2)),
                label='Cold spline prediction' if i == 0 else None)
    ax.set_xticks(x, ['1/16', '1/32', '1/64'])
    if n == 16:
        ax.set_ylim(-1.08, .31)
        ticks = [-1., -.75, -.5, -.25, 0, .25]
    else:
        ax.set_ylim(-.205, .073)
        ticks = [-.2, -.15, -.10, -.05, 0, .05]
    ax.set_yticks(ticks, [f'{t:+.2f}%'.replace('-', '−') if t else '0' for t in ticks])
    ax.set_xlabel('Softening length / box size', labelpad=10)
handles, labels = axes[0].get_legend_handles_labels()
axes[1].legend([handles[i] for i in [1,2,0]], [labels[i] for i in [1,2,0]],
               ncol=3, loc='lower right', bbox_to_anchor=(1.03,1.18),
               frameon=False, handlelength=1.6, columnspacing=1.5)
fig.text(.036, .045, 'The panels use different vertical scales. Negative values mean slower growth. Dashes show the pressureless spline prediction.',
         size=10.4, color=muted)
fig.savefig(out/'softening.png', dpi=165, facecolor='white')
