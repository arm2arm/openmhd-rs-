#!/usr/bin/env python3
"""Measures the shock of a collapsing plane wave. See PROTOCOL.md.

    python3 profile.py reference 4096 > rows/reference-4096.json
    python3 profile.py judge rows/reference-4096.json ROWS FOLDER...

`judge` reads the folders of `plane-collapse`, writes what it measured to `ROWS`
and prints each limit of the protocol that applies to the folder.
"""

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collapse"))
import reference  # noqa: E402

GAMMA, TURN = reference.GAMMA, reference.TURN
PART, SOUND, BINS = 0.16, 1e-3, 16
EPOCHS = (0.5, 0.8, 0.9, 0.95, 1.0, 1.05, 1.1, 1.2, 1.35, 1.5)
BEFORE, AFTER = (0.5, 0.8, 0.9, 0.95), (1.2, 1.35, 1.5)
COLD = SOUND**2 / (GAMMA * (GAMMA - 1))
PROFILES = ("density", "speed", "heat", "entropy")


def compressed(a, count=200_000):
    """Total heat before the first shells meet, if nothing but compression warms the gas."""
    q = (np.arange(count) + 0.5) / count
    return PART * COLD * np.mean((1 - a * np.cos(TURN * q)) ** (1 - GAMMA))


def half(x, mass, volume, inward, heat, warmth):
    """Measures one side of the plane, from the plane outwards."""
    edges = np.concatenate([[0], np.cumsum(mass)]) / mass.sum()
    middle = (edges[1:] + edges[:-1]) / 2

    def cut(y):
        total = np.concatenate([[0], np.cumsum(y)])
        return np.diff(np.interp(np.linspace(0, 1, BINS + 1), edges, total))

    m = cut(mass)
    speed = inward / mass
    fastest = int(np.argmax(speed))
    inside = fastest
    while inside > 0 and speed[inside] > speed[fastest] / 2:
        inside -= 1
    front = [0.0, 0.0]
    if speed[inside] <= speed[fastest] / 2:
        part = (speed[inside + 1] - speed[fastest] / 2) / (speed[inside + 1] - speed[inside])
        front = [y[inside + 1] + part * (y[inside] - y[inside + 1]) for y in (middle, x)]
    hottest = int(np.argmax((heat / mass)[: fastest + 1]))
    brake = speed[fastest] - speed[hottest]
    return {
        "density": m / cut(volume) / PART,
        "speed": cut(inward) / m,
        "heat": cut(heat) / m,
        "entropy": cut(warmth) / m,
        "front_mass": front[0],
        "front_place": front[1],
        "jump": (heat / mass)[hottest] / (0.5 * brake**2) if brake > 0 else 0.0,
        "too_cold": mass[warmth / mass < np.log10(0.9)].sum() / mass.sum(),
    }


def fold(q, x):
    """How far the particles that began at q > 0 and went through the plane have come."""
    depth = np.where(q < 0.45, -x, -1.0)
    k = int(np.argmax(depth))
    if depth[k] <= 0 or not 0 < k < len(q) - 1:
        return max(float(depth[k]), 0.0)
    (a, b, c) = np.polyfit(q[k - 1 : k + 2] - q[k], depth[k - 1 : k + 2], 2)
    return float(c - b * b / 4 / a)


