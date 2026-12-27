#!/usr/bin/env python3
"""Lay out the matched maps and encode a silent 0–500 Myr comparison."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw

from drawing import label, INK, SOFT, DIM, GOLD
from dust_movie import RUNS, VIEWS, WIDTHS

MATTE = "#080e18"
NAMES = ("With stellar winds", "Thermal feedback only")
SIZES = {"both": (2880, 2160), "face": (2880, 1640), "edge": (2016, 1640)}
FILTERS = (("F555W", "#ff8c70"), ("F438W", "#78dba5"), ("F336W", "#82baff"))


def header(draw, size, tick, kind, measured, fivefold):
    width, height = size
    margin = 48 if kind == "edge" else 72
    title = {"both": "Starlight through dust", "face": "Starlight through dust   /   Face-on",
             "edge": "Starlight through dust   /   Edge-on"}[kind]
    if fivefold:
        title += "   /   5× sample"
    label(draw, (margin, 31), title, 53, bold=True)
    label(draw, (width-margin, 31), f"{tick} Myr", 53, GOLD, True, "rt")
    start, stop = margin, width-margin
    draw.line((start, 114, stop, 114), fill="#293545", width=4)
    position = start+round((stop-start)*tick/500)
    draw.line((start, 114, position, 114), fill=GOLD, width=4)
    draw.ellipse((position-6, 108, position+6, 120), fill=GOLD)
    y = height-54
    label(draw, (margin, y), "Mock HST  /  WFC3", 29, SOFT, True)
    for k, (name, colour) in enumerate(FILTERS):
        x = margin+366+k*182
        draw.ellipse((x, y+1, x+22, y+23), fill=colour)
        label(draw, (x+34, y), name, 29, SOFT)
    text = "Snapshots every 5 Myr" if measured else "5 Myr snapshots with interpolated motion and dust"
    label(draw, (stop, y), text, 28, DIM, anchor="rt")


def annotate(draw, view, xy, size, lost, kind):
    x, y = xy
    width, height = size
    y0 = y+height-60
    length = round(width/6)
    if kind == "both":
        label(draw, (x+25, y+23), ("Face-on", "Edge-on")[view == "edge"],
              31, INK, True, shadow=True)
    label(draw, (x+28+length//2, y0-3), "5 kpc", 24, INK, anchor="mt", shadow=True)
    for colour, stroke in ((MATTE, 6), (INK, 3)):
        for end in (x+28, x+28+length):
            draw.line((end, y0+26, end, y0+38), fill=colour, width=stroke)
        draw.line((x+28, y0+32, x+28+length, y0+32), fill=colour, width=stroke)
    label(draw, (x+width-27, y0), f"V light lost   {lost:.0%}", 30, INK, True, "rt", True)


def frame(folder, tick, kind="both", measured=False):
    if not 0 <= tick <= 500 or measured and tick % 5:
        raise ValueError(f"invalid time {tick}")
    size = SIZES[kind]
    out = Image.new("RGB", size, MATTE)
    draw = ImageDraw.Draw(out)
    # The initial maps include both the old stellar disc and the bulge.
    initial = [folder / case / "0000.json" for case in RUNS]
    fivefold = False
    if all(path.exists() for path in initial):
        counts = {json.loads(path.read_text())["stars"] for path in initial}
        if counts not in ({105000}, {525000}):
            raise ValueError("unmatched initial stellar counts")
        fivefold = counts == {525000}
    header(draw, size, tick, kind, measured, fivefold)
    for j, case in enumerate(RUNS):
        path = folder/case
        record = json.loads((path/f"{tick:04d}.json").read_text())
        if (record["myr"] != tick or record["case"] != case or
                record["measured"] != (tick % 5 == 0)):
            raise ValueError("unmatched data for caption")
        stacked = kind == "edge"
        x = 48 if stacked else 72+j*1386
        y = 194+j*719 if stacked else 198
        label(draw, (x, y-56), NAMES[j], 37, INK, True)
        for view, native in zip(VIEWS, WIDTHS):
            if kind not in ("both", view):
                continue
            with Image.open(path/f"{view}-{tick:04d}.png") as image:
                if image.size != (native, native if view == "face" else native//3):
                    raise ValueError("unexpected projection size")
                if kind == "both" and view == "edge":
                    image = image.resize((1350, 450), Image.Resampling.LANCZOS)
                    y += 1374
                out.paste(image, (x, y))
                annotate(draw, view, (x, y), image.size, record[view]["v_lost"], kind)
    return out


def encode(folder, target, kind, measured, compact=False):
    width, height = SIZES[kind]
    # One Gyr would last 40 seconds. Every 5 Myr corresponds to 5 video
    # frames at 25 fps. Hold the two endpoints for orientation.
    rate = 5 if measured else 25
    down = "iw/2:ih/2:" if compact else ""
    scale = f"scale={down}out_color_matrix=bt709:out_range=tv:flags=lanczos+accurate_rnd+full_chroma_int"
    filters = f"fps=25,tpad=start_mode=clone:start=12:stop_mode=clone:stop={33 if measured else 37},{scale},format=yuv420p"
    tmp = target.with_suffix(".part.mp4")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{width}x{height}", "-framerate", str(rate), "-i", "-", "-an", "-vf", filters,
           "-filter_threads", "1", "-c:v", "libx264", "-threads", "4", "-preset", "fast",
           "-crf", "20" if compact else "16", "-g", "50",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "iec61966-2-1",
           "-movflags", "+faststart", "-metadata", "title=Starlight through dust | OpenMHD-RS", str(tmp)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        try:
            for tick in range(0, 501, 5 if measured else 1):
                writer.stdin.write(frame(folder, tick, kind, measured).tobytes())
                if tick % 50 == 0:
                    print(kind, tick, flush=True)
        finally:
            writer.stdin.close()
    if writer.returncode:
        raise RuntimeError(f"encoder failed with exit status {writer.returncode}")
    tmp.replace(target)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("maps", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--view", choices=SIZES, default="both")
    p.add_argument("--measured", action="store_true")
    p.add_argument("--compact", action="store_true")
    p.add_argument("--still", type=int)
    args = p.parse_args()
    if args.still is None:
        encode(args.maps, args.output, args.view, args.measured, args.compact)
    else:
        frame(args.maps, args.still, args.view, args.measured).save(args.output)
