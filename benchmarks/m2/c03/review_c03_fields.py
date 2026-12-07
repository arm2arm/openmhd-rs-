"""Measure C03 fields on the same Cartesian cells across the selected CT ladder."""

import argparse
import gzip
import io
import json
from pathlib import Path

import numpy as np

from reference import FIXTURES, pin
from review_athena_initial import ct_rows
from review_athena_refinement import MAGNETIC, restrict, spectrum
from review_c03_initial import BLAST
from review_initial import require
from voronoi_cartesian_remap import CHANNELS, SCHEMA as REMAP_SCHEMA


SCHEMA = "openmhd-c03-common-grid-measurement-v1"
AXES = (0, 1, 2)
ENERGY, PRESSURE, MAGNETIC_ENERGY = (CHANNELS.index(name) for name in ("Etot", "press", "magnetic_energy"))


def ct_endpoint(table, n, time, cycle):
    field = np.empty((n, n, n, len(CHANNELS)), dtype=np.float64)
    for indices, _, values in ct_rows(table, n, time=time, cycle=cycle):
        field[indices] = tuple(values[name] for name in CHANNELS[:-1]) + (values["ct_divergence"],)
    staggered = field[..., MAGNETIC_ENERGY]
    diagnostics = dict(n=n, cycle=cycle, min_density=float(field[..., 0].min()),
                       min_pressure=float(field[..., PRESSURE].min()),
                       max_abs_staggered_divergence=float(np.max(np.abs(staggered))),
                       staggered_divergence_rms=float(np.sqrt(np.mean(staggered**2))))
    # Preserve the CT magnetic energy before restricting the cell means.
    field[..., MAGNETIC_ENERGY] = 0.5 * np.sum(field[..., MAGNETIC]**2, axis=-1)
    check_fields(field, n)
    return field, diagnostics


def check_fields(field, n):
    require(field.shape == (n, n, n, len(CHANNELS)) and field.dtype == np.dtype("float64")
            and np.isfinite(field).all(), "complete finite binary64 common-grid means")
    require((field[..., 0] > 0).all() and (field[..., PRESSURE] > 0).all()
            and (field[..., MAGNETIC_ENERGY] >= 0).all()
            and (field[..., ENERGY] > field[..., MAGNETIC_ENERGY]).all(),
            "positive common-grid material and nonnegative magnetic energy")


def difference(lhs, rhs):
    delta = lhs - rhs
    norms = dict(zip(CHANNELS, np.mean(np.abs(delta), axis=AXES).tolist()))
    norms["gas_energy"] = float(np.mean(np.abs(delta[..., ENERGY] - delta[..., MAGNETIC_ENERGY])))
    norms["magnetic_vector"] = float(np.linalg.norm(delta[..., MAGNETIC], axis=-1).mean())
    return norms


def statistics(field, name):
    integral = dict(zip(CHANNELS, field.mean(axis=AXES).tolist()))
    integral["gas_energy"] = integral["Etot"] - integral["magnetic_energy"]
    result = dict(integrals=integral, resolved_spectrum=spectrum(field[..., MAGNETIC]))
    if name == BLAST:
        # Invert about the box centre. Momentum is polar and B is axial.
        image = field[::-1, ::-1, ::-1, :].copy()
        image[..., 1:4] *= -1
        result["central_inversion_l1"] = difference(field, image)
    return result


def midplane(field, fixture):
    """Export a z-centred slab on the shared Cartesian comparison grid."""
    n = field.shape[0]
    require(n >= 2 and n % 2 == 0 and field.shape == (n, n, n, len(CHANNELS)) and fixture in FIXTURES,
            "a registered fixture and even common-grid field for the central slice")
    middle = n // 2
    slab = field[:, :, middle - 1:middle + 1, :].mean(axis=2)
    channels = ("dens", "press", "Etot") if fixture == BLAST else ("magnetic_energy",)
    # Array rows increase along y in the physical plane, columns along x.
    values = {name: slab[..., CHANNELS.index(name)].T.tolist() for name in channels}
    return dict(z_interval=[(middle - 1) / n, (middle + 1) / n], row_axis="y", column_axis="x",
                grid_size=n, fields=values)


