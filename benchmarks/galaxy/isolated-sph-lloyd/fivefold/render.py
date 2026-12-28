"""Make a synchronized film of the audited SPH and moving Voronoi histories."""
import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import movie as disk

SIZE = (3840, 2160)
PANEL = disk.PANEL = 1760
LEFT, RIGHT = 96, 1984
ACCENTS = ("#66cfce", "#8dacff", "#d4a0ed", "#ffd598")
STILLS = {0, 1, 48, 96, 144, 192}


def read_clocks(path, count):
    data = np.genfromtxt(path, delimiter=",", names=True)
    assert np.array_equal(data["window"], np.arange(1, count * 4 + 1))
    populations = np.stack([data[f"level{i}"] for i in range(7)], axis=1)
    assert np.all(populations.sum(axis=1) == 32000) and (populations >= 0).all()
    # Show the opening choice at t=0. Later, use the window just completed.
    return populations[np.maximum(0, np.arange(count + 1) * 4 - 1)] / 32000


def render(frame, clocks, levels):
    t, particles, cells, edges = frame
    assert len(particles) == len(cells) == 32000
    image = Image.new("RGB", SIZE, disk.BG)
    draw = ImageDraw.Draw(image)

    def label(x, y, msg, size, color=disk.FG, bold=False, anchor="lm"):
        f = disk.font(size, bold)
        draw.text((x, y), msg, font=f, anchor=anchor, fill=color)
        return draw.textlength(msg, f)

    for x, name, subtitle, panel, bins in (
        (LEFT, "SPH", "32,000 gas particles", disk.sph_image(particles), clocks[0]),
        (RIGHT, "Moving Voronoi", "32,000 cells  ·  Predictive Lloyd",
         disk.mesh_image(cells, edges), clocks[1]),
    ):
        image.paste(panel, (x, 126))
        # Keep the right title clear of the shared timestamp.
        start = x + (0 if x == LEFT else 218)
        width = label(start, 70, name, 64, bold=True)
        label(start + width + 40, 74, subtitle, 46, disk.MUTED)
        draw.line((x+28, 1830, x+28+5*PANEL/disk.WIDTH, 1830), fill=disk.FG, width=6)
        label(x+28, 1786, "5 kpc", 40)
        # Aligned bars show the fraction of all owners at each local step.
        offset = x
        label(x, 1952, "Steps" if levels == 4 else "Local steps", 41, bold=True)
        for k in range(levels):
            fraction = bins[k]
            end = x + round(PANEL * bins[:k+1].sum())
            if end > offset:
                draw.rectangle((offset, 1890, end-1, 1906), fill=ACCENTS[k])
            offset = end
            start_key = 172 if levels == 4 else 315
            pos = x + start_key + k*(PANEL-start_key)/levels
            step = f"{375 / 2**k:g} kyr"
            label(pos, 1952, step, 40, ACCENTS[k], bold=True)
            share = "<0.1%" if 0 < fraction < 0.0005 else f"{fraction:.1%}"
            label(pos + (230 if levels == 3 else 242), 1952, share, 40)

    draw.line((1920, 142, 1920, 1970), fill="#27304a", width=2)
    label(1920, 70, f"{t:.1f} Myr", 62, "#ffda98", True, "mm")
    draw.line((LEFT, 2012, RIGHT+PANEL, 2012), fill="#27304a", width=2)
    label(LEFT, 2082, "Isolated gas disk", 49, bold=True)
    label(728, 2084, "Surface density  (solar masses / pc²)", 43, disk.MUTED)
    values = np.geomspace(disk.LEVELS[0], disk.LEVELS[-1], 2060)
    x0 = RIGHT + PANEL - len(values) - 25
    image.paste(Image.fromarray(disk.colors(values[None, :])).resize((len(values), 24)), (x0, 2048))
    for tick in (0.1, 0.3, 1, 3, 10, 30, 54):
        xp = x0 + (len(values)-1)*np.log(tick/values[0])/np.log(values[-1]/values[0])
        draw.line((xp, 2072, xp, 2081), fill=disk.MUTED, width=2)
        label(xp, 2110, f"{tick:g}", 38, disk.MUTED, anchor="mm")
    return image


def encode(path):
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-video_size", "3840x2160", "-r", "12", "-i", "-"]
    for size, name, threads in (("3840:2160", "4k", 8), ("1920:1080", "1080p", 4)):
        cmd += ["-map", "0:v", "-an", "-vf", f"scale={size}:flags=lanczos:out_color_matrix=bt709",
                "-c:v", "libx264", "-threads", str(threads), "-preset", "fast", "-crf", "16",
                "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_trc", "bt709",
                "-color_primaries", "bt709", "-movflags", "+faststart",
                str(path/f"isolated-disk-{name}.mp4")]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("sph", "lloyd", "summary", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--short", action="store_true", help="use only the paired 3 Myr controls")
    parser.add_argument("--movie", action="store_true", help="also write the complete films")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    count = 2 if args.short else 192
    bins = np.stack([read_clocks(args.summary/f"{m}-clocks.csv", count)
                     for m in ("sph", "lloyd")], axis=1)
    levels = 4 if np.any(bins[:, :, 3:]) else 3
    if np.any(bins[:, :, levels:]):
        raise ValueError("More local steps than this experiment's legend can display")
    pipe = encode(args.output) if args.movie else None

    def save(i, task):
        im = task.result()
        if i in STILLS or i == count:
            im.save(args.output/f"disk-{i:03d}.png")
        if pipe:
            pipe.stdin.write(im.tobytes())
        if i % 12 == 0 or i == count:
            print(f"{i+1}/{count+1}   {i*1.5:g} Myr", flush=True)

    try:
        # Keep an ordered, bounded queue. No interpolation between exports.
        pending = deque()
        with ThreadPoolExecutor(3) as pool:
            for i, frame in enumerate(disk.paired(args.sph, args.lloyd)):
                if not pipe and i not in STILLS and i != count:
                    continue
                pending.append((i, pool.submit(render, frame, bins[i], levels)))
                if len(pending) >= 5:
                    save(*pending.popleft())
            while pending:
                save(*pending.popleft())
        assert i == count
    finally:
        if pipe:
            pipe.stdin.close()
            if pipe.wait():
                raise RuntimeError("Movie encoding failed")


if __name__ == "__main__":
    main()
