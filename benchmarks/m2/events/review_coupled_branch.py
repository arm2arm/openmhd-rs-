"""Replay physical and swept-volume exchanges on the actual S20 trial's owner/image rows."""

import gzip
import hashlib
import json
import math
from fractions import Fraction as F
from pathlib import Path

import review_contact_path as contact
import review_event_initial as initial

need, num = initial.require, initial.number


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lift(literal, elapsed):
    tag = F.from_float(float(elapsed))

    def position(x, w):
        x, w = contact.word_number(x), contact.word_number(w)
        return contact.rounded(x + contact.rounded(w * tag))

    return [
        tuple(position(x, w) for x, w in zip(g["position"], g["velocity"]))
        for g in literal["sites"]
    ]


def contact_area(points):
    tri = contact.reference(points, True)
    if not tri:
        return F(0)
    vector = contact.cross(contact.minus(tri[1], tri[0]), contact.minus(tri[2], tri[0]))
    return contact.dot(vector, vector) / 4


def stage_cells(cells, old, stats, scales, gamma, configured_mean, bscale):
    volumes = [c["v"] for c in cells.values()]
    total_volume = math.fsum(volumes)
    need(abs(total_volume - 1.0) <= 2e-12, "total cell volume")
    for stage, label in enumerate(("P", "H")):
        ps, ds = [], []
        totals = [[] for _ in range(5)]
        mean = [[] for _ in range(3)]
        for owner, c in cells.items():
            vol = c["v"]
            q, b = c["states"][stage]
            rho = q[0] / vol
            p = (gamma - 1) * (
                q[4] / vol
                - 0.5
                * (math.fsum(x * x for x in q[1:4]) / (vol * q[0]) + math.fsum(x * x for x in b))
            )
            need(rho > 0 and p > 0, "positive stage material")
            ds.append(rho)
            ps.append(p)
            for values, x in zip(totals, q):
                values.append(x)
            for values, x in zip(mean, b):
                values.append(vol * x)
            before = old[owner]
            delta = 0.5 * (
                vol * math.fsum(x * x for x in b)
                - before["v"] * math.fsum(x * x for x in before["b"])
            )
            need(
                abs(math.fsum(c["energy"][stage]) - delta) <= 2e-12 * scales[4] * vol,
                "cellwise magnetic energy ledger",
            )
        row = stats[label]
        need(
            row[0] >= 0
            and 0 <= row[1] <= 1e-9
            and 0 <= row[2] <= 1e-12
            and abs(row[3] - min(ds)) <= 2e-12 * min(ds)
            and abs(row[4] - min(ps)) <= 2e-12 * min(ps),
            "stage diagnostics",
        )
        for k in range(3):
            observed = math.fsum(mean[k]) / total_volume
            need(
                abs(observed - configured_mean[k]) <= 1e-9 * bscale
                and abs(observed - row[5 + k]) <= 2e-12 * bscale,
                "stage mean field",
            )
        yield [math.fsum(a) for a in totals]


