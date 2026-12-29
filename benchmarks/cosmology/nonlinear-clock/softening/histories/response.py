"""Full C1 response at fixed clocks. The caller audits extraction and releases.

compare_epoch(plan, index, particles, labels, spectra, admitted) consumes one
synchronized, ID-ordered snapshot per native case. Summarize all three rows
with the same explicit admission list. Only timing comparisons have gates.
"""
import math
from pathlib import Path
import sys

CLOCK_DIR = Path(__file__).resolve().parent.parent.parent
if (CLOCK_DIR/"adaptive_comparison.py").is_file():
    sys.path.insert(0, str(CLOCK_DIR))
import adaptive_comparison as adaptive
from matched_box_metrics import compare_halo_bins, compare_power_statistics

require = adaptive.require
CLOCKS = adaptive.CASES[:4]
EDGES = {name: (x, y) for name, (x, y, policy) in adaptive.PAIRS.items() if policy == "rust_time"}
OUTER = ("eps005", "eps020")
MIDDLE = "eps010"
N, LENGTH = 64**3, 100.
SHELLS = [2, 4, 8, 12, 16]
BINS = [64, 128, 256, 512, 1024, 2048, 4096, N+1]
POWER = dict(mode_edges=SHELLS, min_independent_modes=12, min_reference_to_poisson_ratio=4)
LIMITS = dict(relative_power_limit=.01, coherence_min=.999)
HALO = dict(count_edges=BINS, required_bin_lower_edges=[128, 256],
            comparison_scale_factor=1., linking_length_over_spacing=.2,
            min_reference_groups_per_bin=20, min_radius_in_fine_mesh_cells=2,
            count_relative_tolerance=.15, finest_rust_selection="rust512-half")
# Reduced scalar decisions can be independently checked without loading arrays.
POLICY = dict(haloes=HALO, particles=N, selections={"rust512-half": dict(mesh=512)})
POISSON = LENGTH**3/N


def matrix(admitted):
    require(isinstance(admitted, (tuple, list)) and 1 <= len(admitted) <= 2
            and len(set(admitted)) == len(admitted) and set(admitted) <= set(OUTER),
            "expected one or both released outer softenings")
    tags = tuple(x for x in ("eps005", MIDDLE, "eps020") if x in admitted or x == MIDDLE)
    adjacent = {x+"_minus_"+y: (x, y) for x, y in zip(tags, tags[1:])}
    return tags, adjacent


def key(tag, clock):
    return clock if tag == MIDDLE else tag+"-"+clock


def inventory(tags, *sources):
    expected = tuple(key(tag, clock) for tag in tags for clock in CLOCKS)
    require(all(set(s) == set(expected) for s in sources), "incomplete or extra clock square")
    return expected


