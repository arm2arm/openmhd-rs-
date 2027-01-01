"""Render the fine-grid density outputs. Usage: python3 render.py"""
from pathlib import Path
import subprocess
import sys

from matplotlib import colormaps, font_manager
import numpy as np
from PIL import Image, ImageDraw, ImageFont

RESULTS = Path("results")
FINE = RESULTS / "b2160"
PALETTE = colormaps["inferno"]
LO, HI = 0.8, 2.4
FONT = ImageFont.truetype(font_manager.findfont("DejaVu Sans"), 26)
NUM = ImageFont.truetype(font_manager.findfont("DejaVu Sans Mono"), 26)


def frame(i, directory=FINE):
    density = np.fromfile(directory / f"rho{i:04}.bin", "<f4").reshape(1080, 1920)
    if not np.isfinite(density).all() or density.min() <= 0:
        raise ValueError(f"invalid density at {i}")
    image = Image.fromarray(PALETTE((density[::-1] - LO) / (HI - LO), bytes=True)).convert("RGB")
    return labels(image, i)


def labels(image, i):
    draw = ImageDraw.Draw(image, "RGBA")
    # Keep labels on the same display scale throughout the movie.
    draw.rounded_rectangle((56, 966, 455, 1026), radius=13, fill=(9, 6, 24, 180))
    draw.text((78, 995), "Density", font=FONT, anchor="lm", fill="white")
    draw.text((201, 995), f"{LO:.1f}", font=NUM, anchor="lm", fill="white")
    bar = PALETTE(np.linspace(0, 1, 120), bytes=True)[None, :, :3]
    image.paste(Image.fromarray(np.repeat(bar, 16, axis=0)), (258, 988))
    draw.text((390, 995), f"{HI:.1f}", font=NUM, anchor="lm", fill="white")
    draw.rounded_rectangle((1679, 966, 1864, 1026), radius=13, fill=(9, 6, 24, 180))
    draw.text((1771, 995), f"t = {i/675:.3f}", font=NUM, anchor="mm", fill="white")
    return image


def smooth(x):
    x = min(1, max(0, x))
    return x*x*(3-2*x)


def moving(i):
    # Centre the detail on the lower curl of the second 2.
    phase = smooth((i-168)/86)*smooth((433-i)/86)
    zoom = 8**phase
    alpha = 0.53*smooth((zoom-3)/4)
    center = (8/9+(1.18-8/9)*phase, 0.5+(0.338-0.5)*phase)
    path = RESULTS / "adapt" / f"cells{i:04}.bin"
    n = path.stat().st_size//32
    data = subprocess.check_output([RESULTS/"paint", path, RESULTS/"inferno.rgb",
                                    *map(str, (*center, zoom, alpha))])
    image = labels(Image.frombytes("RGB", (1920, 1080), data), i)
    draw = ImageDraw.Draw(image, "RGBA")
    draw.rounded_rectangle((56, 54, 467, 114), radius=13, fill=(9, 6, 24, 180))
    draw.text((76, 83), f"{n:,} cells   ×{zoom:.1f}", font=NUM, anchor="lm", fill="white")
    return image


def movie(mesh=False):
    stem = "2027-voronoi" if mesh else "2027"
    if mesh:
        PALETTE(np.arange(256), bytes=True)[:, :3].tofile(RESULTS / "inferno.rgb")
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", "1920x1080",
        "-framerate", "30", "-i", "-", "-an", "-vf", "scale=out_color_matrix=bt709",
        "-c:v", "libx264", "-threads", "6", "-preset", "medium", "-crf", "18" if mesh else "15",
        "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
        "-color_trc", "bt709", "-movflags", "+faststart", str(RESULTS / f"{stem}.mp4"),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for i in range(541):
            image = moving(i) if mesh else frame(i)
            if i == (168 if mesh else 210):
                image.save(RESULTS / f"{stem}.png")
            data = image.tobytes()
            for _ in range(30 if i == 0 else 1):
                encoder.stdin.write(data)
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("H.264 encoding failed")


if __name__ == "__main__":
    movie("--mesh" in sys.argv)
