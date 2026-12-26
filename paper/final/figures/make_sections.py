"""Check the slice independently and compare local densities to the column.
Run after make_voronoi.py --prepare from the same directory.
"""
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
from matplotlib.collections import LineCollection
from matplotlib.colors import LogNorm
import matplotlib.pyplot as plt
import numpy as np
from scipy.spatial import cKDTree
from scipy.stats import spearmanr

from make_voronoi import load


def audit(name):
    sites, w, _, _ = load(name)
    q = np.fromfile(name + '.bin', '<f4', offset=16).reshape(-1, 10).astype(float)
    centred = q[:, :3] - [w/2, w/2, 3]
    size = np.cbrt(q[:, 3]/q[:, 4])
    radius = np.cbrt(3/(4*np.pi))*size
    offset = np.linalg.norm(sites[:, :3] - centred, axis=1)/radius
    near = np.abs(centred[:, 2]) < 0.25
    gas, dust = q[near, 4], q[near, 9]
    with np.load(name + '-cells.npz') as data:
        full, zoom, edges = data['projection'], data['zoom'], data['edges']
    ix, iy = np.floor((centred[near, :2]/w + 0.5)*len(full)).astype(int).T
    column = full[iy % len(full), ix % len(full)]
    print(name, 'all cells', len(q), 'near midplane', sum(near))
    print('offset/radius median, p95, p99, max', np.quantile(offset, [.5, .95, .99, 1]))
    print('fractions above 0.225 R, 0.275 R', (offset > .225).mean(), (offset >= .275).mean())
    print('rank correlations of width with gas, dust and dust column',
          [round(float(spearmanr(size[near], d).statistic), 6) for d in (gas, dust, column)])
    lo, hi = np.quantile(gas, [.25, .75])
    print('gas quartile cuts', lo, hi, 'median width of lowest and highest quartiles',
          np.median(size[near][gas <= lo]), np.median(size[near][gas >= hi]))

    # Compare projection with a second method at 49 independent sightlines.
    # All lines are at least 8 H0 from the horizontal boundaries.
    tree = cKDTree(sites[:, :3])
    x = (np.arange(len(zoom)) + .5)*4/len(zoom) - 2
    selected = np.arange(60, len(x), 120)
    xx, yy = np.meshgrid(x[selected], x[selected])
    nz = 8192
    rays = np.column_stack((np.repeat(xx.ravel(), nz), np.repeat(yy.ravel(), nz),
                            np.tile((np.arange(nz) + .5)*6/nz - 3, xx.size)))
    index = tree.query(rays, workers=6)[1]
    direct = q[index, 9].reshape(-1, nz).mean(axis=1)*6
    exact = zoom[np.ix_(selected, selected)].ravel()
    error = np.sum(abs(direct-exact))/np.sum(exact)
    print('49-ray relative L1 difference', error)
    if error > .005:
        raise ValueError('inconsistent line integrals')

    xx, yy = np.meshgrid(x, x)
    points = np.column_stack((xx.ravel(), yy.ravel(), np.zeros(xx.size)))
    ix = tree.query(points, workers=6)[1].reshape(xx.shape)
    # Every raster transition in either direction must be crossed by
    # a line of the geometric section. Check at the same pixel centres.
    show = (edges.min(axis=1) < 2).all(axis=1) & (edges.max(axis=1) > -2).all(axis=1)
    local = edges[show]
    for axis in (0, 1):
        a, b = local[:, 0], local[:, 1]
        hits = np.zeros_like(ix, bool)
        for u, v in zip(a, b):
            i, j = np.searchsorted(x, sorted((u[axis], v[axis])))
            if i == j:
                continue
            t = (x[i:j] - u[axis])/(v[axis] - u[axis])
            cross = u[1-axis] + t*(v[1-axis]-u[1-axis])
            k = np.searchsorted(x, cross)
            keep = (k > 0) & (k < len(x))
            hits[k[keep], np.arange(i, j)[keep]] = True
        labels = ix if axis == 0 else ix.T
        changes = labels[1:] != labels[:-1]
        misses = np.count_nonzero(changes & ~hits[1:])
        print('axis', axis, 'cell transitions', changes.sum(), 'missing edges', misses)
        if misses:
            raise ValueError('missing section edges')
    return [q[ix, 4], q[ix, 9], zoom], local


def draw(name):
    panels, local = audit(name)
    plt.rcParams.update({'font.size': 13, 'font.family': 'DejaVu Sans', 'text.color': '#163147',
                         'xtick.color': '#395267', 'ytick.color': '#395267', 'axes.labelcolor': '#23394e'})
    fig = plt.figure(figsize=(15, 5.95))
    titles = ['Gas at z = 0', 'Dust at z = 0', 'Dust through the box']
    for i, (values, title) in enumerate(zip(panels, titles)):
        pos = .055 + .32*i
        ax = fig.add_axes([pos, .255, .282, .282*15/5.95])
        picture = ax.imshow(values/values.mean(), extent=(-2, 2, -2, 2), origin='lower',
                            norm=LogNorm(.04, 6), cmap='magma', interpolation='nearest')
        for col, lw, alpha in [('#101327', 1.05, .72), ('#efffff', .48, .93)]:
            ax.add_collection(LineCollection(local, colors=col, alpha=alpha, linewidths=lw))
        ax.set(xlim=(-2, 2), ylim=(-2, 2), xlabel=r'$x/H_0$', xticks=range(-2,3), yticks=range(-2,3))
        if i == 0:
            ax.set_ylabel(r'$y/H_0$')
        ax.set_title(title, fontsize=16, weight='bold', pad=9)
    cb = fig.colorbar(picture, cax=fig.add_axes([.45, .069, .513, .026]),
                      orientation='horizontal', extend='both', extendfrac=.017)
    cb.set_ticks([.05, .1, .3, 1, 3, 6], labels=['0.05', '0.1', '0.3', '1', '3', '6'])
    cb.ax.minorticks_off()
    fig.text(.055, .074, f'Run {name}   ·   Ωt = 100   ·   Each field / its panel mean', size=14)
    out = Path('v20_section_' + name + '.png')
    fig.savefig(out, dpi=180, bbox_inches='tight', pad_inches=.12)
    plt.close(fig)


if __name__ == '__main__':
    for run in 'DW':
        draw(run)