def analyze(inputs, case, *, include_midplanes=False, accuracy_registration=None):
    fixture, time, n = (case[k] for k in ("fixture", "time", "comparison_n"))
    require(fixture in FIXTURES and type(n) is int and n >= 2 and n & (n - 1) == 0,
            "registered C03 fixture and dyadic comparison grid")
    require(type(time) in (float, int) and time in (0, float(FIXTURES[fixture])),
            "cycle zero or the registered fixture comparison time")
    levels = case.get("ct_levels", (n, 2 * n, 4 * n))
    require(isinstance(levels, (list, tuple)) and len(levels) >= 3
            and all(type(size) is int and size >= n and size & (size - 1) == 0 for size in levels)
            and all(fine == 2 * coarse for coarse, fine in zip(levels, levels[1:])),
            "at least three consecutive dyadic CT levels on or above the comparison grid")
    if accuracy_registration is not None:
        from review_c03_accuracy import apply_accuracy, read_reference

        reference = read_reference(case, accuracy_registration)
    tables = [f"ct-n{size}.tab.gz" for size in levels]
    require(set(case["ct_cycles"]) == {str(size) for size in levels}
            and set(case["files"]) == {"remap.json", "grid.npz", *tables},
            "complete remap and matching CT snapshots")

    def read(name):
        body = (inputs / name).read_bytes()
        require(pin(body) == case["files"][name], f"original file bytes: {name}")
        return body

    remap, blob = json.loads(read("remap.json")), read("grid.npz")
    require(remap["schema"] == REMAP_SCHEMA and remap["time"] == time and remap["target_n"] == n
            and remap["target_cells"] == n**3 and remap["exact_source_and_target_volume"] is True
            and remap["channels"] == list(CHANNELS) and remap["grid_sha256"] == pin(blob)["sha256"],
            "covered Voronoi projection at the requested comparison time")
    with np.load(io.BytesIO(blob), allow_pickle=False) as archive:
        require(archive.files == ["fields"], "same projected grid members")
        projected = archive["fields"]
    check_fields(projected, n)

    reference_native, common = [], [projected]
    for size, name in zip(levels, tables):
        cycle = case["ct_cycles"][str(size)]
        require(type(cycle) is int and ((cycle == 0) if time == 0 else (cycle > 0)),
                "cycle-zero or evolved CT snapshot as requested")
        # Authenticate the compressed bytes and consume the raw rows as a
        # stream. A large CT table need not occupy a second raw-text buffer.
        with gzip.GzipFile(fileobj=io.BytesIO(read(name)), mode="rb") as table:
            grid, facts = ct_endpoint(table, size, time, cycle)
        common.append(restrict(grid, n))
        reference_native.append(facts)
    labels = ["voronoi", *(f"ct_n{size}" for size in levels)]
    statistics_by_source = {label: statistics(grid, fixture) for label, grid in zip(labels, common)}
    report = dict(schema=SCHEMA, origin=case, coverage=remap, physical_gate_evaluated=False,
                  native_ct=reference_native, common_grid=statistics_by_source,
                  voronoi_to_finest_ct_l1=difference(common[0], common[-1]),
                  observed_ct_adjacent_l1={f"{a}_to_{b}": difference(left, right) for a, b, left, right in
                                          zip(levels, levels[1:], common[1:], common[2:])})
    if include_midplanes:
        report["midplanes"] = {label: midplane(grid, fixture) for label, grid in zip(labels, common)}
    if accuracy_registration is not None:
        report["reference_accuracy"] = apply_accuracy(report, accuracy_registration, reference)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--midplanes", action="store_true", help="include common-grid central slab fields")
    parser.add_argument("--reference-accuracy", action="store_true", help="apply the registered CT accuracy gates")
    args = parser.parse_args()
    case = json.loads((args.inputs / "case.json").read_bytes())
    registration = Path(__file__).with_name("reference_accuracy_v1.json").read_bytes() if args.reference_accuracy else None
    measurement = analyze(args.inputs, case, include_midplanes=args.midplanes,
                          accuracy_registration=json.loads(registration) if registration is not None else None)
    if registration is not None:
        measurement["reference_accuracy"]["registration"] = pin(registration)
    report = json.dumps(measurement, sort_keys=True, indent=2, allow_nan=False)
    with args.output.open("x") as stream:
        stream.write(report + "\n")
    if registration is not None and not measurement["reference_accuracy"]["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