def audit_interval(
    block,
    old,
    expected_areas,
    initial_q,
    scales,
    gamma,
    bmean,
    bscale,
    de,
    clouds,
    area2,
    h,
    left,
    right,
    observe_cells=None,
):
    cells = {}
    stages = {}
    faces = {}
    for row in block:
        tag = row[0]
        if tag == "STAGE":
            need(
                len(row) == 22
                and int(row[1]) == right
                and row[2] in ("P", "H")
                and row[2] not in stages
                and int(row[3]) >= 0
                and int(row[4]) > 0,
                "stage identity",
            )
            list(map(int, row[5:8]))
            stages[row[2]] = list(map(num, row[8:]))
        elif tag == "CELL":
            need(
                len(row) == 49 and int(row[1]) == right and row[2] in old and row[2] not in cells,
                "owner record",
            )
            owner = row[2]
            winding = list(map(int, row[3:6]))
            x = list(map(num, row[6:]))
            need(
                x[6] > 0
                and all(
                    0 <= p < 1 and F.from_float(p) + w == target
                    for p, w, target in zip(x[:3], winding, clouds[owner])
                ),
                "frozen periodic cloud",
            )
            cells[owner] = {
                "v": x[6],
                "states": [(x[7:12], x[16:19]), (x[19:24], x[28:31])],
                "targets": [x[31:34], x[34:37]],
                "energy": [x[37:40], x[40:43]],
            }
            if observe_cells is not None:
                cells[owner]["potential"] = [(x[12:15], x[15]), (x[24:27], x[27])]
        elif tag == "FACE":
            need(len(row) == 62 and tuple(map(int, row[1:3])) == (left, right), "face row")
            a, b = row[3:5]
            image = tuple(map(int, row[5:8]))
            key = (a, b, image)
            need(a in old and b in old and a <= b and key not in faces, "canonical face")
            x = list(map(num, row[8:]))
            need(min(x[:2]) >= 0 and max(x[:2]) > 0, "positive endpoint face union")
            faces[key] = x
        else:
            raise ValueError("unrecognized physical stage row: " + tag)
    need(set(cells) == set(old) and set(stages) == {"P", "H"} and faces, "complete stage catalogs")
    areas0 = {k: x[0] for k, x in faces.items() if x[0] > 0}
    areas1 = {k: x[1] for k, x in faces.items() if x[1] > 0}
    if expected_areas is not None:
        need(areas0 == expected_areas, "geometry continuity at common knot")
    samples = []
    if de is not None:
        samples = [areas0.get(de, 0.0), areas1.get(de, 0.0)]
        tol = F(5, 100000)
        for got, target in zip(samples, area2):
            if target:
                need(
                    got > 0
                    and (1 - tol) ** 2 * target <= F.from_float(got) ** 2 <= (1 + tol) ** 2 * target,
                    "positive rounded-cloud DE area",
                )
            else:
                need(got == 0, "DE outside rounded-cloud support")
    # Each row contributes once to each of its two real owners, including exact cancellation of self-images.
    inc = {owner: [([[] for _ in range(8)], []) for _ in range(2)] for owner in old}
    max_flux = max_volume = max_state = 0.0
    component_scales = scales + [bscale] * 3
    for (a, b, _), x in faces.items():
        euler, heun = x[6:14], x[14:22]
        if x[0] == 0:
            need(not any(euler), "absent old face rate")
        if x[1] == 0:
            need(not any(heun), "absent predictor face rate")
        old_mean = {k: [u / old[k]["v"] for u in old[k]["q"]] + old[k]["b"] for k in (a, b)}
        p_mean = {
            k: [u / cells[k]["v"] for u in cells[k]["states"][0][0]] + cells[k]["states"][0][1]
            for k in (a, b)
        }
        for st, (raw, correction, reported, exchange) in enumerate(
            [(x[2], x[3], x[22:30], x[38:46]), (x[4], x[5], x[30:38], x[46:54])]
        ):
            for k, scale in enumerate(component_scales):
                avg = (
                    0.5 * (old_mean[a][k] + old_mean[b][k])
                    if st == 0
                    else 0.25
                    * math.fsum((old_mean[a][k], old_mean[b][k], p_mean[a][k], p_mean[b][k]))
                )
                correction_q = 0.0 if a == b else -avg * correction
                physical = h * euler[k] if st == 0 else (0.5 * h) * (euler[k] + heun[k])
                discrepancy = (
                    max(abs(correction_q - reported[k]), abs(physical + reported[k] - exchange[k]))
                    / scale
                )
                need(discrepancy <= 2e-12, "physical and geometric face contributions")
                max_flux = max(max_flux, discrepancy)
                if a != b:
                    inc[a][st][0][k].append(-exchange[k])
                    inc[b][st][0][k].append(exchange[k])
            if a != b:
                swept = raw + correction
                inc[a][st][1].append(swept)
                inc[b][st][1].append(-swept)
    for k, c in cells.items():
        prior = old[k]
        v0 = prior["v"]
        v1 = c["v"]
        initial_values = prior["q"] + [v0 * b for b in prior["b"]]
        for st in (0, 1):
            exchanges, geom = inc[k][st]
            gerr = abs(v1 - v0 - math.fsum(geom)) / max(v0, v1)
            need(gerr <= 1e-12, "per-owner GCL")
            max_volume = max(max_volume, gerr)
            measured = c["states"][st][0] + [v1 * b for b in c["targets"][st]]
            for before, after, terms, scale in zip(
                initial_values, measured, exchanges, component_scales
            ):
                err = abs((after - before) - math.fsum(terms)) / (v1 * scale)
                need(err <= 2e-12, "per-owner gas or induction-target reconstruction")
                max_state = max(max_state, err)
    for q in stage_cells(cells, old, stages, scales, gamma, bmean, bscale):
        need(
            all(abs(x - y) <= 1e-10 * s for x, y, s in zip(q, initial_q, scales)),
            "stage global gas budget",
        )
    if observe_cells is not None:
        observe_cells(right, cells)
    next_state = {
        k: {"v": c["v"], "q": c["states"][1][0], "b": c["states"][1][1]} for k, c in cells.items()
    }
    return next_state, areas1, samples, (max_flux, max_volume, max_state)


