#!/usr/bin/env python3
"""Cold gas that falls onto a plane, in one dimension and in mass coordinates.

    python3 reference.py sheet 128 512 2048      gas alone, from t = 0.1 to 1.5
    python3 reference.py expanding 32 128 512    with dark matter and gravity, from a = 0.1 to 1.5

It shares no code with the moving mesh. Each layer keeps its mass (Godunov's method
with the two-shock solution between layers), and the dark matter consists of sheets.
"""

import sys

import numpy as np

GAMMA, TURN = 5 / 3, 2 * np.pi


def start(n, part, first, speed, sound=1e-3):
    """Edges, masses, velocities and energies of n layers with `part` of all matter."""
    q = np.arange(n + 1) / n
    x = q - first * np.sin(TURN * q) / TURN
    mass = np.full(n, part / n)
    v = speed * np.diff(np.cos(TURN * q)) / TURN**2 * n
    density = mass / part / np.diff(x)
    heat = sound**2 / (GAMMA * (GAMMA - 1)) * density ** (GAMMA - 1)
    return x, mass, v, heat + v * v / 2


def between(x, mass, v, energy):
    """Pressure and velocity at the left edge of each layer, and the longest step."""
    width = np.diff(x)
    density = mass / width
    p = (GAMMA - 1) * density * np.maximum(energy - v * v / 2, 1e-16)
    sound = np.sqrt(GAMMA * p / density)
    left = [np.roll(y, 1) for y in (density, p, v, sound)]
    right = [density, p, v, sound]

    def middle(a, b):
        return (b * left[1] + a * p + a * b * (left[2] - v)) / (a + b)

    def flow(side, middle):
        """Mass flow into a shock, or at the speed of sound."""
        rho, p, _, c = side
        shock = np.sqrt(rho * np.maximum((GAMMA + 1) * middle + (GAMMA - 1) * p, 0) / 2)
        return np.where(middle < p, rho * c, shock)

    faster = (GAMMA + 1) / 4 * np.maximum(left[2] - v, 0)
    a, b = left[0] * (left[3] + faster), density * (sound + faster)
    for _ in range(12):
        p_middle = np.maximum(middle(a, b), 1e-30)
        a, b = flow(left, p_middle), flow(right, p_middle)
    p_middle = np.maximum(middle(a, b), 0)
    v_middle = (a * left[2] + b * v + left[1] - p) / (a + b)
    closing = np.maximum(v_middle - np.roll(v_middle, -1), 0)
    step = min((0.25 * width / sound).min(), (0.2 * width / (closing + 1e-30)).min())
    return np.append(p_middle, p_middle[0]), np.append(v_middle, v_middle[0]), step


def heat(mass, v, energy):
    return (mass * (energy - v * v / 2)).sum()


def sheet(n, t=0.1, end=1.5):
    x, mass, v, energy = start(n, 1.0, t, 1.0)
    while t < end:
        p, u, step = between(x, mass, v, energy)
        dt = min(step, 5e-3, end - t)
        x, t = x + dt * u, t + dt
        v = v - dt / mass * np.diff(p)
        energy = energy - dt / mass * np.diff(p * u)
    print(f"{n:5d} layers, t = {t:.1f}: heat {heat(mass, v, energy):.4e}", flush=True)


def expanding(n, part=0.16, a=0.1, epochs=(0.5, 1.0, 1.2, 1.5)):
    """dx = v ds, dv = a g ds and ds = da / a^1.5, for a mean density of 1 and H = 1 / a^1.5.

    Yields a, the edges, masses, velocities and energies of the layers, and the sheets.
    """
    x, mass, v, energy = start(n, part, a, a**1.5)
    count = 4 * n
    q = (np.arange(count) + 0.5) / count
    dark = q - a * np.sin(TURN * q) / TURN
    dark_v = -(a**1.5) * np.sin(TURN * q) / TURN

    def pull(points):
        """-1.5 (matter between 0 and the point - its share), from both kinds of matter."""
        turns = np.floor(points)
        inside = points - turns
        sheets = np.concatenate([[0], np.sort(dark % 1), [1]])
        steps = np.concatenate([[0], np.arange(count) + 0.5, [count]]) * (1 - part) / count
        edges = np.concatenate([x[:-1] - 1, x[:-1], x + 1])
        gas = (np.arange(3 * n + 1) - n) * part / n
        here = np.interp(inside, sheets, steps) + np.interp(inside, edges, gas)
        return -1.5 * (turns + here - np.interp(0.0, edges, gas) - points)

    for end in epochs:
        while a < end:
            p, u, step = between(x, mass, v, energy)
            later = min(1.002 * a, end)
            ds = 2 / np.sqrt(a) - 2 / np.sqrt(later)
            if step < ds:
                ds, later = step, (1 / np.sqrt(a) - step / 2) ** -2
            strength = ds * (a + later) / 2
            moved = x + ds * u
            dark = dark + ds / 2 * dark_v
            x = x + ds / 2 * u
            kick = strength * pull((x[1:] + x[:-1]) / 2)
            dark_kick = strength * pull(dark)
            v = v - ds / mass * np.diff(p)
            energy = energy - ds / mass * np.diff(p * u) + kick * (v + kick / 2)
            v, x = v + kick, moved
            dark_v = dark_v + dark_kick
            dark, a = dark + ds / 2 * dark_v, later
        kinetic = (mass * v * v).sum() / 2 + (1 - part) * (dark_v**2).mean() / 2
        print(f"{n:5d} layers, a = {a:.2f}: heat {heat(mass, v, energy):.4e}, "
              f"kinetic {kinetic:.4e}", file=sys.stderr, flush=True)
        yield a, x, mass, v, energy, dark


if __name__ == "__main__":
    for number in sys.argv[2:]:
        if sys.argv[1] == "sheet":
            sheet(int(number))
        else:
            list(expanding(int(number)))
