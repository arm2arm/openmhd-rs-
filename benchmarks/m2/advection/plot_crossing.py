"""Render sections of a periodic 3D Voronoi mesh from an original F01 endpoint."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize
from matplotlib.transforms import Affine2D
import numpy as np
from scipy.spatial import cKDTree

from reduce_evolution import observe


PROFILES = {
    None: (("deforming", "original", "zero"), "bc35d81047441c6a30054ea16df1834afe43524f", 20261122),
    "low-dissipation-point-v1": (
        ("deforming", "fresh-a", "imposed"), "1ac1e48f9db0948c9c48716eb4a730c813001585", 2026112701,
    ),
}


def checked_endpoint(directory, transport=None):
    report = json.loads((directory / "result.json").read_bytes())
    selection = report["selection"]
    n = selection["n"]
    wanted, protocol, _ = PROFILES[transport]
    family, result = observe(directory, n, transport=transport)
    if (family[0] != wanted or n not in (8, 16, 32) or selection["protocol"] != protocol
            or not result["complete"]):
        raise ValueError("Expected the original complete F01 endpoint for this rendering profile")
    with np.load(directory / "observations.npz", allow_pickle=False) as arrays:
        initial = arrays["initial_sites"]
        # Original F01 holds this M02 generator velocity fixed for the entire trajectory.
        velocity = 0.05 * np.sin(math.tau * np.roll(initial, -1, axis=1))
        generators = (initial + report["time"] * velocity) % 1
        tree = cKDTree(generators, boxsize=1.)
        owners = tree.query(arrays["centroid"] % 1)[1]
        if not np.array_equal(owners, np.arange(n**3)):
            raise ValueError("A reconstructed Voronoi cell does not own its native centroid")
        field = arrays["magnetic"]
        reference = arrays["volume_reference_b"]
        return tree, (field[:, 2], reference[:, 2], np.linalg.norm(field - reference, axis=1)), result


def section_maps(tree):
    # Three visible faces of [1/8, 7/8]^3. Query the full 3D periodic diagram
    # at each pixel centre. A 2D Voronoi diagram of projected sites would differ.
    samples = 560
    local = (np.arange(samples) + .5) / samples
    s, t = np.meshgrid(local, local)
    zeros, ones = np.zeros_like(s), np.ones_like(s)
    coordinates = ((s, zeros, t), (ones, s, t), (s, t, ones))
    cosine = math.sqrt(3) / 2
    transforms = (
        Affine2D.from_values(cosine, -.5, 0, 1, 0, 0),
        Affine2D.from_values(cosine, .5, 0, 1, cosine, -.5),
        Affine2D.from_values(cosine, -.5, cosine, .5, 0, 1),
    )
    sections = []
    for xyz, transform in zip(coordinates, transforms):
        world = .125 + .75 * np.stack(xyz, axis=-1)
        owner = tree.query(world)[1]
        boundary = np.zeros_like(owner, dtype=bool)
        boundary[1:, :] |= owner[1:, :] != owner[:-1, :]
        boundary[:, 1:] |= owner[:, 1:] != owner[:, :-1]
        sections.append((owner, boundary, transform))
    return sections


def plot(directory, output, transport=None):
    tree, fields, measure = checked_endpoint(directory, transport)
    sections = section_maps(tree)
    magnitude = max(1., math.ceil(max(float(abs(field).max()) for field in fields[:2])))
    signed = Normalize(-magnitude, magnitude)
    largest_error = float(fields[2].max())
    residual_limit = max(1., math.ceil(largest_error)) if transport is None else max(0.01, largest_error)
    residual = Normalize(0., residual_limit)
    fig, axes = plt.subplots(1, 3, figsize=(12, 5.25))
    fig.subplots_adjust(left=.032, right=.972, bottom=.245, top=.765, wspace=.12)
    captions = ("Evolved field", "Analytic cell average", "Vector error magnitude")
    cosine = math.sqrt(3) / 2
    corners = np.array(((0, 0), (1, 0), (1, 1), (0, 1), (0, 0)))
    palettes = ("RdBu_r", "RdBu_r", "magma")
    norms = (signed, signed, residual)
    try:
        for ax, values, title, palette, norm in zip(axes, fields, captions, palettes, norms):
            cmap = plt.get_cmap(palette)
            for owners, boundary, transform in sections:
                rgba = cmap(norm(values[owners]))
                rgba[boundary, :3] *= .48
                ax.imshow(rgba, extent=(0, 1, 0, 1), origin="lower", interpolation="nearest",
                          transform=transform + ax.transData, zorder=1)
                outline = transform.transform(corners)
                ax.plot(outline[:, 0], outline[:, 1], color="#40464b", lw=.65, zorder=2)
            ax.set(xlim=(-.1, 2*cosine+.11), ylim=(-.68, 1.58), aspect="equal")
            ax.set_title(title, fontsize=13, fontweight="semibold", pad=1)
            ax.set_axis_off()
        for x, y, label in ((.5*cosine-.05, -.36, "x"), (1.5*cosine+.05, -.36, "y"),
                            (-.09, .46, "z")):
            axes[0].text(x, y, label, color="#465568", va="center", fontsize=9, style="italic")
        fig.text(.045, .93, "Magnetic transport on a deforming Voronoi mesh",
                 fontsize=20, weight="semibold", color="#132638")
        fig.text(.046, .865, f"After one box crossing   ·   {measure['n']}³ cells   ·   jitter seed {PROFILES[transport][2]}"
                 f"   ·   {measure['steps']} accepted Heun steps", fontsize=10.5, color="#465568")
        for rect, palette, norm, label in (
                ((.145, .195, .42, .02), palettes[0], signed, r"Cell-average $B_z$  (code units)"),
                ((.722, .195, .20, .02), palettes[2], residual, r"$|\mathbf{B}-\mathbf{B}_{\rm ref}|$  (code units)")):
            bar = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=palette), cax=fig.add_axes(rect),
                               orientation="horizontal", ticks=np.linspace(norm.vmin, norm.vmax, 5))
            bar.ax.tick_params(length=2, labelsize=8)
            bar.outline.set_linewidth(.4)
            bar.set_label(label, fontsize=10, labelpad=2)
        fig.text(.046, .036, "Sections through the central ¾ of the periodic cube."
                 f"   Whole-volume relative magnetic L₁ error = {measure['relative_l1']:.4f}.",
                 fontsize=10, color="#33495a")
        fig.savefig(output, dpi=165, facecolor="white")
    finally:
        plt.close(fig)
    return dict(native=measure, image_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                source_artifact_sha256=hashlib.sha256((directory/"observations.npz").read_bytes()).hexdigest(),
                section_cube=[.125, .875], displayed_components=["Bz", "reference_Bz", "norm(B-reference)"],
                native_centroid_owners_checked=measure["n"]**3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory with original F01 service, terminal and output files")
    parser.add_argument("output", type=Path)
    parser.add_argument("--transport", choices=tuple(p for p in PROFILES if p is not None))
    args = parser.parse_args()
    print(json.dumps(plot(args.directory, args.output, args.transport), indent=2, allow_nan=False))
