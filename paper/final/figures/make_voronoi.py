"""Reproduce the dust projections and the true z = 0 sections of the 3D cells.

Run from a scratch directory with D.bin and W.bin (snap-0050.bin), and
D.restart and W.restart (restart.bin at Ωt = 100). See the dust-layer README.
Needs NumPy, SciPy, matplotlib and rustc. No time evolution.
"""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys

import numpy as np
from scipy.spatial import ConvexHull, cKDTree

HASHES = {
    'D': ('30befad574ad006e9dd5fa281af78b97f84a0c7ead087d93fc9dfd856d042ae3',
          'de42578cfb1c83b03c84895ab5ba96322ccd218af7aa28f2eaf71e7ec62382b3'),
    'W': ('1ea7818de0b44ef6a0535a95bd18da9e9c32bb20ef2cccefb44b05f3bf3fd0c5',
          '638ddd9fde1280c559a71408ae0f7f73842ab16a0e75bf85a5a332dec764ff4a')
}


def load(name):
    raw, saved = (Path(name + suffix).read_bytes() for suffix in ('.bin', '.restart'))
    if tuple(hashlib.sha256(buf).hexdigest() for buf in (raw, saved)) != HASHES[name]:
        raise ValueError('Wrong picture or checkpoint')
    if hashlib.sha256(saved[:-32]).digest() != saved[-32:]:
        raise ValueError('Bad checkpoint checksum')
    n, t = struct.unpack_from('<Qd', raw)
    # See DiscBox::to_bytes in crates/galaxy-sim/src/restart.rs.
    if struct.unpack_from('<8sQ', saved) != (b'discbx01', 18):
        raise ValueError('Unrecognised checkpoint')
    header = np.frombuffer(saved, '<f8', 31)
    w, length, height, shear, moved = header[26:31]
    if (t, header[20], length, height, shear) != (100, 100, w, 6, 1.5):
        raise ValueError('Different box or time')
    if struct.unpack_from('<Q', saved, 33*8)[0] != n:
        raise ValueError('Different counts')
    cells = np.frombuffer(saved[34*8:-32], '<f8').reshape(n, 16)
    q = np.frombuffer(raw, '<f4', offset=16).reshape(n, 10).astype(float)
    np.testing.assert_array_equal(q[:, 3], cells[:, 3].astype('f'))
    np.testing.assert_allclose(q[:, 9] * q[:, 3] / q[:, 4], cells[:, 12], rtol=2e-7, atol=1e-25)
    sites = cells[:, :3] - [w/2, w/2, height/2]
    return np.column_stack((sites, q[:, 9])), w, moved, cells[:, 12].sum()


def periodic(sites, w, moved):
    # Upper bound on distance to the closest generator anywhere in the
    # closed box. Sample at cube centres and add half a cube diagonal.
    h = 0.2
    x = np.arange(round(w/h))*h + (h-w)/2
    yx = np.stack(np.meshgrid(x, x), axis=-1).reshape(-1, 2)
    tree = cKDTree(sites[:, :3])
    far = max(tree.query(np.column_stack((yx, np.full(len(yx), z))), workers=6)[0].max()
              for z in np.arange(30)*h - 2.9)
    radius = far + h*np.sqrt(3)/2 + 1e-8
    if radius >= w/2 or abs(moved) > 1e-8:
        raise ValueError('Unexpected covering radius or shear offset')
    copies = []
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            image = sites + [w*i, w*j + i*moved, 0, 0]
            copies.append(image[(np.abs(image[:, :2]) <= w/2 + radius).all(axis=1)])
    return np.concatenate(copies), radius


def section(sites, w, radius):
    # At z=0 the squared distance to (a,b,c) is (x-a)^2+(y-b)^2+c^2.
    # This is a weighted power diagram. Its vertices are the negative
    # half-slopes of the lower hull of (a,b,a²+b²+c²).
    xyz = sites[np.abs(sites[:, 2]) <= radius, :3]
    lifted = np.column_stack((xyz[:, :2], np.sum(xyz**2, axis=1)))
    hull = ConvexHull(lifted)
    eq = hull.equations
    lower = eq[:, 2] < -1e-13
    xy = np.zeros_like(eq[:, :2])
    xy[lower] = -eq[lower, :2] / (2 * eq[lower, 2, None])
    a, f = np.nonzero(lower[:, None] & lower[hull.neighbors])
    b = hull.neighbors[a, f]
    use = a < b
    edges = np.stack((xy[a[use]], xy[b[use]]), axis=1)
    # Clip each line to the physical faces before testing equidistance.
    p, v = edges[:, 0], edges[:, 1] - edges[:, 0]
    with np.errstate(divide='ignore', invalid='ignore'):
        lo, hi = (-w/2-p)/v, (w/2-p)/v
    u0 = np.maximum(0, np.minimum(lo, hi).max(axis=1))
    u1 = np.minimum(1, np.maximum(lo, hi).min(axis=1))
    ok = u1 > u0
    limits = np.stack((u0[ok], u1[ok]), axis=1)
    edges = p[ok, None, :] + limits[:, :, None]*v[ok, None, :]
    mid = edges.mean(axis=1)
    dist = cKDTree(sites[:, :3]).query(np.column_stack((mid, np.zeros(len(mid)))), k=2)[0]
    error = np.max(np.abs(dist[:, 0] - dist[:, 1]))
    if error > 1e-8 or not len(edges):
        raise ValueError('Edge is not an equidistant locus in the 3D mesh')
    print('midplane segments', len(edges), 'max distance mismatch', error, flush=True)
    return edges


