#!/usr/bin/env python3
"""Intersect the actual periodic 3D Voronoi cells with the central xy plane."""
import argparse
import hashlib
from itertools import product
import json
import math
from pathlib import Path
import subprocess
import tempfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from matplotlib.colors import LogNorm
import numpy as np

from check import G, M, read

TIME_UNIT_YEARS = 9487.299026579452
FPS = 12


def clip(poly, normal, bound):
    out = []
    left = poly[-1]
    dleft = float(left[0]*normal[0] + left[1]*normal[1] - bound)
    for right in poly:
        dright = float(right[0]*normal[0] + right[1]*normal[1] - bound)
        if (dleft <= 0.) != (dright <= 0.):
            out.append((dleft * right - dright * left) / (dleft - dright))
        if dright <= 0.:
            out.append(right)
        left, dleft = right, dright
    return np.asarray(out)


def area(poly):
    a = poly - poly[0]
    b = np.roll(a, -1, axis=0)
    return 0.5 * abs(float(np.sum(a[:, 0]*b[:, 1] - a[:, 1]*b[:, 0])))


def plane_values(normals, vertices):
    return (normals[:, 0, None]*vertices[None, :, 0]
            + normals[:, 1, None]*vertices[None, :, 1])


def power_slice(rows, extent):
    """Use every relevant periodic image and verify each output power cell."""
    length = G["box"]
    center = np.asarray(G["center"])
    sites = np.asarray([c["site"] for c in rows]) - center
    # Images over z share a projection. At z=0 the nearest z copy
    # dominates every other z copy of the same (x,y) image everywhere.
    sites[:, 2] -= length * np.round(sites[:, 2] / length)
    images = np.array([(i*length, j*length, 0.) for i, j in product((-1, 0, 1), repeat=2)])
    points = (sites[None, :, :] + images[:, None, :]).reshape(-1, 3)
    planar = points[:, :2]
    norms = np.sum(points**2, axis=1)
    rectangle = np.asarray([(-extent, -extent), (extent, -extent),
                            (extent, extent), (-extent, extent)])
    power_at_corners = norms[:, None] - 2*plane_values(planar, rectangle)
    result = []
    max_violation = 0.
    for i, p in enumerate(planar):
        if np.any(np.all(power_at_corners < power_at_corners[i], axis=1)):
            continue
        normal = 2*(planar - p)
        bound = norms - norms[i]
        # Nearest competitors shrink the starting polygon before
        # exact clipping against every competitor that still cuts it.
        order = np.argsort(np.sum((points-points[i])**2, axis=1))
        poly = rectangle
        for j in order[:20]:
            poly = clip(poly, normal[j], bound[j])
            if len(poly) < 3:
                break
        if len(poly) < 3:
            continue
        candidates = np.flatnonzero(np.max(plane_values(normal, poly) - bound[:, None], axis=1) > 0.)
        for j in candidates:
            poly = clip(poly, normal[j], bound[j])
            if len(poly) < 3:
                break
        if len(poly) < 3 or area(poly) <= 1e-14:
            continue
        violation = float(np.max(plane_values(normal, poly) - bound[:, None]))
        if violation > 2e-11:
            raise ValueError(f"Incorrect power-cell vertex, owner image {i}, residual {violation}")
        max_violation = max(max_violation, violation)
        result.append((i % len(rows), poly))
    coverage = sum(area(poly) for _, poly in result) / (2*extent)**2
    if abs(coverage-1) > 2e-10:
        raise ValueError(f"Voronoi slice coverage failed: {coverage}")
    return result, dict(fraction=coverage, polygon_count=len(result), max_power_violation=max_violation)


