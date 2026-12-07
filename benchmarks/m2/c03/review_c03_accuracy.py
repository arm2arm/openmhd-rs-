"""Apply the registered finite-resolution C03 reference accuracy criteria."""

import math
import sys

from review_c03_initial import BLAST
from review_initial import BUDGET_LIMIT, require
from voronoi_cartesian_remap import CHANNELS


REGISTRATION_SCHEMA = "openmhd-c03-ct-comparison-envelope-v1"
SCHEMA = "openmhd-c03-common-grid-accuracy-v1"
FIELDS = {*CHANNELS, "gas_energy", "magnetic_vector"}


def nonnegative(values):
    return all(type(value) in (float, int) and math.isfinite(value) and value >= 0 for value in values)


def read_reference(case, registration):
    fixture = case["fixture"]
    require(registration["schema"] == REGISTRATION_SCHEMA and fixture in registration["fixtures"],
            "registered C03 accuracy fixture")
    selected = registration["fixtures"][fixture]
    levels = registration["ct_levels"]
    require(case["comparison_n"] == registration["comparison_n"] and case["time"] == selected["time"]
            and case.get("ct_levels") == levels and [row["n"] for row in selected["spatial"]] == levels,
            "original C03 endpoint time and common grid")
    require(case["ct_cycles"] == {str(row["n"]): row["cycle"] for row in selected["spatial"]}
            and all(case["files"][f"ct-n{row['n']}.tab.gz"] == row["compressed_table"]
                    for row in selected["spatial"]), "exact registered CT endpoint cycles and bytes")
    return selected


def finite_norms(values):
    require(set(values) == FIELDS and nonnegative(values.values()), "all finite common-grid norms")
    return values


def spectrum_l1(left, right, grid_size):
    maximum_shell = math.floor(math.sqrt(3) * grid_size / 2 + 0.5)
    require(len(left) == len(right) == maximum_shell + 1 and nonnegative(left) and nonnegative(right),
            "complete common-grid resolved magnetic spectrum")
    return math.fsum(abs(a - b) for a, b in zip(left, right))


def apply_accuracy(measurement, registration, reference):
    case, remap = (measurement[name] for name in ("origin", "coverage"))
    n = registration["candidate_n"]
    residual = remap.get("normalized_conserved_error", ())
    require(remap.get("fixture") == case["fixture"] and remap["source_n"] == n and remap["source_cells"] == n**3
            and remap["exact_source_and_target_volume"] is True
            and len(residual) == 5 and nonnegative(residual) and max(residual) <= BUDGET_LIMIT,
            "covered conservative remap of the registered candidate resolution and fixture")
    reference_differences = reference["spatial_l1"]
    measured_differences = measurement["observed_ct_adjacent_l1"]
    require(set(reference_differences) == set(measured_differences), "complete matched CT ladder")
    for pair, norms in reference_differences.items():
        expected = finite_norms(norms)
        measured = finite_norms(measured_differences[pair])
        require(all(abs(value - measured[key]) <= 64 * sys.float_info.epsilon * max(1., value)
                    for key, value in expected.items()), "reproduced CT reference refinement differences")

    coarse, fine = registration["ct_levels"][-2:]
    spatial = finite_norms(reference_differences[f"{coarse}_to_{fine}"])
    temporal = finite_norms(reference["half_cfl_l1"])
    limits = {name: spatial[name] + temporal[name] for name in spatial}
    values = finite_norms(measurement["voronoi_to_finest_ct_l1"])
    checks = {name: values[name] <= limit for name, limit in limits.items()}

    sources = measurement["common_grid"]
    observed_spectra = [
        sources[name]["resolved_spectrum"]["magnetic_energy_by_shell"] for name in ("voronoi", f"ct_n{fine}")
    ]
    limits_spectral = (reference["spatial_spectral_l1"], reference["half_cfl_spectral_l1"])
    require(nonnegative(limits_spectral), "finite reference spectral differences")
    spectrum_limit = math.fsum(limits_spectral)
    spectrum_error = spectrum_l1(*observed_spectra, case["comparison_n"])
    spectrum = dict(error=spectrum_error, limit=spectrum_limit, passed=spectrum_error <= spectrum_limit)
    result = dict(schema=SCHEMA, fields=dict(errors=values, limits=limits, checks=checks),
                  spectrum=spectrum, passed=all(checks.values()) and spectrum["passed"])
    if case["fixture"] == BLAST:
        inversion_base = finite_norms(reference["finest_inversion_l1"])
        inversion = finite_norms(sources["voronoi"]["central_inversion_l1"])
        symmetry = {name: inversion_base[name] + limit for name, limit in limits.items()}
        symmetry_checks = {name: inversion[name] <= limit for name, limit in symmetry.items()}
        result["blast_inversion"] = dict(errors=inversion, limits=symmetry, checks=symmetry_checks)
        result["passed"] = result["passed"] and all(symmetry_checks.values())
    return result
