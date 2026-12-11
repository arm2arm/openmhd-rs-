"""Registered C1 mode shells and gates for particle and archived comparisons."""

import hashlib
from itertools import product
import math


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def independent_mode_groups(edges):
    upper = edges[-1]
    bands = [[] for _ in edges[1:]]
    for direction in product(range(-upper, upper + 1), repeat=3):
        if direction <= (0, 0, 0):
            continue
        radius_squared = sum(component**2 for component in direction)
        for i, (low, high) in enumerate(zip(edges, edges[1:])):
            if low**2 <= radius_squared < high**2 or (high == upper and radius_squared == high**2):
                bands[i].append(direction)
                break
    return bands


def compare_power_statistics(n, c, r, cross, poisson, policy, limits):
    """Apply the registered power gate to reduced Fourier statistics."""
    coherence = max(min(cross / math.sqrt(c*r), 1.0), -1.0) if min(c, r) > 0.0 else None
    difference = abs(c/r - 1.0) if r > 0.0 else None
    resolved = bool(n >= policy["min_independent_modes"] and r > policy["min_reference_to_poisson_ratio"] * poisson)
    passed = None
    if "relative_power_limit" in limits:
        passed = (resolved and difference is not None and difference <= limits["relative_power_limit"]
                  and coherence is not None and coherence >= limits["coherence_min"])
    return dict(modes=n, candidate_power=c, reference_power=r, cross_power=cross, coherence=coherence,
                relative_difference=difference, resolved=resolved, passed=passed)


def compare_halo_bins(candidate, reference, protocol):
    policy = protocol["haloes"]
    fine = protocol["selections"][policy.get("finest_rust_selection", "rust128-half")]["mesh"]
    compared = {}
    for lower in policy["required_bin_lower_edges"]:
        a = candidate["bins"][str(lower)]["groups"]
        b = reference["bins"][str(lower)]["groups"]
        radius = fine * (3.0*lower/(800.0*math.pi*protocol["particles"])) ** (1.0/3.0)
        count_limit = max(policy["count_relative_tolerance"] * b, math.sqrt(b))
        resolved = (radius >= policy["min_radius_in_fine_mesh_cells"]
                    and b >= policy["min_reference_groups_per_bin"])
        compared[str(lower)] = dict(candidate=a, reference=b, count_limit=count_limit,
                                   radius_in_fine_mesh_cells=radius, resolved=resolved,
                                   passed=resolved and abs(a-b) <= count_limit)
    return compared
