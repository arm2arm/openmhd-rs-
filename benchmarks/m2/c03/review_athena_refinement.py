"""Measure the Cartesian CT initialization ladder before C03 evolution."""

import argparse
import gzip
import json
import math
from pathlib import Path
from uuid import UUID

import numpy as np

from reference import FIXTURES, RUN, pin
from review_athena_initial import ct_rows
from review_c03_initial import BLAST, expected
from review_initial import LOCAL_LIMIT, require


SCHEMA = "openmhd-c03-ct-initial-refinement-v1"
RESOLUTIONS = (8, 16, 32)
CHANNELS = ("dens", "mom1", "mom2", "mom3", "Etot", "press", "Bcc1", "Bcc2", "Bcc3", "ct_divergence")
CONSERVED = slice(0, 5)
MAGNETIC = slice(6, 9)


def initial_grid(table, name, n):
    grid = np.empty((n, n, n, len(CHANNELS)), dtype=np.float64)
    max_initial_error = 0.0
    hot_cells = 0
    for indices, center, observed in ct_rows(table, n):
        row = tuple(observed[channel] for channel in CHANNELS)
        material, _, pressure, field = expected(name, center, 1 / n)
        total_energy = material[4] + 0.5 * math.fsum(b * b for b in field)
        target = (*material[:4], total_energy, pressure, *field, 0.0)
        error = max(abs(value - exact) for value, exact in zip(row, target))
        require(row[0] > 0 and row[5] > 0 and row[9] == 0.0 and error <= LOCAL_LIMIT,
                "positive CT state with matching analytic initial integrals and zero staggered divergence")
        max_initial_error = max(max_initial_error, error)
        hot_cells += name == BLAST and pressure == 100.0
        grid[indices] = row
    facts = dict(n=n, cells=n**3, max_analytic_cell_error=max_initial_error,
                 integrated_conserved=grid[..., CONSERVED].mean(axis=(0, 1, 2)).tolist(),
                 integrated_magnetic=grid[..., MAGNETIC].mean(axis=(0, 1, 2)).tolist(),
                 min_density=float(grid[..., 0].min()), min_pressure=float(grid[..., 5].min()),
                 max_abs_ct_divergence=float(np.max(np.abs(grid[..., 9]))))
    if name == BLAST:
        facts["hot_volume"] = hot_cells / n**3
    return grid, facts


def restrict(fine, n):
    size = fine.shape[0]
    require(size >= n > 0 and size % n == 0 and fine.shape[:3] == (size,) * 3 and fine.ndim == 4,
            "nested Cartesian comparison grids")
    ratio = size // n
    # Identical cell volumes within a grid. Use the same averaging for
    # conserved means and for separately exported pressure and B.
    return fine.reshape(n, ratio, n, ratio, n, ratio, fine.shape[-1]).mean(axis=(1, 3, 5), dtype=np.float64)


def spectrum(magnetic):
    n = magnetic.shape[0]
    require(magnetic.shape == (n, n, n, 3), "Cartesian three-component magnetic field")
    modes = np.fft.fftfreq(n, d=1 / n)
    radius = np.sqrt(modes[:, None, None]**2 + modes[None, :, None]**2 + modes[None, None, :]**2)
    shells = np.floor(radius + 0.5).astype(np.intp)
    transform = np.fft.fftn(magnetic, axes=(0, 1, 2)) / n**3
    energy = 0.5 * np.sum(np.abs(transform)**2, axis=-1)
    by_shell = np.bincount(shells.ravel(), weights=energy.ravel())
    return dict(magnetic_energy_by_shell=by_shell.tolist(),
                magnetic_energy_real_space=float(0.5 * np.mean(np.sum(magnetic**2, axis=-1))),
                magnetic_energy_spectrum=float(by_shell.sum()))


def adjacent_difference(coarse, fine):
    reduced = restrict(fine, coarse.shape[0])
    difference = reduced - coarse
    return dict(coarse=coarse.shape[0], fine=fine.shape[0],
                component_l1=dict(zip(CHANNELS, np.abs(difference).mean(axis=(0, 1, 2)).tolist())),
                magnetic_vector_l1=float(np.linalg.norm(difference[..., MAGNETIC], axis=-1).mean()),
                restricted_fine_conserved=reduced[..., CONSERVED].mean(axis=(0, 1, 2)).tolist())


def analyze(directory, origin):
    name = origin["fixture"]
    levels = origin["levels"]
    keys = [str(n) for n in RESOLUTIONS]
    require(name in FIXTURES and set(levels) == set(keys), "one registered three-resolution CT fixture")
    jobs = [origin["build_workflow"], origin["reader_import"], *(levels[key]["workflow"] for key in keys)]
    require(len(set(jobs)) == len(jobs) and all(str(UUID(uid)) == uid for uid in jobs),
            "distinct original REANA allocations")
    reports, differences = [], []
    coarse = None
    filenames = {f"n{n}.{suffix}" for n in RESOLUTIONS
                 for suffix in ("json", "tab" if n == 8 else "tab.gz")}
    require(set(origin["files"]) == filenames, "complete pinned CT table and receipt inventory")
    for n in RESOLUTIONS:
        case_path = f"n{n}.json"
        data_path = f"n{n}." + ("tab" if n == 8 else "tab.gz")
        case_body, table_body = ((directory / filename).read_bytes() for filename in (case_path, data_path))
        require(pin(case_body) == origin["files"][case_path] and pin(table_body) == origin["files"][data_path],
                "same downloaded CT input bytes")
        receipt = json.loads(case_body)
        case, execution = receipt["case"], receipt["command"]
        selected = levels[str(n)]
        argv = ["./athena", "-i", "athinput.initial", f"problem/fixture={name}",
                f"time/tlim={FIXTURES[name]}", "time/nlim=0"]
        if n != 8:
            argv.extend(f"mesh/nx{axis}={n}" for axis in (1, 2, 3))
        require(receipt["schema"] == RUN and execution["returncode"] == 0 and execution["timed_out"] is False
                and execution["argv"] == argv and case["fixture"] == name and case["n"] == n
                and case["build_workflow"] == origin["build_workflow"] and case["build"] == origin["build_receipt"]
                and case["input"] == origin["input"] and case["source"] == selected["source"],
                "same actual cycle-zero resolution and frozen initial data")
        if n == 8:
            raw = table_body
        else:
            require(receipt["compressed_table"] == pin(table_body), "same compressed table")
            raw = gzip.decompress(table_body)
        require(receipt["table"] == pin(raw), "whole native CT table")
        grid, facts = initial_grid(raw, name, n)
        facts.update(spectrum(grid[..., MAGNETIC]))
        reports.append(facts)
        if coarse is not None:
            differences.append(adjacent_difference(coarse, grid))
        coarse = grid
    return dict(schema=SCHEMA, origin=origin, physical_evolution=False, initial_checks_passed=True,
                initial_metrics=reports, adjacent_differences=differences)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    origin = json.loads((args.inputs / "origin.json").read_bytes())
    report = analyze(args.inputs, origin)
    with args.output.open("x") as stream:
        json.dump(report, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
