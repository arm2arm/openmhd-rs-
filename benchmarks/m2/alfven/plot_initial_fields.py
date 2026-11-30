"""Plot a periodic line through the measured time-zero C02 field on three cubic meshes."""
import argparse
from fractions import Fraction
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import struct
import tarfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def sha(body):
    return hashlib.sha256(body).hexdigest()


def linked_buffer(archive, name):
    link = json.load(archive.extractfile(name))
    body = archive.extractfile("buffers/" + link["sha256"]).read()
    if sha(body) != link["sha256"] or len(body) != link["bytes"]:
        raise ValueError("Changed archive buffer " + name)
    return body


def words(row):
    return [struct.unpack(">d", bytes.fromhex(word.decode("ascii")))[0] for word in row]


def profile(directory, n):
    summary = json.loads((directory / f"initial-n{n}-regular.json").read_bytes())
    travelling, = (r for r in summary["results"] if r["wave"] == "travelling")
    data = (directory / summary["archive"]["name"]).read_bytes()
    if sha(data) != summary["archive"]["sha256"]:
        raise ValueError("Changed regular-grid archive")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        review = archive.extractfile("review/travelling/outputs/result.json").read()
        measure = json.loads(review)["comparison"]
        if (sha(review) != travelling["review_sha256"] or measure != travelling["measurement"]
                or not measure["passed"] or measure["cells"] != n**3 or measure["mesh"] != "regular"):
            raise ValueError("Unverified wave measurement")
        native = gzip.decompress(linked_buffer(archive, "native/travelling/stdout-link.json"))
        geometry = linked_buffer(archive, "geometry/physical-cells-link.json")
    if sha(native) != travelling["raw_sha256"] or sha(geometry) != summary["geometry"]["geometry"]:
        raise ValueError("Wave or geometry differs from the reviewed data")

    # Use one line parallel to x. All cells contribute to the separately reported L1 norm.
    yz = [0.5 / n, 0.5 / n]
    reference = {c["id"]: c for c in json.loads(gzip.decompress(geometry))["cells"]
                 if c["position"][1:] == yz}
    points = []
    for line in io.BytesIO(native):
        if line.startswith(b"CELL "):
            row = line.split()
            owner = row[1].decode("ascii")
            if owner not in reference:
                continue
            cell = reference.pop(owner)
            x, y, z = words(row[5:8])
            if [x, y, z] != cell["position"]:
                raise ValueError("Native and reference positions differ")
            # B projected onto e1 = (2,-1,0)/sqrt(5). The guide field has zero e1 component.
            bx, by = words(row[21:23])
            lower, upper = map(Fraction, cell["harmonic_bounds"][2:])
            points.append(((x + 2 * y + 3 * z) % 1.0, (2 * bx - by) / (0.1 * math.sqrt(5)),
                           float((lower + upper) / 2)))
    points.sort()
    if reference or [p[0] for p in points] != [i / n for i in range(n)]:
        raise ValueError("Incomplete periodic line")
    points.append((1.0, *points[0][1:]))
    return points, measure["volume_weighted_B_L1_over_amplitude"]


def main(directory, output):
    fig, axes = plt.subplots(1, 3, figsize=(10.8, 3.9), sharex=True, sharey=True)
    fig.subplots_adjust(left=0.078, right=0.986, top=0.73, bottom=0.21, wspace=0.2)
    for ax, n in zip(axes, (8, 16, 32)):
        points, error = profile(directory, n)
        phase, measured, reference = zip(*points)
        ax.plot(phase, reference, color="#414554", linestyle="--", linewidth=1.7,
                label="Analytic cell average")
        ax.plot(phase, measured, color="#096f73", marker="o", markersize=3.3, linewidth=1.8,
                label="Shared-face curl")
        ax.set(title=f"{n}³ cells", xlim=(-0.02, 1.02), ylim=(-1.13, 1.13),
               xticks=(0, 0.25, 0.5, 0.75, 1), yticks=(-1, -0.5, 0, 0.5, 1))
        ax.set_xlabel(f"Full-mesh $L_1$ / amplitude = {error:.3f}", fontsize=9, labelpad=8)
        ax.grid(True, linewidth=0.55, color="#dddfe2")
        ax.tick_params(length=0, pad=4, labelsize=9)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color("#abaeb3")
    axes[0].set_ylabel(r"$\langle\mathbf{B}\rangle\!\cdot\!\mathbf{e}_1\,/\,a$")
    fig.suptitle("Oblique Alfvén wave at initialization", x=0.078, y=0.98, ha="left",
                 fontsize=16, fontweight="semibold")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper right", bbox_to_anchor=(0.993, 0.98),
               ncol=2, fontsize=9, frameon=False)
    fig.text(0.078, 0.83, "Wave phase in turns along one periodic line", fontsize=10, color="#424951")
    try:
        fig.savefig(output, dpi=175, facecolor="white")
    finally:
        plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory with the measured regular-grid archives and summaries")
    parser.add_argument("output", type=Path, help="PNG or PDF figure")
    args = parser.parse_args()
    main(args.directory, args.output)