def picture(frame, dest, mode, last_time, initial_density_max):
    fig, axis = plt.subplots(figsize=(8, 7), dpi=144, facecolor="#0e1621")
    fig.subplots_adjust(left=0.13, right=0.86, top=0.82, bottom=0.15)
    xy_limit = G["box"]/2
    rows = frame["cells"]
    clipped, coverage = power_slice(rows, xy_limit)
    # The source densities are the finite-volume averages in physical cells.
    vmin = M["ambient_density"]
    polygons = PolyCollection([p for _, p in clipped],
                array=np.array([rows[i]["density"] for i, _ in clipped]),
                cmap="magma", norm=LogNorm(vmin=vmin, vmax=initial_density_max),
                edgecolors="#bad2e7", linewidths=0.34)
    axis.add_collection(polygons)
    axis.set(xlim=(-xy_limit, xy_limit), ylim=(-xy_limit, xy_limit), aspect="equal",
             xlabel="x / cloud radius", ylabel="y / cloud radius")
    for spine in axis.spines.values():
        spine.set_color("#92a9be")
    axis.tick_params(colors="#b9ccdb")
    axis.xaxis.label.set_color("#d3e2ec")
    axis.yaxis.label.set_color("#d3e2ec")
    bar = fig.colorbar(polygons, ax=axis, fraction=0.043, pad=0.03)
    bar.set_label("Gas density [M / R³]", color="#d3e2ec")
    bar.ax.tick_params(colors="#b9ccdb")
    bar.outline.set_edgecolor("#92a9be")
    fig.text(0.13, 0.94, "Evrard-style periodic gas collapse", color="#f0f5fb",
             weight="bold", fontsize=18)
    time = frame["time"]
    fig.text(0.13, 0.89,
             f"t = {time:.3f} dynamical units  ·  {time*TIME_UNIT_YEARS/1000:.2f} kyr",
             color="#d3e2ec", fontsize=11)
    owners = "100 Voronoi cells" if last_time == 0 else "100 moving Voronoi cells"
    fig.text(0.13, 0.05, f"Central xy slice  ·  {owners}  ·  {mode} through t={last_time:.3f}",
             color="#b9ccdb", fontsize=10)
    fig.savefig(dest, dpi=144)
    plt.close(fig)
    return dict(time=time, **coverage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("verdict", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    verdict = json.loads(args.verdict.read_text())
    archive_hash = hashlib.sha256(args.archive.read_bytes()).hexdigest()
    if verdict["stdout_sha256"] != archive_hash:
        raise ValueError("Wrong simulated state archive")
    case, _, frames, _, _ = read(args.archive)
    if not frames:
        raise ValueError("No complete frames available")
    if len(frames) == 1:
        mode = "Initial geometry preview"
    elif verdict["passed"]:
        mode = "Qualified "+case
    else:
        mode = "Incomplete "+case+" diagnostic"
    args.destination.mkdir(parents=True, exist_ok=True)
    checks = []
    last = frames[-1]["time"]
    vmax = max(c["density"] for f in frames for c in f["cells"])
    checks.append(picture(frames[0], args.destination / "initial-voronoi-slice.png", mode, last, vmax))
    records = dict(source_sha256=archive_hash, mode=mode, start=frames[0]["time"], end=last,
                   density_min=M["ambient_density"], density_max=vmax, coverage=checks)
    if len(frames) > 1:
        picture(frames[-1], args.destination / "latest-voronoi-slice.png", mode, last, vmax)
        with tempfile.TemporaryDirectory() as path:
            tmp = Path(path)
            repeats = math.ceil(4 * FPS / len(frames))
            checks.clear()
            for j, frame in enumerate(frames):
                filename = tmp / f"state-{j:04d}.png"
                checks.append(picture(frame, filename, mode, last, vmax))
                for i in range(repeats):
                    (tmp / f"frame-{j*repeats+i:04d}.png").symlink_to(filename)
            movie = args.destination / f"evrard-{case}.mp4"
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-framerate", str(FPS),
                            "-i", str(tmp / "frame-%04d.png"), "-c:v", "libx264",
                            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(movie)], check=True)
            subprocess.run(["ffmpeg", "-nostdin", "-xerror", "-v", "error", "-i", str(movie),
                            "-map", "0:v:0", "-f", "null", "-"], check=True)
            probe = subprocess.check_output(["ffprobe", "-v", "error", "-count_frames",
                "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames,codec_name,width,height",
                "-of", "json", str(movie)])
            stream, = json.loads(probe)["streams"]
            if int(stream["nb_read_frames"]) != len(frames)*repeats:
                raise ValueError("Wrong number of decoded movie frames")
            records.update(movie=movie.name, mp4_sha256=hashlib.sha256(movie.read_bytes()).hexdigest(),
                           full_decode_passed=True, stream=stream, fps=FPS)
    (args.destination / "slice-verification.json").write_text(json.dumps(records, indent=2)+"\n")


if __name__ == "__main__":
    main()
