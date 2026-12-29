"""Read the galaxy checkpoint. Positions in kpc, speeds in km/s, masses in Msun."""

import hashlib
import math
import struct
from pathlib import Path

KPC = 3.085677581491367e19
YR = 365.25 * 86400
KM_S_TO_KPC_YR = 1000 * YR / KPC
SHELLS = {20: 10, 200: 40}


def measure(path, myr, wind, previous):
    data = Path(path).read_bytes()
    if data[:8] != (b"galaxy07" if wind else b"galaxy06"):
        raise ValueError("unexpected feedback model")
    if hashlib.sha256(data[:-32]).digest() != data[-32:]:
        raise ValueError("damaged checkpoint")

    def count(i):
        return struct.unpack_from("<Q", data, i * 8)[0]

    def value(i):
        return struct.unpack_from("<d", data, i * 8)[0]

    if abs(value(11) / KM_S_TO_KPC_YR / 1e6 - myr) > 1e-8:
        raise ValueError("time mismatch")
    gravity = value(1)
    n = count(41)
    end = 42 + 13 * n
    nb = count(end)
    head = end + 1 + 11 * nb
    if len(data) != 8 * (head + (13 + n if wind else 0)) + 32:
        raise ValueError("incomplete state")
    if wind and (value(head), value(head + 1), count(head + 12)) != (0.25, 2, n):
        raise ValueError("wind parameters or cell count")
    gas = list(struct.iter_unpack("<Q12d", memoryview(data)[8 * 42:8 * end]))
    bodies = list(struct.iter_unpack("<QQ9d", memoryview(data)[8 * (end + 1):8 * head]))
    old = [b for b in bodies if b[1] in (1, 2)]
    mass = math.fsum(b[2] for b in old)
    origin = [math.fsum(b[2] * b[i] for b in old) / mass for i in range(5, 11)]
    x, y, z, vx, vy, vz = origin

    # Process particles and gas outside-in. Interior shells contribute as a
    # point mass. Exterior shells contribute a constant potential, even far
    # outside the diagnostic radius. Masses in this loop are in 1e10 Msun.
    sources = [(math.dist(b[5:8], origin[:3]), b[2], -1) for b in bodies]
    sources.extend((math.dist(q[1:4], origin[:3]), q[4], i) for i, q in enumerate(gas))
    enclosed = math.fsum(s[1] for s in sources)
    exterior = 0.0
    shells = {r: dict(cells=0, mass=0.0, out=0.0, inward=0.0, unbound_out=0.0,
                      unbound_outside=0.0, crossings=0, crossed_mass=0.0,
                      max_speed_ratio=0.0) for r in SHELLS}
    slab = dict(cells=0, mass=0.0, out=0.0, inward=0.0, unbound_out=0.0)
    current = {}
    unbound = 0.0

    def flux(region, speed, width):
        region["cells"] += 1
        region["mass"] += msun
        rate = msun * abs(speed) * KM_S_TO_KPC_YR / width
        region["out" if speed > 0 else "inward"] += rate
        if speed > 0 and free:
            region["unbound_out"] += rate

    for r, m, i in sorted(sources, reverse=True):
        if not (math.isfinite(m) and m > 0 and math.isfinite(r) and r > 0):
            raise ValueError("invalid mass or radius")
        if i >= 0:
            q = gas[i]
            name = q[0]
            dx, dy, dz = q[1] - x, q[2] - y, q[3] - z
            u, v, w = q[6] / m - vx, q[7] / m - vy, q[8] / m - vz
            vr = (u * dx + v * dy + w * dz) / r
            speed2 = u * u + v * v + w * w
            esc2 = 2 * gravity * (enclosed / r + exterior)
            if not (math.isfinite(speed2) and math.isfinite(esc2) and esc2 > 0):
                raise ValueError("invalid speed")
            free = speed2 > esc2
            escaping = free and vr > 0
            msun = m * 1e10
            if escaping:
                unbound += msun
            if math.hypot(dx, dy) < 15 and 1 <= abs(dz) < 3:
                flux(slab, w if dz > 0 else -w, 2.0)
            last = previous.get(name)
            current[name] = (r, msun, escaping)
            for radius, width in SHELLS.items():
                shell = shells[radius]
                if radius - width / 2 <= r < radius + width / 2:
                    flux(shell, vr, width)
                    if vr > 0:
                        shell["max_speed_ratio"] = max(shell["max_speed_ratio"],
                                                       math.sqrt(speed2 / esc2))
                if escaping and r >= radius:
                    shell["unbound_outside"] += msun
                    if last is not None and last[0] < radius and last[2]:
                        shell["crossings"] += 1
                        shell["crossed_mass"] += min(msun, last[1])
        enclosed -= m
        exterior += m / r
    if len(current) != n:
        raise ValueError("duplicate gas identity")
    result = dict(myr=myr, steps=count(22), cells=n, particles=nb,
                  state_sha256=hashlib.sha256(data).hexdigest(),
                  matter_sha256=hashlib.sha256(data[8 * 41:8 * head]).hexdigest(),
                  frame=origin, outward_unbound=unbound, shells=shells, slab=slab,
                  gas_msun=math.fsum(q[4] for q in gas) * 1e10,
                  young_msun=math.fsum(b[2] for b in bodies if b[1] == 3) * 1e10,
                  expected_msun=value(26) * 1e10, drawn_msun=value(27) * 1e10,
                  refused=count(29), split=count(30), merged=count(31))
    if wind:
        reserve = struct.unpack_from(f"<{n}d", data, 8 * (head + 13))
        if not all(math.isfinite(a) and a >= 0 for a in reserve):
            raise ValueError("invalid wind balance")
        result["wind"] = dict(events=count(head + 8), earned=value(head + 9),
                              spent=value(head + 10), launched_kg=value(head + 11),
                              pending=math.fsum(reserve))
    return result, current
