#!/usr/bin/env python3
"""Compare saved radial structures at Ωt = 6, 12 and 18, without changing any decision.

ROW contains only global statistics. CELL gives lab-frame integrals (m, px, py,
pz, E) in x-fast order. At these integer shear displacements each fixed-x
column samples a full azimuth. Density and pressure are area means. Velocities
are mass-weighted, with the local affine velocity removed from py/m.

For each global level, group strictly higher column centres into connected
periodic runs. Interpolate the two level crossings linearly between centres.
Report all runs, including their whole-column mass fractions. The primary
width follows the global maximum (lowest index breaks exact ties). Half peak
uses max/2. Half contrast uses (min+max)/2. A box-filling run or a uniform
profile has no measured crossing width. Effective columns = (Σρ)²/Σρ².
The 2, 4 and 8 column concentrations maximize contiguous mass over the
periodic domain. These diagnostics set no resolution or collapse threshold.
"""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import zlib

L, S = 8., 1.5


def require(ok, label):
    if not ok:
        raise ValueError(label)


def widths(rho, level):
    n = len(rho)
    above = [x > level for x in rho]
    regions = []
    for i in range(n):
        if not above[i] or above[i-1]:
            continue
        ids = [i]
        while above[(ids[-1]+1) % n]:
            ids.append((ids[-1]+1) % n)
        j = ids[-1]
        left = (rho[i]-level)/(rho[i]-rho[i-1])
        right = (rho[j]-level)/(rho[j]-rho[(j+1) % n])
        width = len(ids)-1+left+right
        peak = max(ids, key=lambda k: (rho[k], -k))
        regions.append(dict(first=i, last=j, peak=peak, columns=len(ids), width_cells=width,
                            width=width*L/n, mass_fraction=math.fsum(rho[k] for k in ids)/math.fsum(rho)))
    regions.sort(key=lambda r: (-rho[r["peak"]], r["peak"]))
    return dict(level=level, above=sum(above), components=regions,
                primary_cells=regions[0]["width_cells"] if regions else None)


def columns(cells, gamma, n):
    require(len(cells) == n*n and n >= 8 and gamma > 1., "sheet shape or gamma")
    h = L/n
    result = []
    for i in range(n):
        x = h*(i+.5)-L/2
        column = cells[i::n]
        heat = []
        for cell in column:
            m, px, py, pz, energy = cell
            require(all(map(math.isfinite, cell)) and m > 0, "cell mass or integral")
            heat.append(energy-math.fsum((px*px, py*py, pz*pz))/(2*m))
            require(heat[-1] > 0, "nonpositive internal energy")
        mass, px, py, pz, _ = map(math.fsum, zip(*column))
        result.append(dict(i=i, x=x, density=mass/(L*h), pressure=(gamma-1)*math.fsum(heat)/(L*h),
                           u=px/mass, v=py/mass+S*x, w=pz/mass))
    return result


def measure(cells, gamma, n):
    col = columns(cells, gamma, n)
    rho = [r["density"] for r in col]
    total, peak = math.fsum(rho), rho.index(max(rho))
    half = widths(rho, max(rho)/2)
    contrast = widths(rho, (max(rho)+min(rho))/2)
    metrics = dict(peak=max(rho), trough=min(rho), peak_over_mean=max(rho)*n/total,
                   effective_columns=total**2/math.fsum(x*x for x in rho),
                   half_peak_cells=half["primary_cells"], half_contrast_cells=contrast["primary_cells"],
                   max_adjacent_ratio=max(max(rho[i-1], x)/min(rho[i-1], x) for i, x in enumerate(rho)),
                   max_converging_jump=max(col[i-1]["u"]-r["u"] for i, r in enumerate(col)),
                   max_abs_peculiar_y_jump=max(abs(col[i-1]["v"]-r["v"]) for i, r in enumerate(col)))
    for k in (2, 4, 8):
        metrics[f"mass_fraction_{k}"] = max(math.fsum((rho+rho)[i:i+k]) for i in range(n))/total
    return dict(metrics=metrics, peak_column=peak, half_peak=half, half_contrast=contrast,
                peak_neighbours=[col[(peak+j) % n] for j in range(-3, 4)])


def difference(a, b):
    """Signed a minus b. An absent crossing on either side has no width difference."""
    return {k: a[k]-b[k] if a[k] is not None and b[k] is not None else None for k in a}


