"""Generate the actual initial dense-gas fraction, row zero at y=0."""
import sys

import numpy as np
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath
from PIL import Image, ImageDraw


def mask(ny):
    assert ny % 9 == 0
    nx = ny // 9 * 16
    scale = max(1, 2160 // ny)
    width, height = nx * scale, ny * scale
    font = FontProperties(family="DejaVu Sans", weight="bold")
    path = TextPath((0, 0), "2027", size=1000, prop=font)
    box = path.get_extents()
    image = Image.new("L", (width, height))
    draw = ImageDraw.Draw(image)
    # The outer contours are clockwise, the hole in the zero counterclockwise.
    for poly in sorted(path.to_polygons(), key=lambda p: -np.ptp(p[:, 1])):
        x, y = poly.T
        area = x @ np.roll(y, -1) - y @ np.roll(x, -1)
        u = width * (0.068 + 0.864 * (x - box.x0) / box.width)
        v = height * (0.21 + 0.58 * (y - box.y0) / box.height)
        draw.polygon(list(zip(u, v)), fill=int(area < 0))
    data = np.asarray(image, dtype=float)
    # Exact periodic Gaussian multiplier. Sigma is in units of box height.
    for axis in (0, 1):
        n = data.shape[axis]
        k = np.fft.rfftfreq(n) * height
        filt = np.exp(-0.5 * (2 * np.pi * 0.0035 * k) ** 2)
        spectrum = np.fft.rfft(data, axis=axis)
        spectrum *= filt[:, None] if axis == 0 else filt
        data = np.fft.irfft(spectrum, n=n, axis=axis)
    return data.reshape(ny, scale, nx, scale).mean(axis=(1, 3)).clip(0, 1)


if __name__ == "__main__":
    mask(int(sys.argv[1])).astype("<f4").tofile(sys.argv[2])
