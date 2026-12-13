"""Decompose common-grid squared errors of archived vortex endpoints. No new gate."""
import argparse
import gzip
import json
from pathlib import Path
import tempfile

import numpy as np

from reduce import HERE, ROOT, digest, read, require, unpack
from review_c03_campaign import extract_snapshot, sha256_pin
from review_c03_fields import ct_endpoint, difference, restrict
from voronoi_cartesian_remap import CHANNELS, c03_origin, project, unpack_snapshot

FIXTURE = "periodic-orszag-tang-v1"
ARCHIVE = ROOT / "tests/reference/m2_c03_recovery"


def modes(grid, reference):
    result = {}
    for key in ("mom1", "mom2", "mom3", "Etot", "Bcc1", "Bcc2", "Bcc3"):
        k = CHANNELS.index(key)
        a, b = grid[..., k], reference[..., k]
        u, v = (np.fft.fftn(field, norm="forward") for field in (a, b))
        total = float(np.mean((a - b) ** 2))
        require(total > 0 and np.isclose(np.sum(abs(u - v) ** 2), total, rtol=1e-12, atol=0),
                "Parseval on the full comparison grid")
        delta = abs(u) - abs(v)
        deficit = float(np.minimum(delta, 0).ravel() @ np.minimum(delta, 0).ravel())
        excess = float(np.maximum(delta, 0).ravel() @ np.maximum(delta, 0).ravel())
        # 2 |u| |v| (1 - cos(theta)) without dividing by tiny mode magnitudes.
        phase = float(2 * np.sum(abs(u) * abs(v) - np.real(u * v.conj())))
        require(np.isclose(deficit + excess + phase, total, rtol=1e-11, atol=0), "squared error identity")
        result[key] = dict(mean_square=total, amplitude_deficit=deficit, amplitude_excess=excess, phase=phase)
    return result


def newton32(folder, report):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for k, name in enumerate(("initial", "trace")):
            packed = folder / (name + ".gz")
            require(digest(packed) == report["outputs"][packed.name] and
                    unpack(packed, work / name) == report["commands"][k]["stdout"], "Newton native stream")
        extract_snapshot(work / "trace", work / "snapshot")
        cells, end = unpack_snapshot((work / "snapshot").read_bytes(), 32)
        original, fixture, velocity = c03_origin((work / "initial").read_bytes(), 32)
        require(fixture == FIXTURE and end == 1., "Newton vortex time")
        grid, remap = project(cells, original, 32, 16, frame_velocity=velocity, time=end)
    require(remap == report["remap"], "same conservative remap")
    return grid


def analyze(ct_root, campaigns):
    registration = read(HERE / "reference_accuracy_v1.json")["fixtures"][FIXTURE]
    row = registration["spatial"][-1]
    path = ct_root / FIXTURE / "ct-n128.tab.gz"
    require(row["n"] == 128 and sha256_pin(path) == row["compressed_table"], "frozen CT128 table")
    with gzip.open(path, "rb") as stream:
        values, _ = ct_endpoint(stream, 128, registration["time"], row["cycle"])
    reference = restrict(values, 16)
    records = {}
    for campaign in campaigns:
        root = ARCHIVE / campaign.name
        files = sorted(root.glob("vortex-n64-*.json.gz"))
        if (root / "newton-rigid32.json").exists():
            files.append(root / "newton-rigid32.json")
        require(files, "at least one archived vortex endpoint per campaign")
        for path in files:
            if path.suffix == ".gz":
                report = json.loads(gzip.decompress(path.read_bytes()))
                measurement = report["measurement"]
                pin = measurement["origin"]["files"]["grid.npz"]
                files_matching = [file for file in (campaign / report["case"]["name"]).glob("*/inputs/grid.npz")
                                  if sha256_pin(file) == pin]
                require(files_matching, "authenticated common-grid file")
                grid = np.load(files_matching[0], allow_pickle=False)["fields"]
                errors = measurement["reference_accuracy"]["fields"]["errors"]
            else:
                report = read(path)
                grid = newton32(campaign / "newton-rigid32", report)
                errors = report["errors"]
            require(report["case"]["fixture"] == FIXTURE and report["case"]["source"].startswith(campaign.name)
                    and difference(grid, reference) == errors, "all twelve archived L1 differences")
            records[str(path.relative_to(ARCHIVE))] = dict(receipt_sha256=digest(path), l1=errors,
                                                          squared_error=modes(grid, reference))
    return dict(schema="openmhd-c03-vortex-modes-v1", physical_gate_evaluated=False,
                ct128=row["compressed_table"], common_grid=16, records=records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ct_root", type=Path)
    parser.add_argument("campaigns", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps(analyze(args.ct_root, args.campaigns), indent=2, allow_nan=False))
