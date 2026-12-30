"""Does the energy equation of a comoving box close? Heat plus kinetic energy plus the integral of a dW stays the same.

energy.py    prints the table of README.md. Needs only the standard library.

All energies are those of the clock s with ds = dt / a^2: velocities are a^2 dx/dt, W is the potential
energy for comoving distances. Units are 1e10 Msun/h (km/s)^2.
"""

from pathlib import Path

ROWS = Path(__file__).resolve().parent / "rows"
REGISTERED = ROWS.parent.parent / "rows"
G = 43.0187083681447


def ours(path):
    """Scale factor, heat, heat still owed, kinetic energy and integral of a dW, from history.tsv."""
    for line in path.read_text().splitlines():
        a, _, _, heat, owed, kinetic, _, released, *_ = map(float, line.split("\t"))
        yield a, heat, owed, kinetic, released


def arepo(path):
    """The same from the snapshots: scale factor, bodies, heat, kinetic energies of gas and dark matter, W / G."""
    released, last = 0.0, None
    for line in path.read_text().splitlines():
        a, _, *rest = map(float, line.split())
        *heat, gas, dark, potential = rest
        potential *= G
        if last:
            released += 0.5 * (a + last[0]) * (potential - last[1])
        last = (a, potential)
        # Snapshots have dx/dt * sqrt(a) and the heat per physical mass.
        yield a, a**2 * (heat[0] if heat else 0.0), 0.0, a**3 * (gas + dark), released


def open_part(rows):
    """Scale factor, heat, kinetic energy and the energy that came from nowhere."""
    rows = list(rows)
    first = sum(rows[0][1:])
    return [(a, heat, kinetic, heat + owed + kinetic + released - first) for a, heat, owed, kinetic, released in rows]


def table():
    runs = [
        ("This program, 32³", ours(REGISTERED / "angled-32-history.tsv")),
        ("Without the work on moved mass, 32³", ours(ROWS / "no-work-32-history.tsv")),
        ("AREPO, 32³", arepo(ROWS / "arepo-32-energy.tsv")),
        ("AREPO, 32³, dark matter alone", arepo(ROWS / "arepo-dark-32-energy.tsv")),
        ("This program, 64³", ours(REGISTERED / "angled-64-history.tsv")),
        ("AREPO, 64³", arepo(ROWS / "arepo-64-energy.tsv")),
    ]
    yield ["Run", "Heat at z = 0", "Energy from nowhere", "Over the heat", *(f"Over the kinetic energy, z = {z}" for z in (3, 1, 0))]
    for name, rows in runs:
        rows = open_part(rows)
        at = [min(rows, key=lambda row: abs(row[0] - 1 / (1 + z))) for z in (3, 1, 0)]
        _, heat, _, lost = at[-1]
        yield [name, f"{heat / 1e9:.2f}e9" if heat else "", f"{lost / 1e9:+.2f}e9", f"{lost / heat:+.0%}" if heat else "",
               *(f"{lost / kinetic:+.2%}" for _, _, kinetic, lost in at)]


if __name__ == "__main__":
    head, *rows = table()
    print("| " + " | ".join(head) + " |")
    print("|---|" + "---:|" * (len(head) - 1))
    for row in rows:
        print("| " + " | ".join(row) + " |")
