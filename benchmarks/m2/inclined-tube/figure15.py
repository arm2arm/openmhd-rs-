#!/usr/bin/env python3
"""Read selected points from the printed Figure 15 curves, arXiv v1 page 27.

The inputs are the vector paths in the published PDF. No native simulation
arrays, error bars or extrapolated values are inferred from the drawings.
"""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path


PAPER = 'https://arxiv.org/pdf/2609.35989v1'
PDF_SHA = '6e12da18a86c57536fc26f2baf86d15d6db2e378e040a59bc9b82870b2dfcb84'
TIMES = (1/16, 1/4, 1/2, 3/4, 1.)


def digitize(paths, curve, bottom, tick_a, tick_b, a, b, *, side=16, logarithmic=False):
    """Use the two major tick positions, the bottom axis and the stroke width."""
    axis = paths[bottom]['rect']
    y0, y1 = [paths[k]['rect'].y0 for k in (tick_a, tick_b)]
    drawing = paths[curve]
    pattern = {16: '[ .6899085 1.7247712 ] 0',
               32: '[ 3.4495424 1.7247712 .8623886 1.7247712 ] 0',
               64: '[ 3.4495424 3.4495424 ] 0', 128: '[] 0'}[side]
    key = paths[curve + 1]
    if (drawing['color'] != (0., 0., 1.) or drawing['dashes'] != pattern
            or any(drawing[k] != key[k] for k in ('color', 'width', 'dashes'))
            or len(key['items']) != 1):
        raise ValueError(f'unexpected N = {side} curve or legend')
    segments = drawing['items']
    if not all(t == 'l' and r.x > l.x for t, l, r in segments):
        raise ValueError('expected left-to-right segments')
    if not all(l[2] == r[1] for l, r in zip(segments, segments[1:])):
        raise ValueError('broken path')
    pad = drawing['width'] / 2

    def ordinate(y):
        linear = a + (y-y0)*(b-a)/(y1-y0)
        return 10**linear if logarithmic else linear

    def x_at(t):
        return axis.x0 + t*axis.width

    def center(x):
        for _, u, v in segments:
            if u.x <= x <= v.x:
                return u.y + (v.y-u.y)*(x-u.x)/(v.x-u.x)
        raise ValueError('outside visible path')

    start, end = segments[0][1].x, segments[-1][2].x
    rows = []
    for t in TIMES:
        x = x_at(t)
        if not start <= x <= end:
            continue
        left, right = max(start, x-pad), min(end, x+pad)
        # Horizontal and vertical half-stroke offsets, clipped at visible ends.
        ys = [center(left), center(right)] + [q.y for _, _, q in segments if left < q.x < right]
        rows.append(dict(time=t, estimate=ordinate(center(x)),
                         reading_range=sorted([ordinate(min(ys)-pad), ordinate(max(ys)+pad)])))
    result = dict(stroke_width_pt=drawing['width'], readings=rows)
    if end < axis.x1:
        if not math.isclose(segments[-1][2].y, axis.y1, abs_tol=0.01):
            raise ValueError('unexpected clipped endpoint')
        result['clip_at_lower_boundary'] = dict(time=(end-axis.x0)/axis.width,
                                                value=ordinate(axis.y1))
    return result


def read(path, side=16):
    import pymupdf
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != PDF_SHA:
        raise ValueError('expected the reviewed v1 PDF')
    with pymupdf.open(stream=raw, filetype='pdf') as pdf:
        page = pdf[26]
        paths = page.get_drawings()
        if 'Figure 15.' not in page.get_text():
            raise ValueError('unexpected page')
        # Tick marks at 1.0 and 0.85 on the left, 10^-2 and 10^-3 on the right.
        # Each fixed-mesh path is followed by its legend sample.
        left, right = {16: (82, 177), 32: (84, 179), 64: (86, 181), 128: (88, 183)}[side]
        energy = digitize(paths, left, 0, 48, 45, 1., 0.85, side=side)
        leakage = digitize(paths, right, 95, 141, 140, -2., -3., side=side, logarithmic=True)
    return dict(source=PAPER, pdf_sha256=PDF_SHA, page=27, figure=15, side=side, mesh='fixed',
                energy_over_initial=energy, mean_abs_axial_over_initial_rms=leakage)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paper', type=Path)
    parser.add_argument('--side', type=int, choices=(16, 32, 64, 128), default=16)
    args = parser.parse_args()
    print(json.dumps(read(args.paper, args.side), indent=2, allow_nan=False))
