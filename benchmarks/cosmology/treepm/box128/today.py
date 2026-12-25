"""Checks of TODAY_PROTOCOL.md for the 128³ dark matter box.

usage: today.py measure FILE A        one line of JSON for a snapshot (.bin) or particle table (.csv)
       today.py judge ROWS OTHER      apply the limits; OTHER has the rows of the older solver

`measure` needs NumPy. `judge` needs only the standard library.
"""

import json
import math
import sys

COUNT, MASS, BOX, MESH = 128**3, 0.5093952007948054, 50.0, 256
MATTER, HALF_NYQUIST, EPOCHS = 0.308, 32, 60


def growth(a):
    """Linear growth factor of a flat universe with matter and a constant."""
    rate = lambda x: math.sqrt(MATTER / x**3 + 1 - MATTER)
    n = 20000
    # Midpoints in x^(5/2), where the integrand is smooth.
    end = a**2.5
    points = (((i + 0.5) / n * end) ** 0.4 for i in range(n))
    return rate(a) * sum(1 / (x * rate(x)) ** 3 / (2.5 * x**1.5) for x in points) * end / n


def read(path):
    import numpy as np

    if path.endswith(".bin"):
        with open(path, "rb") as f:
            head = f.read(128)
            assert head[:16] == b"openmhd-treepm-1"
            assert int.from_bytes(head[16:24], "little") == COUNT
            rows = np.frombuffer(f.read(), "<f8").reshape(-1, 9)
        ids = rows[:, 1].copy().view("<u8")
        return ids, rows[:, 2], rows[:, 3:6], rows[:, 6:9], float(np.frombuffer(head[24:32], "<f8")[0])
    rows = np.loadtxt(path, delimiter=",", skiprows=1)
    momentum = rows[:, 8:11] if rows.shape[1] == 11 else rows[:, 5:8]
    return rows[:, 0].astype("u8"), rows[:, 1], rows[:, 2:5], momentum, None


def spectrum(x):
    """Mean power in bins one mode wide, 1 to HALF_NYQUIST, in (Mpc/h)³."""
    import numpy as np

    place = x * (MESH / BOX)
    low = np.floor(place).astype(np.int64)
    part = place - low
    mesh = np.zeros(MESH**3)
    for corner in range(8):
        index, weight = np.zeros(len(x), np.int64), np.ones(len(x))
        for axis in range(3):
            up = corner >> axis & 1
            index = index * MESH + (low[:, axis] + up) % MESH
            weight *= part[:, axis] if up else 1 - part[:, axis]
        mesh += np.bincount(index, weight, MESH**3)
    waves = np.fft.rfftn(mesh.reshape((MESH,) * 3) * (MESH**3 / len(x)) - 1) / MESH**3
    n = np.fft.fftfreq(MESH, 1 / MESH)
    nz = np.arange(MESH // 2 + 1)
    window = lambda m: np.sinc(m / MESH) ** 2
    waves /= window(n)[:, None, None] * window(n)[None, :, None] * window(nz)[None, None, :]
    size = np.sqrt(n[:, None, None] ** 2 + n[None, :, None] ** 2 + nz[None, None, :] ** 2)
    twice = np.where((nz == 0) | (nz == MESH // 2), 1.0, 2.0) * np.ones(size.shape)
    power = np.abs(waves) ** 2 * twice
    inside = (size > 0) & (size <= 2)
    largest = float(power[inside].sum() / twice[inside].sum() * BOX**3)
    bins = np.rint(size).astype(int).ravel()
    total = np.bincount(bins, power.ravel()) / np.bincount(bins, twice.ravel())
    return largest, (total[1 : HALF_NYQUIST + 1] * BOX**3).tolist()


def measure(path, a):
    import numpy as np

    ids, mass, x, q, stored = read(path)
    assert stored is None or stored == a, "the file belongs to another epoch"
    good = (
        len(ids) == COUNT
        and np.array_equal(np.sort(ids), np.arange(1, COUNT + 1))
        and bool((mass == MASS).all())
        and bool(np.isfinite(x).all() and np.isfinite(q).all())
        and bool((x >= 0).all() and (x < BOX).all())
    )
    if path.endswith(".csv") and stored is None and a == 0.015625:
        q = q * a  # The initial table holds velocities, q = a v.
    net = [math.fsum(q[:, k]) for k in range(3)]
    sizes = math.fsum(np.sqrt((q * q).sum(axis=1)))
    largest, power = spectrum(x)
    return {"a": a, "complete": good, "net": net, "sizes": sizes, "largest": largest, "power": power}


def judge(rows, other):
    rows = {row["a"]: row for row in rows}
    other = {row["a"]: row for row in other}
    first, last = min(rows), max(rows)
    passed = []

    def check(name, good, text):
        passed.append(good)
        print(f"{name}: {text}, {'pass' if good else 'FAIL'}")

    check("epochs", len(rows) == EPOCHS + 1 and last == 1.0, f"{len(rows) - 1} after the start, last a = {last}")
    check("particles", all(r["complete"] for r in rows.values()), "same particles and masses, finite, inside the box")
    start = rows[first]["net"]
    share = max(math.hypot(*r["net"]) / r["sizes"] for r in rows.values())
    worst = max(math.dist(r["net"], start) / r["sizes"] for r in rows.values())
    check("momentum", worst <= 1e-12, f"largest change {worst:.1e}, largest net share {share:.1e}")
    exact = (growth(0.125) / growth(first)) ** 2
    found = rows[0.125]["largest"] / rows[first]["largest"]
    check("growth to z = 7", abs(found / exact - 1) <= 0.03, f"{found:.2f}, linear theory {exact:.2f} ({found / exact - 1:+.2%})")
    common = sorted(set(rows) & set(other))
    for a in sorted({0.5, common[-1]}):
        apart = [p / o - 1 for p, o in zip(rows[a]["power"], other[a]["power"], strict=True)]
        at = max(range(HALF_NYQUIST), key=lambda i: abs(apart[i]))
        check(f"spectrum at z = {1 / a - 1:.2f}", abs(apart[at]) <= 0.01, f"largest difference {apart[at]:+.4%} in bin {at + 1}")
    print("VERDICT", "pass" if all(passed) else "fail")
    return all(passed)


if __name__ == "__main__":
    if sys.argv[1] == "measure":
        print(json.dumps(measure(sys.argv[2], float(sys.argv[3]))))
    else:
        tables = [[json.loads(line) for line in open(path)] for path in sys.argv[2:4]]
        sys.exit(not judge(*tables))
