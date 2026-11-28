"""Replay the archived C02 reference workflows and tabulate their original fields."""

import argparse
import ast
import hashlib
import io
import json
import math
import tarfile
from fractions import Fraction
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def measurements(wave):
    require(wave["schema"] == "openmhd-c02-analytic-reference-v1", "reference schema")
    cells = wave["cells"]
    require(
        [c["name"] for c in cells] == ["seam-box", "skew-tetrahedron"], "cell inventory"
    )
    rows = {}
    for cell in cells:
        samples = cell["samples"]
        require(
            [r["period_fraction"] for r in samples] == ["0", "1/4", "1/2", "1"],
            "sample clocks",
        )
        widths = []
        for row in samples:
            for clock in ("physical_time_harmonic", "ideal_fraction_harmonic"):
                for component in ("cosine", "sine"):
                    lo, hi = map(Fraction, row[clock][component])
                    require(-1 <= lo <= hi <= 1, "ordered harmonic enclosure")
                    widths.append(hi - lo)
        require(max(widths) <= Fraction(1, 2**90), "registered harmonic tolerance")
        first, quarter = samples[:2]
        initial = first["cell_average"]
        rows[cell["name"]] = {
            "volume": first["volume"],
            "initial_point_to_mean_B": math.dist(
                first["centroid_point"]["magnetic"], initial["magnetic"]
            ),
            "quarter_change_mean_B": math.dist(
                quarter["cell_average"]["magnetic"], initial["magnetic"]
            ),
            "initial_pressure_from_averages": initial["pressure_from_cell_averages"],
            "thermodynamic_pressure": initial["pressure"],
            "maximum_harmonic_width": float(max(widths)),
        }
    return rows


def verify(folder, source_dir):
    index = json.loads((folder / "index.json").read_bytes())
    packet = (folder / "evidence.tar.gz").read_bytes()
    require(
        sha(packet) == index["sha256"] and len(packet) == index["bytes"],
        "original archive",
    )
    source_files = {
        name: (source_dir / name).read_bytes()
        for name in (
            "fourier_cell.py",
            "oblique_wave.py",
            "reference_case.py",
            "reference_job.py",
            "test_oblique_wave.py",
        )
    }
    require(
        {name: sha(body) for name, body in source_files.items()} == index["sources"],
        "frozen source files",
    )
    tree = ast.parse(source_files["test_oblique_wave.py"])
    klass = next(
        n
        for n in tree.body
        if isinstance(n, ast.ClassDef) and n.name == "ObliqueWaveReferenceTests"
    )
    methods = sorted(
        n.name
        for n in klass.body
        if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")
    )
    require(len(methods) == len(set(methods)) == 10, "ten registered direct controls")
    by_key = {f"test{i:02d}": name for i, name in enumerate(methods)}
    waves = ("travelling", "standing")
    scopes = {"import", *by_key, *waves}
    require(set(index["cases"]) == scopes, "workflow inventory")
    normal = (
        "reana.yaml",
        "job.json",
        "service.json",
        "terminal.json",
        "job.log",
        "witness.json",
    )
    expected = {k + "/" + f for k in scopes for f in normal} | {
        k + "/reference.json" for k in waves
    }
    uids = set()
    numbers = {}
    with tarfile.open(fileobj=io.BytesIO(packet)) as archive:
        require(
            set(archive.getnames()) == expected
            and len(archive.getmembers()) == len(expected)
            and all(member.isfile() for member in archive.getmembers()),
            "archive contents",
        )
        for key in sorted(scopes):
            row = index["cases"][key]
            data = {f: archive.extractfile(key + "/" + f).read() for f in normal}
            job, service, terminal, witness = (
                json.loads(data[f])
                for f in ("job.json", "service.json", "terminal.json", "witness.json")
            )
            uid = service["uuid"]
            require(
                terminal["id"] == row["uuid"] == uid
                and uid not in uids
                and terminal["version"] == 1
                and terminal["status"] == "finished"
                and service["workflow"] == terminal["workflow"]
                and service["spec"] == sha(data["reana.yaml"]),
                key + " terminal workflow",
            )
            uids.add(uid)
            require(
                job["source"] == index["source"]
                and job["files"] == index["sources"]
                and job["methods"] == methods
                and row["job_sha256"] == sha(data["job.json"])
                and row["witness_sha256"] == sha(data["witness.json"])
                and witness["job"] == job
                and witness["passed"] is row["passed"] is True
                and row["role"] == job["role"]
                and witness["log_sha256"] == sha(data["job.log"]),
                key + " source and output",
            )
            names = {"witness.json", "job.log"}
            if key in waves:
                names.add("reference.json")
                raw = archive.extractfile(key + "/reference.json").read()
                data["reference.json"] = raw
                require(
                    raw == (folder / (key + ".json")).read_bytes()
                    and witness["output_sha256"] == sha(raw)
                    and witness["output_bytes"] == len(raw),
                    key + " original reference",
                )
            require(
                service["outputs"]
                == {f: {"bytes": len(data[f]), "sha256": sha(data[f])} for f in names},
                key + " downloaded artifacts",
            )
            if key == "import":
                require(
                    job["role"] == "import"
                    and job["parent"] is None
                    and witness["methods_executed"] == 0
                    and witness["paths_compiled"] == len(source_files),
                    "import-only prerequisite",
                )
                continue
            require(
                job["parent"] == index["cases"]["import"]["uuid"],
                key + " original prerequisite",
            )
            if key in by_key:
                require(
                    job["role"] == "control"
                    and job["selector"] == row["selector"] == by_key[key]
                    and job["selector"] in data["job.log"].decode()
                    and witness["methods_executed"] == 1
                    and all(
                        witness[n] == 0
                        for n in (
                            "errors",
                            "failures",
                            "skips",
                            "unexpected_successes",
                            "expected_failures",
                        )
                    ),
                    key + " selected control",
                )
            else:
                payload = json.loads(data["reference.json"])
                require(
                    job["role"] == "fixture"
                    and job["wave"] == payload["case"] == key
                    and witness["methods_executed"] == 0,
                    key + " analytic fixture",
                )
                numbers[key] = measurements(payload)
    return {
        "source": index["source"],
        "workflows": len(uids),
        "controls": len(methods),
        "cells": numbers,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            verify(args.packet, Path(__file__).resolve().parent),
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
    )
