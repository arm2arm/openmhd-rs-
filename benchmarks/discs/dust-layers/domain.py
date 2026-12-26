"""Build the offline dust-box viewer with NumPy and two tΩ = 100 pictures.

python3 domain.py D/snap-0050.bin W/snap-0050.bin dust-domain.html
"""
import hashlib
import json
import re
from pathlib import Path
import struct
import sys

import numpy as np


DIGEST = {
    20: '30befad574ad006e9dd5fa281af78b97f84a0c7ead087d93fc9dfd856d042ae3',
    40: '1ea7818de0b44ef6a0535a95bd18da9e9c32bb20ef2cccefb44b05f3bf3fd0c5',
}


def project(a, b, weight, shape, periodic):
    """Deposit to four neighbouring pixel centres. Mirror the edges in z."""
    xy = np.column_stack((a, b)) * 5 - 0.5
    i, j = np.floor(xy).astype(int).T
    u, v = (xy - np.floor(xy)).T
    w, h = shape
    image = np.zeros((h, w))
    for dj, wy in enumerate([1 - v, v]):
        y = (j + dj) % h if periodic else np.clip(j + dj, 0, h - 1)
        for di, wx in enumerate([1 - u, u]):
            np.add.at(image, (y, (i + di) % w), weight * wx * wy)
    np.testing.assert_allclose(image.sum(), weight.sum(), rtol=1e-12)
    # Map 10^-3 to 10^1.5 times the projection mean to 256 levels.
    value = np.log10(np.maximum(image / image.mean(), 0.001))
    return np.rint(255 * np.clip((value + 3) / 4.5, 0, 1)).astype('u1')[::-1].tobytes().hex()


def picture(path, side):
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST[side]:
        raise ValueError(f'Expected the archived tΩ = 100 picture for width {side}')
    count, time = struct.unpack_from('<Qd', data)
    if time != 100 or len(data) != 16 + 40 * count:
        raise ValueError('Incorrect snapshot time or size')
    x, y, z, m, rho, _, _, _, _, dust = np.frombuffer(
        data, '<f4', offset=16).reshape(count, 10).astype(float).T
    weight = dust * (m / rho)
    if not (np.isfinite(weight).all() and weight.min() >= 0 and weight.sum() > 0):
        raise ValueError('Invalid dust masses')
    n = 5 * side
    # qΩt = 150 exactly. Opposite radial edges line up in both snapshots.
    top = project(x, y, weight, (n, n), True)
    edge = project(x, z, weight, (n, 30), False)
    x, y, z = x - side / 2, y - side / 2, z - 3
    pick = (abs(y) < 0.1) & (abs(x) < 1.6) & (abs(z) < 1.)
    points = np.column_stack((x[pick], z[pick])).round(5).tolist()
    return dict(width=side, count=count, top=top, edge=edge, points=points)


def main(d, w, output):
    runs = [picture(d, 20), picture(w, 40)]
    page = Path(__file__).with_name('domain.html').read_text(encoding='utf-8')
    page, count = re.subn(r'^const runs=.*;$', 'const runs=' + json.dumps(runs) + ';',
                          page, flags=re.MULTILINE)
    if count != 1:
        raise ValueError('Missing or duplicated snapshot data')
    Path(output).write_text(page, encoding='utf-8')


if __name__ == '__main__':
    main(*sys.argv[1:])
