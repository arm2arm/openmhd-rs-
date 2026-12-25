"""Two gas disks in dark matter halos, benchmarks/galaxy/isolated-merger, on a 16:9 picture.

    disk_pair.py PRIMARY CONTINUATION OUT.mp4 [FRAME PICTURE.png]
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "benchmarks/galaxy/isolated-merger"))
import numpy as np
import render as m
from common import H, W, film
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree

m.SIDE, m.XS, m.Y = 600, (40, 660, 1280), 220


def picture(k, out):
    a, b, area, _ = m.frame(FILES[k])
    centres = a[15:27].reshape(4, 3)[:, :2]
    middle, tree = centres[:2].mean(0), cKDTree(b[:20000, :2])
    index = np.clip(np.searchsorted(m.LOGS, np.log10(5.0 / area)), 0, len(m.LUT) - 1)
    colour = np.vstack((m.LUT[index], np.array([7, 18, 31], dtype="u1")))
    im = Image.new("RGB", (W, H), m.NAVY)
    d = ImageDraw.Draw(im)
    m.label(d, (40, 36), "Two gas disks in dark matter halos", 46, bold=True)
    m.label(d, (W - 40, 36), f"{a[0] / 1000:.2f} billion years", 46, m.CYAN, True, "ra")
    m.label(d, (40, 112), "20,000 gas cells and 20,000 halo particles. The gas keeps its temperature and stays in one plane.", 24, m.MUTED)
    m.label(d, (W - 40, 112), f"distance {a[1]:.1f} kpc", 24, m.MUTED, anchor="ra")
    panels = (("Dark matter", WIDE[k], m.particles(b[20000:, :2], centres[2:].mean(0), WIDE[k])),
              ("Gas", NEAR[k], m.cells(tree, colour, middle, NEAR[k], False)),
              ("Mesh around the first disk's centre", 14.0, m.cells(tree, colour, centres[0], 14.0, True)))
    for x, (title, width, image) in zip(m.XS, panels):
        m.label(d, (x, m.Y - 40), title, 28, bold=True)
        im.paste(image, (x, m.Y))
        d.rectangle((x, m.Y, x + m.SIDE - 1, m.Y + m.SIDE - 1), outline="#435970")
        m.scale(d, x, width)
        m.label(d, (x, m.Y + m.SIDE + 10), f"{width:,.0f} kpc wide", 22, m.MUTED)
    x, y = (centres[0] - middle) * m.SIDE / NEAR[k]
    x, y, r = x + m.XS[1] + m.SIDE / 2, m.Y + m.SIDE / 2 - y, m.SIDE * 7 / NEAR[k]
    d.rectangle((x - r, y - r, x + r, y + r), outline="#fff5cf", width=2)
    m.label(d, (40, 930), "Gas (suns per pc²)", 25)
    im.paste(Image.fromarray(m.LUT[None, :, :]).resize((840, 24)), (300, 934))
    for q in range(6):
        x = round(300 + 840 * (q - m.LOGS[0]) / (m.LOGS[-1] - m.LOGS[0]))
        m.label(d, (min(x, 1130), 970), f"{10 ** q:,}" + ("+" if q == 5 else ""), 21, m.MUTED, anchor="ma")
    m.label(d, (m.XS[2], 930), "The white square marks the right view.", 25)
    m.label(d, (m.XS[2], 968), "The zoom follows the two disks.", 22, m.MUTED)
    im.save(out)


if __name__ == "__main__":
    first, more = (sorted(Path(folder).glob("frame-*.bin")) for folder in sys.argv[1:3])
    if first[-1].read_bytes() != more[0].read_bytes():
        raise ValueError("the two parts do not join")
    FILES = first + more[1:]
    head = np.array([np.fromfile(f, "<f8", count=3, offset=16) for f in FILES])
    WIDE = gaussian_filter1d(head[:, 2], 2) + 460
    NEAR = np.maximum(gaussian_filter1d(head[:, 1], 2) + 70, head[:, 1] + 54)
    if len(sys.argv) > 4:
        picture(int(sys.argv[4]), sys.argv[5])
    else:
        film(sys.argv[3], picture, range(len(FILES)), 16, 1, 2, 23)
