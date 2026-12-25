"""A moving Voronoi mesh in 3D: 27 points on prescribed paths, no gas and no field.

    mesh_3d.py OUT.mp4 [FRAME PICTURE.png]

The geometry is a small drawing routine, not the solver.
"""
import math
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from common import film, write
from matplotlib.colors import to_rgba
from mpl_toolkits.mplot3d.art3d import Line3DCollection, Poly3DCollection

FRAMES = 151

initial = np.array([(x, y, z) for x in (.17, .5, .83)
                    for y in (.17, .5, .83) for z in (.17, .5, .83)])
# A smooth, periodic prescribed path in all three axes. No RNG or fluid data.
amplitudes = np.array([.068, .071, .063])
phases = 2 * np.pi * np.column_stack((initial[:, 1] + .35 * initial[:, 2],
                                    initial[:, 2] + .4 * initial[:, 0],
                                    initial[:, 0] + .3 * initial[:, 1]))

def seeds(t):
    return initial + amplitudes * (np.sin(2 * np.pi * t + phases) - np.sin(phases))

box_faces = [
    [(0,0,0),(0,0,1),(0,1,1),(0,1,0)],
    [(1,0,0),(1,1,0),(1,1,1),(1,0,1)],
    [(0,0,0),(1,0,0),(1,0,1),(0,0,1)],
    [(0,1,0),(0,1,1),(1,1,1),(1,1,0)],
    [(0,0,0),(0,1,0),(1,1,0),(1,0,0)],
    [(0,0,1),(1,0,1),(1,1,1),(0,1,1)],
]

def clip(faces, normal, offset):
    result, intersections = [], []
    for poly in faces:
        clipped = []
        for a, b in zip(poly, poly[1:] + poly[:1]):
            da, db = float(a @ normal - offset), float(b @ normal - offset)
            ina, inb = da <= 1e-11, db <= 1e-11
            if ina:
                clipped.append(a)
            if ina != inb:
                q = a + (b-a) * (da / (da-db))
                clipped.append(q)
                intersections.append(q)
        clean = []
        for point in clipped:
            if not clean or np.linalg.norm(point-clean[-1]) > 1e-10:
                clean.append(point)
        if len(clean) > 2 and np.linalg.norm(clean[0]-clean[-1]) < 1e-10:
            clean.pop()
        if len(clean) >= 3:
            result.append(clean)
    cut = []
    for point in intersections:
        if all(np.linalg.norm(point-other) > 1e-9 for other in cut):
            cut.append(point)
    if len(cut) >= 3:
        center = np.mean(cut, axis=0)
        unit = normal / np.linalg.norm(normal)
        basis = np.eye(3)[int(np.argmin(np.abs(unit)))]
        u = np.cross(unit, basis)
        u /= np.linalg.norm(u)
        v = np.cross(unit, u)
        cut.sort(key=lambda p: math.atan2((p-center) @ v, (p-center) @ u))
        result.append(cut)
    return result

def geometry(t):
    points = seeds(t)
    if not (np.isfinite(points).all() and np.min(points) > 0 and np.max(points) < 1):
        raise ValueError('Prescribed generators must remain inside the box')
    cells = []
    for i, p in enumerate(points):
        faces = [[np.array(q, dtype=float) for q in poly] for poly in box_faces]
        for j, q in enumerate(points):
            if i != j:
                faces = clip(faces, q-p, .5 * float(q@q-p@p))
        if not faces:
            raise ValueError('Empty drawing cell')
        cells.append(faces)
    return points, cells


blue, teal, orange = '#70b8d2', '#3b9f9b', '#ef8b54'

def panel(ax, t):
    points, cells = geometry(t)
    edge_rows, face_rows, face_colors = [], [], []
    for i, faces in enumerate(cells):
        p0 = initial[i]
        # Remove a front corner so that the genuine interior cells are visible.
        if p0[0] > .6 and p0[1] < .6 and p0[2] > .6:
            continue
        highlighted = i == 13
        color = orange if highlighted else (teal if p0[2] < .4 else blue)
        alpha = .65 if highlighted else .11
        for polygon in faces:
            face_rows.append(polygon)
            face_colors.append(to_rgba(color, alpha))
            edge_rows.extend((a,b) for a,b in zip(polygon, polygon[1:] + polygon[:1]))
    ax.add_collection3d(Poly3DCollection(face_rows, facecolors=face_colors,
                                        edgecolors='none', zsort='average'), autolim=False)
    ax.add_collection3d(Line3DCollection(edge_rows, colors='#346780',
                                        linewidths=1.1, alpha=.67), autolim=False)
    ax.scatter(*points.T, s=26, color='#17394d', depthshade=False, alpha=.9)
    ax.scatter(*points[13], s=80, color='#b84a28', depthshade=False)
    for i in (4, 10, 13, 16, 22):
        history = np.array([seeds(tau)[i] for tau in np.linspace(0, t, 12)])
        ax.plot(*history.T, color='#db713e', linewidth=2.4, alpha=.9)
    ax.set(xlim=(-.02,1.02), ylim=(-.02,1.02), zlim=(-.02,1.02))
    ax.set_box_aspect((1,1,1))
    ax.set_proj_type('ortho')
    ax.view_init(elev=24, azim=-58)
    ax.set_axis_off()
    ax.set_box_aspect((1, 1, 1), zoom=1.06)


def picture(k, out):
    t = k / (FRAMES - 1)
    f = plt.figure(figsize=(19.2, 10.8), dpi=100, facecolor="#f5f8fb")
    panel(f.add_axes([0.36, 0.0, 0.64, 1.0], projection="3d", facecolor="none"), t)
    write(f, 90, 900, "A moving mesh in 3D", 34, weight="bold", color="#17394d")
    for y, text in ((800, "27 points move on given paths."), (752, "Each one owns the space closest to it."), (704, "As the points move, the cells change shape."),
                    (612, "Orange: one cell in the middle"), (564, "Orange lines: paths of five points"), (516, "One corner is cut away to show the inside.")):
        write(f, 90, y, text, 18, color="#41606f")
    write(f, 90, 330, f"t = {t:.2f}", 28, color="#17394d")
    write(f, 90, 90, "A drawing of the geometry only, without gas or magnetic field", 14, color="#8b5a38")
    f.savefig(out, facecolor=f.get_facecolor())
    plt.close(f)


if __name__ == "__main__":
    if len(sys.argv) > 2:
        picture(int(sys.argv[2]), sys.argv[3])
    else:
        film(sys.argv[1], picture, range(FRAMES), 30, 0, 0.5)
