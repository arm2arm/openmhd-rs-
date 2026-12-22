"""Apply the registered joint rule to the Rust shared-face cubic curl."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from attribution import evaluate
from criterion import OPERATORS, decide
from m2b_o02 import SCALE, analytical
from m2b_periodic_geometry import generators, irregular_with_ridges
from m2c_localized_refinement import BACKGROUND, third_polygon_moments
from m2c_shared_face_map import Stream
from m2c_shared_face_spatial import encode_fields, ordered_polygons, polygon_moments, volume_reference
from oblique_wave import AMPLITUDE, GUIDE
from reference import wave_data

SEEDS = (2026122201, 2026122202, 2026122203)
SIZES = (16, 32, 64)
FIELDS = ("o02", "wave")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def native(program, packet, count):
    with TemporaryDirectory() as work:
        source, output = Path(work) / "input.bin", Path(work) / "output.bin"
        source.write_bytes(packet)
        subprocess.run([program, source, output, "1", "shared", "cubic-compact-metric"],
                       check=True, timeout=1650)
        reader = Stream(output)
        require((reader.label(), reader.label(), reader.label(), reader.count()) ==
                ("periodic-shared-face-cubic-curl-v1", "cubic-compact-metric",
                 "a-point-b-cell-average-v1", count), "native header")
        return reader.array(6*count).reshape(-1, 6)


def measure(program, n, seed):
    mesh, vertices, faces = irregular_with_ridges(n, generators(n, True, seed))
    groups = list(polygon_moments(mesh, ordered_polygons(mesh, vertices, faces)))
    third = np.empty((len(mesh["area"]), 10))
    for ix, d, e, area, _ in groups:
        third[ix] = third_polygon_moments(d, e, area, mesh["normal"][ix])
    cov, average, bound, gap = volume_reference(mesh, n, "new")
    potential, wave, uncertainty = wave_data(mesh, groups)
    cases = dict(o02=(analytical(mesh["cell"])[0], average, np.asarray(BACKGROUND), SCALE, bound + gap),
                 wave=(potential, wave, np.asarray(GUIDE), AMPLITUDE, uncertainty/AMPLITUDE))
    volume = mesh["vol"]

    def rms(v):
        return dict(zip(OPERATORS, np.sqrt(np.average(v*v, weights=volume, axis=0)).tolist()))

    rows = {}
    for name, (samples, target, mean, scale, reference) in cases.items():
        packet = encode_fields(mesh, samples, mean, cov) + b"M2CCUB01" + third.astype("<f8").tobytes()
        out = native(program, packet, n**3)
        truth, field = mean + target, out[:, :3]
        exact, fitted = evaluate(mesh, [truth, field])[..., :3]
        checks = dict(reference=float(reference),
                      operators=float(np.max(np.abs(fitted - out[:, 3:]))/scale),
                      mean=float(np.max(np.abs(np.average(field - mean, weights=volume, axis=0)))/scale),
                      signed=float(np.max(np.abs(np.average(out[:, 4:], weights=volume, axis=0)))/scale))
        for key, limit in dict(reference=1e-5, operators=2e-11, mean=1e-9, signed=1e-12).items():
            require(checks[key] <= limit, f"{name} {key} {checks[key]}")
        error = np.average(np.linalg.norm(field - truth, axis=1), weights=volume)
        rows[name] = dict(l1=float(error/np.average(np.linalg.norm(target, axis=1), weights=volume)),
                          raw=rms(fitted), exact=rms(exact), residual=rms(fitted - exact), checks=checks)
    return dict(n=n, seed=seed, faces=len(mesh["area"]), fields=rows)


def reduce(rows):
    table = {(r["seed"], r["n"]): r["fields"] for r in rows}
    require(set(table) == {(s, n) for s in SEEDS for n in SIZES}, "incomplete matrix")
    decisions = {f: [decide([table[s, n][f] for n in SIZES]) for s in SEEDS] for f in FIELDS}
    return dict(decisions=decisions, passed=all(d["joint"] for v in decisions.values() for d in v))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--case", nargs=3, metavar=("PROGRAM", "N", "SEED"))
    parser.add_argument("--reduce", type=Path)
    args = parser.parse_args()
    if args.case:
        result = measure(str(Path(args.case[0]).resolve()), int(args.case[1]), int(args.case[2]))
    else:
        cases = [json.loads(p.read_text()) for p in sorted(args.reduce.glob("n*.json"))]
        result = dict(cases=cases, **reduce(cases))
    args.output.write_text(json.dumps(result, indent=1, allow_nan=False) + "\n")