def inspect(stream, literal, pins, *, observe_cells=None):
    sample = b"".join(stream.readline() for _ in range(72))
    need(sha(sample) == pins["original_initial_stdout"], "original initial state identity")
    initial.inspect(literal, sample)
    rows = [l.split() for l in sample.decode("ascii").splitlines()]
    params = {k: num(x) for k, x in literal["field_parameters"].items()}
    scales = list(map(num, rows[1][5:]))
    bscale = num(rows[1][4])
    old = {}
    for r in rows[2:-1]:
        x = list(map(num, r[2:]))
        old[r[1]] = {"v": x[9], "q": x[10:15], "b": x[19:22]}
    q0 = [math.fsum(c["q"][k] for c in old.values()) for k in range(5)]
    de = (literal["sites"][3]["id"], literal["sites"][4]["id"], (0, 0, 0))
    fields = lambda b: b.decode("ascii").split()
    header = fields(stream.readline())
    need(len(header) == 12 and header[0] == "BRANCH", "branch clock")
    bits, level, w, chosen, count, total, rootbits, lo0, hi0, lo1, hi1 = map(int, header[1:])
    need(
        10 <= bits <= 20
        and 8 <= level <= bits
        and chosen in (0, 1, 2)
        and 0 < w < 2**bits
        and 0 < rootbits <= 60
        and 0 <= lo0 <= hi0 < lo1 <= hi1 <= 2**rootbits
        and F(hi0, 2**rootbits) < F(w, 2**bits) < F(lo1, 2**rootbits),
        "separate positive component",
    )
    need(level == pins["level"] and chosen == contact.sampling_code(pins), "requested branch")
    duration = contact.word_number(literal["dt"])
    starts = lift(literal, F(0))
    velocities = [tuple(map(contact.word_number, g["velocity"])) for g in literal["sites"]]
    contact.roots_and_knots(
        ["CLOCK", str(rootbits), "20", *map(str, (lo0, hi0, lo1, hi1))],
        starts,
        velocities,
        duration,
    )
    need(
        contact_area(lift(literal, F(w, 2**bits) * duration)) > 0,
        "positive witness in actual rounded cloud",
    )
    extra = contact.extra_ticks(bits, level, w, F(lo0, 2**rootbits), F(hi1, 2**rootbits), chosen)
    knots = sorted(set(range(0, 2**bits + 1, 2 ** (bits - level))).union(extra))
    requested = pins["steps"]
    need(
        total == len(knots) - 1
        and count == (total if requested == "full" else int(requested))
        and 0 < count <= total,
        "full clock or named prefix",
    )
    row = fields(stream.readline())
    while row and row[0] == "REJECTED_CLOCK":
        row = fields(stream.readline())
    areas = None
    epoch = None
    visits = selected = 0
    maxima = [0.0, 0.0, 0.0]
    ids = [g["id"] for g in literal["sites"]]
    old_area2 = contact_area(starts)
    for left, right in zip(knots[:count], knots[1 : count + 1]):
        need(
            len(row) == 11 and row[0] == "INTERVAL" and tuple(map(int, row[1:3])) == (left, right),
            "exact stage chain",
        )
        e0, e1 = map(int, row[3:5])
        need(e1 != e0 and (epoch is None or epoch == e0), "connected geometry epochs")
        epoch = e1
        ta, tb = F(left, 2**bits) * duration, F(right, 2**bits) * duration
        h = float(tb - ta)
        at = list(map(num, row[5:]))
        need(
            at == [float(ta), float(tb), float(ta), float(tb), h, 0.5 * h] and h > 0,
            "actual physical times and weights",
        )
        block = []
        row = fields(stream.readline())
        while row and row[0] not in ("INTERVAL", "COVERAGE"):
            block.append(row)
            row = fields(stream.readline())
        coords = lift(literal, tb)
        next_area2 = contact_area(coords)
        old, areas, measured, errors = audit_interval(
            block,
            old,
            areas,
            q0,
            scales,
            params["gamma"],
            [params["b" + k] for k in "xyz"],
            bscale,
            de,
            dict(zip(ids, coords)),
            [old_area2, next_area2],
            h,
            left,
            right,
            observe_cells,
        )
        maxima = list(map(max, maxima, errors))
        for tick, area in zip((left, right), measured):
            if area > 0:
                visits += 1
                selected += int(tick == w)
        old_area2 = next_area2
    need(
        row == ["COVERAGE", str(knots[count]), str(visits), str(selected), str(int(count == total))]
        and not stream.read(1),
        "actual physical coverage",
    )
    need(
        not chosen or knots[count] < w or selected > 0,
        "compulsory stage reached without DE flux record",
    )
    return dict(
        intervals=count,
        whole_branch=count == total,
        last_tick=knots[count],
        ticks=2**bits,
        witness_tick=w,
        positive_stage_incidents=visits,
        witness_incidents=selected,
        max_scaled_face_exchange_error=maxima[0],
        max_relative_volume_error=maxima[1],
        max_scaled_cell_reconstruction_error=maxima[2],
    )


def main():
    pins = json.loads(Path("origins.json").read_bytes())
    literal = Path("literal.json").read_bytes()
    need(sha(literal) == pins["literal"], "original literal")
    digest = hashlib.sha256()
    with gzip.open("native.gz", "rb") as body:
        for chunk in iter(lambda: body.read(65536), b""):
            digest.update(chunk)
    need(digest.hexdigest() == pins["stdout"], "original coupled output")
    with gzip.open("native.gz", "rb") as body:
        results = inspect(body, json.loads(literal), pins)
    Path("review.json").write_text(
        json.dumps(
            dict(origins=pins, measurements=results), sort_keys=True, indent=2, allow_nan=False
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