def integrate(sites, radius, width, n, centre=(0, 0)):
    x, y = np.array(centre) - width/2
    take = (np.abs(sites[:, :2]-centre) < width/2 + radius).all(axis=1)
    proc = subprocess.run(['./rays', str(x), str(y), str(width), str(radius), str(n), '8'],
                          input=sites[take].astype('<f8').tobytes(), stdout=subprocess.PIPE, check=True)
    return np.frombuffer(proc.stdout, '<f8').reshape(n, n)


def prepare(name):
    cells, w, moved, mass = load(name)
    sites, radius = periodic(cells, w, moved)
    print(name, 'time 100, side', w, 'cover bound', radius, 'sites', len(sites), flush=True)
    edges = section(sites, w, radius)
    n = 1000 if name == 'D' else 1500
    projection = integrate(sites, radius, w, n)
    err = projection.mean()*w*w/mass - 1
    print(name, 'relative mass error from pixel sampling', err, flush=True)
    if abs(err) > 1e-3:
        raise ValueError('Refine projected pixels')
    zoom = integrate(sites, radius, 4., 840)
    np.savez_compressed(name + '-cells.npz', width=w, edges=edges, mean=mass/w**2,
                        projection=projection.astype('f'), zoom=zoom.astype('f'))


if __name__ == '__main__' and '--prepare' in sys.argv:
    subprocess.run(['rustc', '--edition', '2024', '-O', str(Path(__file__).with_name('rays.rs')),
                    '-o', 'rays'], check=True)
    for run in 'DW':
        prepare(run)

def draw(name, overlay=True):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    from matplotlib.colors import LogNorm
    from matplotlib.patches import Rectangle
    from matplotlib.ticker import FixedLocator

    with np.load(name + '-cells.npz') as data:
        w, mean, edges = float(data['width']), float(data['mean']), data['edges']
        maps = data['projection'], data['zoom']
    plt.rcParams.update({'font.size': 13, 'font.family': 'DejaVu Sans',
                         'text.color': '#172c40', 'axes.labelcolor': '#23394e',
                         'xtick.color': '#405466', 'ytick.color': '#405466'})
    fig = plt.figure(figsize=(13.2, 7.72), facecolor='white')
    positions = [0.063, 0.553]
    for i, (values, size) in enumerate(zip(maps, (w, 4.))):
        ax = fig.add_axes([positions[i], .19, .404, .404*13.2/7.72])
        lim = size/2
        density = ax.imshow(values/mean, extent=[-lim, lim, -lim, lim], origin='lower',
                            norm=LogNorm(.01, 12), cmap='magma', interpolation='nearest')
        if i or overlay:
            show = (edges.min(axis=1) <= lim).all(axis=1) & (edges.max(axis=1) >= -lim).all(axis=1)
            for color, lw, alpha in [('#101327', 1.05, .73), ('#efffff', .48, .94)]:
                if not i:
                    lw *= .36 if name == 'D' else .23
                    alpha *= .66
                ax.add_collection(LineCollection(edges[show], colors=color, alpha=alpha,
                                                  linewidths=lw, capstyle='round'))
        if not i:
            for color, lw in [('#142637', 3.2), ('#64f0e2', 1.95)]:
                ax.add_patch(Rectangle((-2, -2), 4, 4, ec=color, fill=False, lw=lw))
        ax.set(xlim=(-lim, lim), ylim=(-lim, lim), xlabel=r'Radial position  $x/H_0$',
               ylabel=r'Orbital position  $y/H_0$')
        ax.set_xticks(np.linspace(-lim,lim,5))
        ax.set_yticks(np.linspace(-lim,lim,5))
        ax.tick_params(length=3.0, pad=4, labelsize=11.5)
        for spine in ax.spines.values():
            spine.set_color('#485c70')
        title = 'Full dust column' if not i else 'Midplane Voronoi cells'
        fig.text(positions[i], .94, title, size=17.5, weight='bold')
        caption = (f'Run {name}   ·   {int(w)} × {int(w)} H₀   ·   Ωt = 100' if not i
                   else 'Central 4 × 4 H₀   ·   outlines at z = 0')
        fig.text(positions[i], .902, caption, size=12, color='#476176')
    cb = fig.colorbar(density, cax=fig.add_axes([.38, .052, .577, .022]),
                      orientation='horizontal', extend='both', extendfrac=.018)
    ticks = [.01, .03, .1, .3, 1, 3, 10]
    cb.set_ticks(ticks, labels=['0.01', '0.03', '0.1', '0.3', '1', '3', '10'])
    cb.ax.xaxis.set_minor_locator(FixedLocator([]))
    cb.ax.tick_params(length=3, labelsize=11, pad=3)
    cb.outline.set_linewidth(.45)
    fig.text(.063, .054, r'Dust column  $\Sigma_\mathrm{d}\,/\,\langle\Sigma_\mathrm{d}\rangle$', size=14)
    out = ('voronoi-' if overlay else 'v20_voronoi_') + name
    fig.savefig(out+'.png', dpi=200)
    plt.close(fig)


if __name__ == '__main__':
    for run in 'DW':
        draw(run)
        draw(run, False)