def frames(stream, n, end, checkpoints):
    """Consume all bytes, preserving cell order and binding every block to its own checkpoint."""
    seen, latest = [], None
    for line in stream:
        if line.startswith("ROW "):
            latest = line
        elif line.startswith("CELLS "):
            t = 6*(len(seen)+1)
            require(t <= end and latest and float(latest.split()[1]) == t
                    and line == f"CELLS {n*n}\n", "unexpected cell epoch or count")
            cells, digest = [], sha256()
            for _ in range(n*n):
                raw = next(stream, "")
                fields = raw.split()
                require(len(fields) == 6 and fields[0] == "CELL" and raw.endswith("\n"), "cell record")
                digest.update(raw.encode("ascii"))
                cells.append(tuple(map(float, fields[1:])))
            checkpoint = checkpoints[str(t)]
            require(re.fullmatch("[0-9a-f]{64}", checkpoint) and checkpoint not in seen
                    and next(stream, "") == f"CHECKPOINT {checkpoint}\n", "checkpoint identity")
            seen.append(checkpoint)
            yield t, latest, cells, digest.hexdigest()
        elif line.startswith("COMPLETE "):
            require(len(seen)*6 == end and line.split() == ["COMPLETE", seen[-1]]
                    and next(stream, None) is None, "completion or trailing data")
            return
        else:
            require(not line.startswith(("CELL", "CHECKPOINT")), "unexpected cell or digest")
    raise ValueError("missing completion")


def compare(reports, through):
    methods, clocks, gases = {}, {}, {}
    for t in range(6, through+1, 6):
        for gas in ("g2", "g53"):
            for cap in (256, 512):
                key = f"{gas}-axis-{cap}-{t}"
                methods[key] = difference(reports["balanced"][key]["metrics"], reports["extended"][key]["metrics"])
        for method, rows in reports.items():
            for gas in ("g2", "g53"):
                clocks[f"{method}-{gas}-{t}"] = difference(rows[f"{gas}-axis-512-{t}"]["metrics"],
                                                          rows[f"{gas}-axis-256-{t}"]["metrics"])
            for cap in (256, 512):
                gases[f"{method}-{cap}-{t}"] = difference(rows[f"g53-axis-{cap}-{t}"]["metrics"],
                                                         rows[f"g2-axis-{cap}-{t}"]["metrics"])
    return dict(balanced_minus_extended=methods, cap_512_minus_256=clocks, g53_minus_g2=gases)


def review(directory, through):
    import balanced as b

    e, s = b.e, b.s
    old_meta, prior = s.baseline(e)
    raw = (directory.parent/f"through-{through}.json").read_bytes()
    release = json.loads(raw, object_pairs_hook=e.unique)
    # Replay the full ladder, including peer inventory, numerical failures,
    # raw shorter prefixes and stage-work and transport comparisons.
    replay = json.loads(json.dumps(b.review(directory, through), allow_nan=False))
    require(release == replay, "balanced release changed")
    source = (directory/"provenance.json").read_bytes()
    require(sha256(source).hexdigest() == release["manifest_sha256"], "balanced manifest")
    new_meta = json.loads(source, object_pairs_hook=e.unique)
    reports = {"extended": {}, "balanced": {}}
    for label, meta, cases, root, packet in (
            ("extended", old_meta, prior[through], b.OLD/"rows", e.packet),
            ("balanced", new_meta, release["cases"], directory, b.packet)):
        for gas, gamma in e.d.fixed.GAMMA.items():
            for cap in e.d.CAPS:
                key = f"{gas}-axis-{cap}-{through}"
                binary = meta["binaries"]["sheet-onset"]
                stream = packet(root, meta["runs"][key], binary, gas, "axis", cap, through)
                require(next(stream, "") == e.header(gas, "axis", cap, through, binary)
                        and next(stream, "").split() == ["COLUMNS", *e.o.COLUMNS], "axis header")
                checkpoints = cases[key]["legacy"]["checkpoints"]
                for t, line, cells, digest in frames(stream, e.o.N, through, checkpoints):
                    epoch = f"{gas}-axis-{cap}-{t}"
                    require(cases[epoch]["legacy"]["checkpoints"][str(t)] == checkpoints[str(t)],
                            "changed shorter checkpoint")
                    row = dict(zip(e.o.COLUMNS, e.o.cooled.numbers(line, "ROW", len(e.o.COLUMNS))))
                    mismatch = e.o.compare(e.o.reconstruct(cells, gamma, t), row)
                    result = measure(cells, gamma, e.o.N)
                    result.update(checkpoint=checkpoints[str(t)], cells_sha256=digest,
                                  reconstruction_max=mismatch, variance=row["variance"],
                                  variance_y=row["variance_y"], cell_peak=row["rho_max"])
                    reports[label][epoch] = result
    return dict(through=through, balanced_sha256=sha256(raw).hexdigest(),
                balanced_manifest_sha256=release["manifest_sha256"], extended_sha256=s.REPORTS[through],
                extended_manifest_sha256=s.MANIFEST, original_failures=s.FAILED,
                balanced_failed_windows=release["failed_windows"], balanced_passed=release["passed"],
                boundaries=reports, differences=compare(reports, through))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", required=True, choices=(6, 12, 18), type=int)
    args = parser.parse_args()
    try:
        print(json.dumps(review(args.rows, args.through), sort_keys=True, indent=2, allow_nan=False))
    except (OSError, EOFError, ValueError, TypeError, IndexError, KeyError, ArithmeticError, zlib.error) as exc:
        parser.exit(2, f"invalid sheet ridge history: {exc}\n")
