"""Read the two integer indices and ten stored quantities of each plane."""
from math import isfinite


def read_slice(stream, step, plane):
    row = next(stream, "").split()
    if len(row) != 13 or row[:3] != ["SLICE", str(step), str(plane)]:
        raise ValueError(f"expected slice {step} {plane}")
    data = list(map(float, row[3:]))
    if not all(map(isfinite, data)):
        raise ValueError("nonfinite slice")
    return data
