"""Attribute the retained initial beta to the field represented in each cell."""

from decimal import Decimal, localcontext
import gzip
import json
from pathlib import Path
import sys

from review_cubic_affine import CASES, DIRECTIONAL_SCHEME, Rows, digest, read_catalog, require, words


def from_words(encoded):
    return tuple(Decimal.from_float(value) for value in words(encoded, len(encoded)))


def magnetic_energy(field):
    return sum(component * component for component in field) / 2


def measure(initial, owners):
    rows = Rows(initial)
    header = next(rows)
    require(header[:6] == [DIRECTIONAL_SCHEME, "TravellingLowBeta", "heun", "1", "0", "2"],
            "exact unboosted low-beta initial snapshot")
    marker = next(rows)
    require(marker[:3] == ["SNAPSHOT", "0", str(len(owners))]
            and words(marker[4:], 1) == (0.,), "starting snapshot with all owners")
    cells = {}
    with localcontext() as context:
        context.prec = 70
        gamma_minus_one = Decimal(2) / 3
        for line in rows:
            if line == ["END_SNAPSHOT", "0"]:
                break
            if line[0] == "POLYGON":
                require(line[1] in cells, "polygon in an already emitted owner chart")
                continue
            require(len(line) == 40 and line[0] == "CELL" and line[1] in owners
                    and line[1] not in cells, "one full snapshot row per owner")
            owner = line[1]
            row = from_words(line[5:])
            volume, mass = row[6:8]
            require(volume > 0 and mass > 0 and row[7:12] == row[21:26],
                    "same analytic total integrals in both field comparisons")
            mean_material = (row[11] - magnetic_energy(row[8:11]) / mass) / volume
            solver_energy, analytic_energy = map(magnetic_energy, (row[16:19], row[26:29]))
            require(solver_energy > 0 and analytic_energy > 0, "positive field energies")
            solver_pressure = gamma_minus_one * (mean_material - solver_energy)
            analytic_pressure = gamma_minus_one * (mean_material - analytic_energy)
            require(abs(solver_pressure - row[20]) <= Decimal("3e-15"),
                    "independent pressure from the original conserved words")
            cells[owner] = {
                "volume": float(volume),
                "solver_pressure": float(solver_pressure),
                "analytic_field_pressure": float(analytic_pressure),
                "solver_beta": float(solver_pressure / solver_energy),
                "analytic_field_beta": float(analytic_pressure / analytic_energy),
                "pressure_difference_from_field": float(gamma_minus_one * (analytic_energy - solver_energy)),
            }
        else:
            raise ValueError("unclosed initial snapshot")
    require(set(cells) == set(owners), "complete literal fixture owner inventory")
    return cells


def review(root):
    proof = json.loads((root / "verification.json").read_bytes())
    native = proof["native"]["cases"]["heun-1"]
    chosen = native["observed"]["case"]
    require((chosen["method"], chosen["steps"], chosen["boost"]) == CASES["heun-1"]
            and chosen["source"] == proof["source"] and chosen["profile"] == "directional-low-beta"
            and native["complete"] is True and proof["verdict"]["passed"] is False,
            "retained original low-beta failure")
    catalogue, owners = read_catalog(root / "catalog.txt")
    packed = (root / "heun-1.gz").read_bytes()
    initial = gzip.decompress(packed)
    require(digest(catalogue) == chosen["catalog_sha256"]
            and digest(packed) == native["compressed"]["sha256"]
            and digest(initial) == native["observed"]["stdout_sha256"],
            "same immutable initial words and catalogue")
    cells = measure(initial, owners)
    solver_max = max(cells, key=lambda owner: cells[owner]["solver_beta"])
    analytic_max = max(cells, key=lambda owner: cells[owner]["analytic_field_beta"])
    require(abs(cells[solver_max]["solver_beta"]
                - proof["verdict"]["cases"]["heun-1"]["low_beta_initial"]["beta_max"]) <= 2e-14,
            "reproduced original failing initial beta")
    return dict(schema="openmhd-cf-beta-initial-attribution-v1", source=proof["source"],
                original_workflow=native["workflow"]["uuid"], cells=cells,
                highest_solver_beta_owner=solver_max, highest_analytic_field_beta_owner=analytic_max,
                solver_outside_limit=sorted(owner for owner, row in cells.items() if row["solver_beta"] > 0.05),
                analytic_field_outside_limit=sorted(owner for owner, row in cells.items()
                                                   if row["analytic_field_beta"] > 0.05))


if __name__ == "__main__":
    root, output = map(Path, sys.argv[1:])
    verdict = review(root)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(verdict, stream, indent=2, allow_nan=False)
        stream.write("\n")
