"""Analytic F01 transport on the periodic unit cube, in ideal-MHD code units."""

import json
import math
import sys
from fractions import Fraction as F

if __package__:
    from ..alfven.fourier_cell import cell_average, cross, dot, minus, outward, tau_interval
else:  # Same files staged flat in a single REANA workflow.
    from fourier_cell import cell_average, cross, dot, minus, outward, tau_interval


FLOW = (F(1), F(1, 2), F(-1, 4))
MEANS = {"zero": (F(0),) * 3, "imposed": tuple(map(F, (0.3, -0.2, 0.4)))}


def vector(values):
    result = tuple(F(x) for x in values)
    if len(result) != 3:
        raise ValueError("expected three coordinates")
    return result


def gauge(time, mean, frame):
    """Reduced uniform potential and separately stored boost contribution K."""
    t = F(time)
    if not 0 <= t <= 1:
        raise ValueError("F01 time must be between 0 and 1")
    mean, frame = vector(mean), vector(frame)
    return (tuple(t * x for x in cross(minus(FLOW, frame), mean)),
            tuple(t * x for x in cross(frame, mean)))


def point(position, time, mean, frame=FLOW):
    """Centroid target A and diagnostic point curl; B also has a volume target."""
    x, mean = vector(position), vector(mean)
    shift, uniform = gauge(time, mean, frame)
    angles = [math.tau * float((p - F(time) * v) % 1) for p, v in zip(x, FLOW)]
    s, c = tuple(map(math.sin, angles)), tuple(map(math.cos, angles))
    potential, magnetic = [], []
    for i in range(3):
        j, k = (i + 1) % 3, (i + 2) % 3
        potential.append(s[j] * s[k] + float(shift[i]))
        magnetic.append(float(mean[i]) + math.tau * s[i] * (c[j] - c[k]))
    return {"reduced_a": potential, "b": magnetic, "uniform_k": list(map(float, uniform))}


def centroid(vertices, faces, expected_volume):
    """First moment of the validated outward face fan in its original chart."""
    center = tuple(sum(v[i] for v in vertices) / len(vertices) for i in range(3))
    first = [F(0)] * 3
    volume = F(0)
    for face in faces:
        a = vertices[face[0]]
        for j in range(1, len(face) - 1):
            b, c = vertices[face[j]], vertices[face[j + 1]]
            dv = dot(cross(minus(b, a), minus(c, a)), minus(a, center)) / 6
            for i in range(3):
                first[i] += dv * (center[i] + a[i] + b[i] + c[i]) / 4
            volume += dv
    if volume != expected_volume or volume <= 0:
        raise ValueError("cell volume disagrees with its Fourier integral")
    return tuple(m / volume for m in first)


def bounds_sum(a, b):
    return a[0] + b[0], a[1] + b[1]


def bounds_diff(a, b):
    return a[0] - b[1], a[1] - b[0]


def volume_target(vertices, faces, time, mean, frame=FLOW):
    """Enclose all components of the stored cell-average B and reduced A.

    For each cyclic (i,j), the two modes e_i ± e_j supply sin(i)cos(j),
    sin(j)cos(i), and sin(i)sin(j). All interval sums precede rounding.
    """
    vertices = tuple(map(vector, vertices))
    faces = tuple(tuple(f) for f in faces)
    t, mean, frame = F(time), vector(mean), vector(frame)
    shift, uniform = gauge(t, mean, frame)
    b = [(v, v) for v in mean]
    a = [(v, v) for v in shift]
    tau_half = tuple(v / 2 for v in tau_interval())
    volume = None
    for i, j, k in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):
        modes = []
        for sign in (1, -1):
            wave = [0, 0, 0]
            wave[i], wave[j] = 1, sign
            m = cell_average(vertices, faces, wave, -t * dot(wave, FLOW))
            if volume is not None and m.volume != volume:
                raise ValueError("inconsistent geometry across Fourier modes")
            volume = m.volume
            modes.append(m)
        plus, minus_mode = modes
        for component, bounds, op in (
            (i, bounds_sum(plus.sine, minus_mode.sine), bounds_sum),
            (j, bounds_diff(plus.sine, minus_mode.sine), bounds_diff),
        ):
            corners = [v * half for v in bounds for half in tau_half]
            b[component] = op(b[component], (min(corners), max(corners)))
        cosine_difference = bounds_diff(minus_mode.cosine, plus.cosine)
        a[k] = bounds_sum(a[k], tuple(z / 2 for z in cosine_difference))
    center = centroid(vertices, faces, volume)

    def encoded_bounds(rows):
        return [[str(outward(lo, False)), str(outward(hi, True))] for lo, hi in rows]

    return {"volume": str(volume), "centroid": list(map(str, center)),
            "centroid_point": point(center, t, mean, frame),
            "cell_average_b": encoded_bounds(b), "cell_average_reduced_a": encoded_bounds(a),
            "uniform_k": list(map(str, uniform))}


def reference(snapshot):
    """Consume exact unwrapped polyhedra from one endpoint, keyed by persistent ID."""
    if snapshot["schema"] != "openmhd-f01-cells-v1":
        raise ValueError("unknown F01 input schema")
    time, mean = F(snapshot["time"]), MEANS[snapshot["mean"]]
    frame = vector(snapshot.get("frame", FLOW))
    gauge(time, mean, frame)
    ids, rows = set(), []
    for cell in snapshot["cells"]:
        key = cell["id"]
        if not isinstance(key, str) or not key or key in ids:
            raise ValueError("expected distinct nonempty persistent IDs")
        ids.add(key)
        rows.append({"id": key, **volume_target(cell["vertices"], cell["outward_faces"],
                                                time, mean, frame)})
    if not rows:
        raise ValueError("empty endpoint")
    return {"schema": "openmhd-f01-volume-reference-v1", "time": str(time),
            "velocity": list(map(str, FLOW)), "spatial_frame_velocity": list(map(str, frame)),
            "mean_b": list(map(str, mean)), "cells": rows}


if __name__ == "__main__":
    json.dump(reference(json.load(sys.stdin)), sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")