def layers(n):
    found = {}
    for a, x, mass, v, energy, dark in reference.expanding(n, PART, epochs=EPOCHS):
        side = slice(0, n // 2)
        heat = (mass * np.maximum(energy - v * v / 2, 1e-16))[side]
        width, m = np.diff(x)[side], mass[side]
        warmth = m * np.log10(heat / m / (COLD * (m / width / PART) ** (GAMMA - 1)))
        row = half((x[1:] + x[:-1])[side] / 2, m, width, -(mass * v)[side], heat, warmth)
        q = (np.arange(len(dark)) + 0.5) / len(dark)
        row["fold"] = fold(q[: len(dark) // 2], dark[: len(dark) // 2])
        row["total"] = float((mass * (energy - v * v / 2)).sum())
        found[f"{a:.2f}"] = row
    return found


def table(path):
    lines = path.read_text().splitlines()
    rows = np.array([[float(x) for x in line.split("\t")] for line in lines[1:]])
    return dict(zip(lines[0].split("\t"), rows.T))


def box(folder):
    found = {}
    for epoch in EPOCHS:
        path = folder / f"gas-{epoch:.2f}.tsv"
        if not path.exists():
            continue
        t, d = table(path), table(folder / f"dark-{epoch:.2f}.tsv")
        x = t["mass_x"] / t["mass"]
        sides = []
        for sign in (1, -1):
            own = np.where(sign * x > 0)[0][::sign]
            sides.append(half(sign * x[own], t["mass"][own], t["volume"][own],
                              -sign * t["momentum"][own], t["heat"][own], t["mass_warmth"][own]))
        row = {key: (sides[0][key] + sides[1][key]) / 2 for key in sides[0]}
        q, place = d["q"], d["x"]
        near, far = q < 0.5, q > 0.5
        row["fold"] = (fold(q[near], place[near])
                       + fold((1 - q[far])[::-1], (1 - place[far])[::-1])) / 2
        row["total"], row["owed"] = float(t["heat"].sum()), float(t["owed"].sum())
        row["sideways"] = float(t["sideways"].sum())
        row["spread"] = float(d["spread"].max())
        found[f"{epoch:.2f}"] = row
    return found


def errors(row, wanted):
    """Mean difference in 16 parts of equal mass."""
    a, b = ({key: np.array(r[key]) for key in PROFILES} for r in (row, wanted))
    return {
        "density": float(np.mean(abs(a["density"] / b["density"] - 1))),
        "speed": float(np.mean(abs(a["speed"] - b["speed"])) / abs(b["speed"]).max()),
        "heat": float(np.sum(abs(a["heat"] - b["heat"])) / np.sum(b["heat"])),
        "entropy": float(np.mean(abs(a["entropy"] - b["entropy"]))),
        "front_mass": abs(row["front_mass"] - wanted["front_mass"]),
        "front_place": abs(row["front_place"] / wanted["front_place"] - 1),
        "fold": abs(row["fold"] / wanted["fold"] - 1) if wanted["fold"] else 0.0,
        "total": row["total"] / wanted["total"] - 1,
    }


# For 64 and 128 cells along the box.
LIMITS = {
    "total": (0.10, 0.05),
    "front_mass": (2 / 64, 2 / 128),
    "front_place": (0.30, 0.15),
    "density": (0.15, 0.10),
    "speed": (0.02, 0.01),
    "heat": (0.20, 0.10),
    "entropy": (0.40, 0.25),
    "fold": (0.10, 0.05),
}


def judge(wanted, name, found, side):
    def say(what, value, good):
        print(f"{name}\t{what}\t{value:.4g}\t{'pass' if good else 'FAIL'}")

    which = {64: 0, 128: 1}.get(side)
    if which is None:
        return
    for a in BEFORE:
        row = found[f"{a:.2f}"]
        more = row["total"] - compressed(a)
        if a < 0.95:
            say(f"a={a} heat over compression", more / compressed(a), abs(more) <= 0.1 * compressed(a))
        else:
            late = wanted["1.10"]["total"]
            say(f"a={a} excess over heat at 1.1", more / late, abs(more) <= 0.01 * late)
        say(f"a={a} too cold", row["too_cold"], row["too_cold"] <= 0.01)
    for a in AFTER:
        if f"{a:.2f}" not in found:
            say(f"a={a} reached", 0, False)
            continue
        row = found[f"{a:.2f}"]
        for key, limit in LIMITS.items():
            value = row["errors"][key]
            say(f"a={a} {key}", value, abs(value) <= limit[which])
    if "1.50" in found:
        jump = found["1.50"]["jump"]
        say("a=1.5 jump", jump, 0.85 <= jump <= 1.10)


def plain(value):
    if isinstance(value, dict):
        return {key: plain(x) for key, x in value.items()}
    if isinstance(value, (list, np.ndarray)):
        return [float(f"{x:.6g}") for x in value]
    return float(f"{value:.6g}")


def main():
    if sys.argv[1] == "reference":
        json.dump(plain(layers(int(sys.argv[2]))), sys.stdout, indent=1)
        return
    wanted = json.loads(Path(sys.argv[2]).read_text())
    rows = {}
    for name in sys.argv[4:]:
        folder = Path(name)
        if folder.suffix == ".json":
            found, side = json.loads(folder.read_text()), 0
        else:
            found = box(folder)
            side = len(table(folder / "dark-0.50.tsv")["q"])
        for a, row in found.items():
            row["errors"] = errors(row, wanted[a])
        rows[folder.stem] = plain(found)
        judge(wanted, folder.name, found, side)
    Path(sys.argv[3]).write_text(json.dumps(rows, indent=1) + "\n")


if __name__ == "__main__":
    main()
