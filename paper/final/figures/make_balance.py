"""Figures of the load balance. Run from paper/final:

    python3 figures/make_balance.py [RUN8.bin]

RUN8.bin comes from `owner-map 8 START.bin RUN8.bin`, see
benchmarks/cosmology/treepm/owner-map/README.md. With it the script first
rewrites data/load-balance-8.npz, from which both figures are drawn.
Needs NumPy and Matplotlib.
"""

import sys

import numpy as np
from make_v6 import HERE, INK, ROOT, SOFT, plt, save
from matplotlib.collections import LineCollection

DATA = ROOT / "paper/final/data/load-balance-8.npz"
RANKS, LEVELS, BITS = 8, 8, 21
COLORS = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]


def hilbert(cells, bits=BITS):
    """Place of each cell on the Peano-Hilbert curve (Skilling 2004), written
    independently of crates/mhd-parallel/src/partition.rs."""
    x = [cells[:, i].astype(np.uint64) for i in range(3)]
    one = np.uint64(1)
    for bit in range(bits - 1, 0, -1):
        mask = np.uint64(1 << bit)
        for i in range(3):
            swap = (x[0] ^ x[i]) & (mask - one)
            on = (x[i] & mask) != 0
            first = np.where(on, x[0] ^ (mask - one), x[0] ^ swap)
            if i:
                x[i] = np.where(on, x[i], x[i] ^ swap)
            x[0] = first
    x[1] ^= x[0]
    x[2] ^= x[1]
    turn = np.zeros_like(x[0])
    for bit in range(bits - 1, 0, -1):
        turn ^= np.where((x[2] & np.uint64(1 << bit)) != 0, np.uint64((1 << bit) - 1), np.uint64(0))
    key = np.zeros_like(x[0])
    for bit in range(bits - 1, -1, -1):
        for i in range(3):
            key = (key << one) | (((x[i] ^ turn) >> np.uint64(bit)) & one)
    return key


def keys(place):
    return hilbert(np.minimum((place % 2.0 / 2.0 * 2**BITS).astype(np.uint64), 2**BITS - 1))


def reduce(path):
    raw = np.fromfile(path, "u1")
    count = 32**3
    size = 8 * (2 + RANKS) + 4 * (4 + LEVELS) * count
    raw = raw.reshape(-1, size)
    head = raw[:, : 8 * (2 + RANKS)].copy().view("<f8")
    table = raw[:, 8 * (2 + RANKS):].copy().view("<f4").reshape(-1, count, 4 + LEVELS)
    ratio, rows, strays = [], [], 0
    for (a, finest, *busy), t in zip(head[1:], table[1:]):
        # A step makes three force calculations for all particles and 2^(k-1)
        # for those on clocks of at least k.
        deepest = int(np.log2(finest))
        work = 3.0 * t[:, 4] + sum(2.0 ** (k - 1) * t[:, 4 + min(k, 7)] for k in range(1, deepest + 1))
        if deepest == 0:
            work = t[:, 4].astype(float)
        key = keys(t[:, :3].astype(float))
        order = np.argsort(key, kind="stable")
        owner = t[order, 3].astype(int)
        whole = np.repeat(np.arange(RANKS), np.bincount(owner, minlength=RANKS))
        strays += int((owner != whole).sum())
        volume = (key >> np.uint64(3 * BITS - 3)).astype(int)
        number = np.empty(count, int)
        number[order] = np.arange(count) * RANKS // count
        share = [np.bincount(q, work, RANKS) / work.sum() * RANKS for q in (volume, number)]
        share.append(np.array(busy) / np.mean(busy))
        rows.append(share)
        ratio.append((a, work.sum() / sum(busy)))
    print("particles off their stretch of the curve:", strays, "in", len(rows), "frames")
    print("work found again: %.3f to %.3f" % (min(r[1] for r in ratio), max(r[1] for r in ratio)))
    at = [0, len(table) - 1]
    np.savez_compressed(
        DATA, a=np.array([r[0] for r in ratio]), share=np.array(rows, "f4"), epochs=head[at, 0],
        place=np.floor(table[at, :, :3] % 2.0 * 2**15).astype("u2"), owner=table[at, :, 3].astype("u1"))


def view(points, turn=0.62, tilt=0.42):
    c, s, u, v = np.cos(turn), np.sin(turn), np.cos(tilt), np.sin(tilt)
    q = (points - 1.0) @ np.array([[c, s, 0], [-s * v, c * v, u], [-s * u, c * u, -v]]).T
    return q[:, :2] * (9 / (9 + q[:, 2]))[:, None], q[:, 2]


def frame(panel, behind):
    corner = np.array([[x, y, z] for x in (0, 2) for y in (0, 2) for z in (0, 2)], float)
    flat, depth = view(corner)
    far = np.argmax(depth)
    for i in range(8):
        for j in range(i + 1, 8):
            if (corner[i] != corner[j]).sum() == 1 and (far in (i, j)) == behind:
                panel.plot(*flat[[i, j]].T, color="#bbbbbb" if behind else "#777777", lw=0.5,
                           zorder=0 if behind else 9)
    panel.set(xlim=(-1.62, 1.62), ylim=(-1.78, 1.55), aspect="equal")
    panel.axis("off")


