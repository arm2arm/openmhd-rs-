"""Growth of an axisymmetric wave in an isothermal disc with its own gravity.

`growth.py Q [HEIGHT]` prints the largest growth rate over the wave number k.
Units: speed of sound, angular velocity and surface density are 1, so that
G = 1 / (pi Q). The shear is q = 3/2.

The equations are linear in a wave exp(i k x + s t) around the exact vertical
profile between two closed walls. They are solved as a dense eigenvalue problem on a
staggered grid in z. This is the problem of Goldreich & Lynden-Bell (1965).
"""
import sys

import numpy as np


def profile(q, height, count):
    """Density at the cell centres and faces of the grid."""
    g = 1.0 / (np.pi * q)
    steps = 40 * count
    h = 0.5 * height / steps

    def half(middle):
        log, mass = np.log(middle), 0.0
        out = [middle]
        for i in range(steps):
            z = i * h
            a, b = -z - 4 * np.pi * g * mass, np.exp(log)
            c = -(z + h / 2) - 4 * np.pi * g * (mass + h / 2 * b)
            d = np.exp(log + h / 2 * a)
            log, mass = log + h * c, mass + h * d
            out.append(np.exp(log))
        return np.array(out), 2 * mass

    low, high = 1e-3, 1e3
    for _ in range(60):
        middle = np.sqrt(low * high)
        low, high = (middle, high) if half(middle)[1] < 1 else (low, middle)
    up = half(low)[0]
    whole = np.concatenate([up[:0:-1], up])
    return whole[40::80], whole[::80]


def system(k, q, height, count):
    """The matrix of the linear equations, the grid and the density at rest."""
    g = 1.0 / (np.pi * q)
    dz = height / count
    centre, face = profile(q, height, count)
    z = (np.arange(count) + 0.5) * dz
    # Mean of exp(-k |z - z'|) over the source cell.
    apart = np.abs(z[:, None] - z[None, :])
    kernel = np.exp(-k * apart) * 2 * np.sinh(k * dz / 2)
    np.fill_diagonal(kernel, 2 * (1 - np.exp(-k * dz / 2)))
    potential = -2 * np.pi * g / k * kernel / k
    push = np.diag(1 / centre) + potential
    n, m = count, count - 1
    # Unknowns: density, U with u = -i U, v with v = -i V, and w at inner faces.
    a = np.zeros((3 * n + m, 3 * n + m))
    r, u, v, w = slice(0, n), slice(n, 2 * n), slice(2 * n, 3 * n), slice(3 * n, 3 * n + m)
    step = (np.eye(n)[1:] - np.eye(n)[:-1]) / dz
    a[r, u] = -k * np.diag(centre)
    a[r, w] = step.T * face[1:-1]
    a[u, r] = k * push
    a[u, v] = 2 * np.eye(n)
    a[v, u] = -0.5 * np.eye(n)
    a[w, r] = -step @ push
    return a, dz, centre


def rate(k, q, height, count=160):
    """The largest real part of s."""
    values = np.linalg.eigvals(system(k, q, height, count)[0])
    return values[np.argmax(values.real)]


def history(k, q, height, times, count=160):
    """Growth of the surface density of a wave that starts with the same relative
    change at all heights and without motion."""
    a, dz, centre = system(k, q, height, count)
    values, vectors = np.linalg.eig(a)
    start = np.zeros(len(a), complex)
    start[:count] = centre
    parts = np.linalg.solve(vectors, start)
    total = [(vectors[:count] @ (parts * np.exp(values * t))).sum().real for t in times]
    return np.array(total) / centre.sum()


if __name__ == "__main__":
    q = float(sys.argv[1])
    height = float(sys.argv[2]) if len(sys.argv) > 2 else 6.0
    table = [(rate(k, q, height).real, k) for k in np.arange(0.4, 3.01, 0.1)]
    best, k = max(table)
    print(f"Q {q}: growth {best:.5f} at k {k:.2f}")
    for count in (80, 160, 320):
        s = rate(k, q, height, count)
        print(f"  {count} levels: s = {s.real:.5f} {s.imag:+.1e}i")
    times = [0, 1, 2, 3, 4]
    print("  wave at t = 0, 1, 2, 3, 4:", *(f"{x:.4f}" for x in history(k, q, height, times)))
    print("  with 320 levels:          ", *(f"{x:.4f}" for x in history(k, q, height, times, 320)))