def minimum_image(x):
    # The half-box tie goes to -L/2. Keep subcell differences at full precision.
    return x - LENGTH*((x + LENGTH/2)//LENGTH)


def delta(candidate, reference):
    return {name: tuple(minimum_image(candidate[k]-reference[k]) if name == "position"
                        else candidate["v"+k]-reference["v"+k] for k in "xyz")
            for name in ("position", "velocity")}


def rms(vector):
    """RMS Euclidean length, with three aligned arrays or one scalar 3-vector."""
    x, y, z = vector
    squared = x*x+y*y+z*z
    result = math.sqrt(float(squared.mean() if hasattr(squared, "mean") else squared))
    require(math.isfinite(result), "nonfinite response")
    return result


def clock_difference(coarser, finer):
    out = {}
    for name in ("position", "velocity"):
        diff = tuple(a-b for a, b in zip(coarser[name], finer[name]))
        if name == "position":
            diff = tuple(map(minimum_image, diff))
        size, scale = rms(diff), rms(finer[name])
        out[name] = dict(rms=size, relative=size/scale if scale else None)
    return out


def check_membership(row, candidate, reference):
    """Use retained counts from each partition to audit both directed changes."""
    counts = [candidate["bins"][str(b)]["groups"] for b in BINS[:-1]]
    require(row["counts"] == counts and row["particles"] == candidate["particles"]
            and row["same_group_pairs"] == candidate["same_group_pairs"]
            and row["reference_pairs"] == reference["same_group_pairs"], "membership inventory")
    for field in ("particles", "entered", "left", "same_group_pairs", "reference_pairs",
                  "common_pairs", "added_pairs", "lost_pairs"):
        require(type(row[field]) is int and row[field] >= 0, "invalid "+field)
    shared = row["particles"]-row["entered"]
    require(0 <= shared == reference["particles"]-row["left"]
            and row["particles"]+row["left"] <= N
            and row["common_pairs"] <= shared*(shared-1)//2
            and row["common_pairs"]+row["added_pairs"] == row["same_group_pairs"]
            and row["common_pairs"]+row["lost_pairs"] == row["reference_pairs"],
            "inconsistent changes in retained members or pairs")


def assemble(index, particles, snapshots, compare, admitted):
    """Share the direction, vector arithmetic and clock inventory with small controls."""
    tags, adjacent = matrix(admitted)
    inventory(tags, particles, snapshots)
    require(type(index) is int and 1 <= index <= 3, "epoch index")

    def measurement(x, y, temporal, change):
        result = compare(x, y, temporal)
        return dict(candidate=x, reference=y, position_rms=rms(change["position"]),
                    velocity_rms=rms(change["velocity"]), **result)

    timing, response = {}, {}
    for tag in tags:
        timing[tag] = {}
        for edge, (c, f) in EDGES.items():
            x, y = key(tag, c), key(tag, f)
            timing[tag][edge] = measurement(x, y, True, delta(particles[x], particles[y]))
    for name, (small, large) in adjacent.items():
        changes, clocks = {}, {}
        for clock in CLOCKS:
            x, y = key(small, clock), key(large, clock)
            changes[clock] = delta(particles[x], particles[y])
            clocks[clock] = measurement(x, y, False, changes[clock])
        differences = {edge: clock_difference(changes[c], changes[f])
                       for edge, (c, f) in EDGES.items()}
        response[name] = dict(clocks=clocks, clock_difference=differences)
    return dict(index=index, scale_factor=adaptive.EPOCHS[index-1], snapshots=snapshots,
                timing=timing, response=response)


def compare_epoch(plan, index, particles, labels, spectra, admitted=OUTER):
    """One native epoch. Dependencies of the original FoF reader are lazy."""
    import numpy as np
    from review_matched_box import compare_power
    from structure import membership, pairs

    tags, _ = matrix(admitted)
    cases = inventory(tags, particles, labels, spectra)
    require(type(index) is int and 1 <= index <= 3, "epoch index")
    power = plan["power"]
    limits = power["comparisons"]["rust_time"]
    require(plan["particles"] == N and plan["box_length_mpc_over_h"] == LENGTH
            and tuple(plan["scale_factors"]) == adaptive.EPOCHS
            and all(power[k] == v for k, v in POWER.items())
            and all(limits[k] == v for k, v in LIMITS.items())
            and all(plan["haloes"][k] == v for k, v in HALO.items())
            and plan["selections"][HALO["finest_rust_selection"]]["mesh"] == 512,
            "changed matched protocol")
    a = adaptive.EPOCHS[index-1]
    ids, mass = (particles["coarse"][k] for k in ("id", "mass"))
    require(ids.shape == mass.shape == (N,) and np.all(ids[1:] > ids[:-1])
            and np.all(mass == mass[0]) and np.isfinite(mass[0]) and mass[0] > 0,
            "invalid reference catalogue")
    snapshots = {}
    for name in cases:
        state, groups, modes = particles[name], labels[name], spectra[name]
        require(np.array_equal(state["id"], ids) and np.array_equal(state["mass"], mass)
                and all(np.all((state[k] >= 0) & (state[k] < LENGTH))
                        and np.isfinite(state["v"+k]).all()
                        and np.array_equal(state["q"+k]/a, state["v"+k]) for k in "xyz"),
                "unaligned or invalid synchronized catalogue "+name)
        require(groups.shape == (N,) and groups.dtype.kind == "i" and 0 <= groups.min()
                and groups.max() < N and modes.shape == (sum(adaptive.MODES),)
                and modes.dtype == np.complex128 and np.isfinite(modes).all(),
                "invalid partition or spectrum "+name)
        sizes = np.bincount(groups)
        require(np.all(sizes > 0), "noncontiguous labels "+name)
        retained = sizes[sizes >= BINS[0]]
        snapshots[name] = dict(adaptive.catalogue(groups, ids, mass, plan),
                               particles=int(retained.sum()), same_group_pairs=pairs(retained))

    def compare(x, y, temporal):
        bands, start = [], 0
        for n in adaptive.MODES:
            shell = slice(start, start+n)
            band = compare_power(spectra[x][shell], spectra[y][shell], LENGTH, POISSON,
                                 power, limits if temporal else {})
            bands.append(adaptive.signed(band))
            start += n
        haloes = (compare_halo_bins(snapshots[x], snapshots[y], plan)
                  if temporal and index == 3 else None)
        groups = membership(labels[x], labels[y], BINS)
        check_membership(groups, snapshots[x], snapshots[y])
        return dict(policy="rust_time" if temporal else "diagnostic",
                    power=bands, haloes=haloes, membership=groups)

    return assemble(index, particles, snapshots, compare, admitted)


def check_comparison(row, x, y, snapshots, temporal, final):
    require((row["candidate"], row["reference"]) == (x, y)
            and row["policy"] == ("rust_time" if temporal else "diagnostic"),
            "wrong comparison direction or policy")
    require(tuple(b["modes"] for b in row["power"]) == adaptive.MODES, "wrong Fourier shells")
    for b in row["power"]:
        c, r, cross = b["candidate_power"], b["reference_power"], b["cross_power"]
        require(min(c, r) >= 0 and all(map(math.isfinite, (c, r, cross))), "invalid power")
        expected = adaptive.signed(compare_power_statistics(
            b["modes"], c, r, cross, POISSON, POWER, LIMITS if temporal else {}))
        require(b == expected and b["passed"] is expected["passed"]
                and b["resolved"] is expected["resolved"], "inconsistent shell statistics")
    bins = compare_halo_bins(snapshots[x], snapshots[y], POLICY) if temporal and final else None
    require(row["haloes"] == bins, "wrong final halo comparison")
    check_membership(row["membership"], snapshots[x], snapshots[y])
    for name in ("position_rms", "velocity_rms"):
        require(math.isfinite(row[name]) and row[name] >= 0., "invalid particle RMS")


def summarize(epochs, admitted=OUTER):
    """Retain every diagnostic. Only the time square decides interpretability."""
    tags, adjacent = matrix(admitted)
    require([e["scale_factor"] for e in epochs] == list(adaptive.EPOCHS)
            and [e["index"] for e in epochs] == [1, 2, 3], "wrong synchronized epoch inventory")
    timing = {tag: {} for tag in tags}
    for epoch in epochs:
        snapshots = epoch["snapshots"]
        inventory(tags, snapshots)
        require(set(epoch["timing"]) == set(tags) and set(epoch["response"]) == set(adjacent),
                "missing or extra softening response")
        for tag in tags:
            edges = epoch["timing"][tag]
            require(set(edges) == set(EDGES), "incomplete time square")
            for edge, (c, f) in EDGES.items():
                check_comparison(edges[edge], key(tag, c), key(tag, f), snapshots,
                                 True, epoch["index"] == 3)
        for name, (small, large) in adjacent.items():
            study = epoch["response"][name]
            clocks, differences = study["clocks"], study["clock_difference"]
            require(set(clocks) == set(CLOCKS) and set(differences) == set(EDGES),
                    "incomplete diagnostic square")
            for clock in CLOCKS:
                check_comparison(clocks[clock], key(small, clock), key(large, clock),
                                 snapshots, False, False)
            for edge, (_, fine) in EDGES.items():
                values = differences[edge]
                require(set(values) == {"position", "velocity"}, "missing vector difference")
                for field, item in values.items():
                    size, scale = item["rms"], clocks[fine][field+"_rms"]
                    require(math.isfinite(size) and size >= 0.
                            and item["relative"] == (size/scale if scale else None),
                            "invalid relative vector difference")

    for tag in tags:
        for edge in EDGES:
            rows = [e["timing"][tag][edge] for e in epochs]
            power = sum(b["passed"] is True and b["resolved"] is True
                        for row in rows for b in row["power"])
            halo = all(b["passed"] is True and b["resolved"] is True
                       for b in rows[-1]["haloes"].values())
            timing[tag][edge] = dict(passing_bands=power, bands=12, haloes_passed=halo,
                                     passed=power == 12 and halo)
    return dict(admitted=[t for t in tags if t != MIDDLE], timing=timing,
                diagnostic_pairs=list(adjacent),
                passed=all(v["passed"] for edges in timing.values() for v in edges.values()))