def dots(panel, place, owner, size):
    flat, depth = view(place)
    order = np.argsort(-depth)
    fade = np.clip((depth[order] + 1.6) / 3.2, 0, 1)[:, None] * 0.55
    rgb = np.array([[int(c[i: i + 2], 16) / 255 for i in (1, 3, 5)] for c in COLORS])[owner[order]]
    frame(panel, True)
    panel.scatter(*flat[order].T, s=size, c=rgb + (1 - rgb) * fade, lw=0)
    frame(panel, False)


def space(data):
    place, owner = (data["place"] + 0.5) / 2.0**15, data["owner"]
    figure = plt.figure(figsize=(7.1, 5.9))
    big = [figure.add_axes([i / 3, 0.555, 1 / 3, 0.40]) for i in range(3)]
    # The curve through 8^3 cells, coloured by the owner of the particles there.
    n = 8
    cells = np.array([[x, y, z] for x in range(n) for y in range(n) for z in range(n)])
    line = cells[np.argsort(hilbert(cells << (BITS - 3)))]
    now = keys(place[1])
    first = np.array([now[owner[1] == r].min() for r in range(RANKS)])
    spots = (line + 0.5) * 2 / n
    who = np.searchsorted(first, keys(spots), side="right") - 1
    flat, depth = view(spots)
    pairs = np.stack([flat[:-1], flat[1:]], 1)
    middle = (depth[1:] + depth[:-1]) / 2
    order = np.argsort(-middle)
    frame(big[0], True)
    big[0].add_collection(LineCollection(pairs[order], colors=[COLORS[r] for r in who[:-1][order]],
                                         linewidths=(1.9 - 0.35 * middle[order]), capstyle="round"))
    frame(big[0], False)
    for panel, k in zip(big[1:], (0, 1)):
        dots(panel, place[k], owner[k], 1.1)
    for panel, title in zip(big, ("a  Peano\N{EN DASH}Hilbert curve, cut in 8 pieces", "b  Particles at $z=9$", "c  Particles at $z=0$")):
        panel.set_title(title, loc="center", y=0.97)
    for r in range(RANKS):
        panel = figure.add_axes([(r % 4) / 4, 0.25 - 0.25 * (r // 4), 0.25, 0.22])
        mine = owner[1] == r
        dots(panel, place[1][mine], owner[1][mine], 0.7)
        panel.set_title(f"process {r + 1}", loc="center", y=0.93, fontsize=8, color=SOFT)
    figure.text(0.012, 0.515, "d  The same particles at $z=0$, one process at a time", fontsize=9, color=INK)
    figure.savefig(HERE / "v8_balance_space.png", dpi=260, bbox_inches="tight", pad_inches=0.02)
    plt.close(figure)


def work(data):
    a, share = data["a"], data["share"]
    names = ("equal volume", "equal number", "measured work")
    figure = plt.figure(figsize=(7.1, 2.7), layout="constrained")
    grid = figure.add_gridspec(1, 5, width_ratios=(1, 1, 1, 0.08, 2.1))
    before = None
    for i, name in enumerate(names):
        panel = before = figure.add_subplot(grid[i], sharey=before)
        panel.bar(range(1, 9), share[-1, i], color=COLORS, width=0.78)
        panel.axhline(1, color=INK, lw=0.8)
        panel.grid(axis="x", visible=False)
        panel.set_title(name, fontsize=8)
        panel.set_xticks(range(1, 9))
        panel.tick_params(axis="x", labelsize=7, length=0)
        panel.tick_params(axis="y", labelleft=i == 0)
        panel.text(0.97, 0.95, f"max {share[-1, i].max():.2f}", transform=panel.transAxes, ha="right", va="top")
        if i == 0:
            panel.set_ylabel("work / mean at $z=0$")
        if i == 1:
            panel.set_xlabel("process")
    before.set_ylim(0, 2.25)
    panel = figure.add_subplot(grid[4])
    for i, shade in enumerate(("#999999", "#555555", COLORS[0])):
        panel.plot(a, share[:, i].max(1), color=shade)
    for name, x, y in zip(names, (0.42, 0.98, 0.98), (1.62, 1.25, 1.08)):
        panel.text(x, y, name, ha="right")
    panel.set(xscale="log", xlim=(0.1, 1.02), ylim=(0.95, 2.1), xlabel="scale factor $a$", title="busiest process, work / mean")
    panel.set_xticks([0.1, 0.2, 0.5, 1], ["0.1", "0.2", "0.5", "1"])
    panel.minorticks_off()
    save(figure, "v8_balance_work.pdf")
    print("busiest at z = 0:", share[-1].max(1).round(3), "over all frames:", share.max((0, 2)).round(3))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        reduce(sys.argv[1])
    with np.load(DATA) as stored:
        space(stored)
        work(stored)
