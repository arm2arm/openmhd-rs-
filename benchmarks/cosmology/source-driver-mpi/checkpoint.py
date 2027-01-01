"""Independent decoder for MPI stellar and paired-wind checkpoints."""

from hashlib import sha256
from math import fsum, isfinite
from struct import pack, unpack_from


def require(ok, label):
    if not ok:
        raise ValueError(label)


def decode(data, ranks, cells, target, first, end, sink=False, *, particle_eta=None, wind=None,
           magnetic=None):
    key = sha256(data[:2016]).digest()
    magic = b"C3part01" if particle_eta is None else b"C3part02"
    expected = (1., 8.) if sink else (0., 0.)
    if particle_eta is not None:
        expected = (particle_eta, 8.)
    if wind is not None:
        magic = b"C3part03"
    if magnetic is not None:
        magic = b"C3part04"
    require(data[:8] == magic and key == data[2016:2048], "header digest")
    cursor = 8
    if magnetic is not None:
        seed, clock, eta, depth = magnetic
        require(clock in (0, 1, 2) and isfinite(seed) and seed >= 0., "magnetic controls")
        require(unpack_from("<Qd", data, cursor) == (clock, seed), "field clock or seed")
        cursor += 16
        expected = (eta, float(depth))
    elif wind is not None:
        require(particle_eta is not None and unpack_from("<Q", data, cursor) == (2,), "wind clock tag")
        cursor += 8
    require(unpack_from("<2d", data, cursor) == expected, "clock")
    cursor += 16
    if sink:
        require(unpack_from("<8s2dQ", data, cursor) == (b"C3k08v01", 0.0101, 245., 4095),
                "sink settings")
        cursor += 32
    if wind is None:
        require(data[cursor:cursor+8] == b"C3star01", "thermal model")
    else:
        require(unpack_from("<8s2d", data, cursor) == (b"C3wind01", *wind), "wind settings")
        cursor += 16
    controls = unpack_from("<13d2Q", data, cursor + 8)
    side = round(cells ** (1 / 3))
    require(side**3 == cells and controls[3] == 2. / side, "lattice size and softening")
    mesh = max(32, 2 * side)
    require(controls[9:11] == (0.678, target) and controls[-2:] == (mesh, 4), "source settings")
    require(data[cursor+128:cursor+160] == (17).to_bytes(32, "little"), "stellar key")
    cursor += 160
    writers, gas, dark, stars = unpack_from("<4Q", data, cursor)
    require((writers, gas, dark) == (ranks, cells, cells), "rank and matter counts")
    require(stars <= len(data) // 112, "stellar count")
    cursor += 32
    state = unpack_from("<11d", data, cursor)
    require(state[:2] == (end, first) and state[5] == 50., "epochs or width")
    motion, steps, repeated = unpack_from("<3Q", data, cursor + 88)
    require(motion == 1 and (steps == 0) == (first == end), "motion or steps")
    cursor += 112
    last = unpack_from("<17d", data, cursor)
    total = unpack_from("<17d", data, cursor + 136)
    cursor += 272
    hole = ()
    if sink:
        present, *hole = unpack_from("<Q25d", data, cursor)
        require(present == 1, "inactive K08 fixture")
        cursor += 208
    extras = {}
    if wind is not None:
        budget = unpack_from("<Q6d", data, cursor)
        require(all(isfinite(v) and v >= 0 for v in budget), "wind ledger")
        extras["wind"] = budget
        cursor += 56
    if magnetic is not None:
        ledger = unpack_from("<Q8d", data, cursor)
        cursor += 72
        pressure = 1.98841e43 * 1.e10 / 3.0856776e24**3
        from math import pi, sqrt
        z = seed * sqrt(end / (4. * pi * pressure))
        require(all(map(isfinite, ledger)) and ledger[1:3] == (0., 0.) and
                abs(ledger[3]-z) <= 1.e-10 * z and min(ledger[6:]) >= 0., "magnetic ledger")
        extras["magnetic"] = ledger
    require(all(map(isfinite, [*state, *last, *total, *hole])), "nonfinite header")
    require(not any(data[cursor:2016]), "padding")
    cursor = 2048
    pages = 0

    def records(count, extent, width):
        nonlocal cursor, pages
        out = [None] * count
        for r in range(ranks):
            ids = extent(r)
            for start in range(0, len(ids), 256):
                chunk = ids[start:start + 256]
                stop = cursor + len(chunk) * width
                digest = sha256(key + pack("<Q", cursor) + data[cursor:stop]).digest()
                require(digest == data[stop:stop+32], f"page digest at byte {cursor}")
                for j, index in enumerate(chunk):
                    at = cursor + j * width
                    require(out[index] is None, "repeated record")
                    out[index] = data[at:at+width]
                cursor = stop + 32
                pages += 1
        require(None not in out, "missing record")
        return out

    def edge(r):
        return min(gas, ((gas + 1023) // 1024 * r // ranks) * 1024)

    tables = {
        "gas": records(gas, lambda r: range(edge(r), edge(r + 1)), 120 if wind else 112),
        "dark": records(dark, lambda r: range(dark*r // ranks, dark*(r + 1) // ranks), 56),
        "stars": records(stars, lambda r: range(r, stars, ranks), 112),
    }
    if magnetic is not None:
        tables["field"] = records(gas, lambda r: range(edge(r), edge(r + 1)), 32)
        field = [unpack_from("<4d", row) for row in tables["field"]]
        require(all(all(map(isfinite, row)) and row[3] >= 0. for row in field), "magnetic row")
        extras["field_energy"] = fsum(v[3] for v in field)
        extras["peak_potential"] = max(abs(v) for row in field for v in row[:3])
        if seed == 0.:
            require(extras["peak_potential"] == extras["field_energy"] == 0., "zero field")
    require(cursor == len(data), "trailing bytes")
    if wind is not None:
        tables["credits"] = [q[112:] for q in tables["gas"]]
        tables["gas"] = [q[:112] for q in tables["gas"]]
        credits = [unpack_from("<d", c)[0] for c in tables["credits"]]
        require(all(isfinite(c) and c >= 0. for c in credits), "winds per cell")
        require(fsum(credits) == budget[2], "global pending joules")
        extras["positive_credits"] = sum(c > 0. for c in credits)
    hashes = {k: sha256(b"".join(rows)).hexdigest() for k, rows in tables.items()}
    material = [unpack_from("<14d", row) for row in tables["gas"]]
    particles = [unpack_from("<7d", row) for row in tables["dark"]]
    births = [unpack_from("<3Q11d", row) for row in tables["stars"]]
    for q in material:
        require(all(map(isfinite, q)) and q[3] > 0 and q[6] > 0 and q[5] >= 0 and
                q[4] > 0.5 * fsum(p*p for p in q[7:10]) / q[3] and
                all(0 <= x < 50. for x in q[:3]) and all(0 <= z <= q[3] for z in q[10:12]),
                "gas state")
    for p in particles:
        require(all(map(isfinite, p)) and p[0] > 0 and all(0 <= x < 50. for x in p[1:4]),
                "dark state")
    for i, b in enumerate(births):
        require(all(map(isfinite, b)) and b[0] == gas + dark + i and b[1] < gas and
                0 < b[2] <= steps and first < b[3] <= end and 0 < b[4] <= total[0] and
                b[5] > 0 and 0 <= b[6] <= b[5] and all(0 <= x < 50. for x in b[8:11]),
                "stellar state or ID")
    if wind is not None:
        extras["momentum"] = [
            fsum(q[7+k] for q in material) + fsum(p[0]*p[4+k] for p in particles)
            + fsum(b[5]*b[11+k] for b in births) + (hole[6]*hole[3+k] if hole else 0.)
            for k in range(3)]
    return dict(pages=pages, steps=steps, repeated=repeated, epoch=end, cells=gas, **extras,
                gas=fsum(q[3] for q in material), gas_metals=fsum(q[10] for q in material),
                volume=fsum(q[6] for q in material), dark=fsum(p[0] for p in particles),
                birth_records=births, stars=stars, hashes=hashes, last=last, total=total,
                hole=hole, expected_by_cell=fsum(q[5] for q in material))
