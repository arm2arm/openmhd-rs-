"""Shared parts of the full HD films: every picture is exactly 1920 × 1080 (16:9)."""
import multiprocessing as mp
import os
import subprocess
import tempfile

W, H = 1920, 1080


def place(figure, x, y, wide, tall, **more):
    """Axes given in pixels from the lower left corner."""
    return figure.add_axes([x / W, y / H, wide / W, tall / H], **more)


def write(figure, x, y, text, size, **more):
    return figure.text(x / W, y / H, text, fontsize=size, **more)


def film(out, picture, frames, rate, first=1, last=1, crf=20, workers=None):
    """picture(k, name) saves frame k as PNG. The first and last pictures stay for that many seconds."""
    with tempfile.TemporaryDirectory(dir=os.environ.get("FILM_TMP")) as work:
        jobs = [(k, f"{work}/{i:05d}.png") for i, k in enumerate(frames)]
        with mp.get_context("fork").Pool(workers or int(os.environ.get("SLURM_CPUS_PER_TASK", 8))) as pool:
            pool.starmap(picture, jobs, chunksize=1)
        encode(out, f"{work}/%05d.png", rate, first, last, crf)


def encode(out, pictures, rate, first=1, last=1, crf=20):
    hold = f"tpad=start_mode=clone:start_duration={first}:stop_mode=clone:stop_duration={last},fps=30,setsar=1"
    subprocess.run([os.environ.get("FFMPEG", "ffmpeg"), "-v", "error", "-y", "-framerate", str(rate), "-i", pictures, "-vf", hold, "-c:v",
                    "libx264", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], check=True)
    size = subprocess.run([os.environ.get("FFMPEG", "ffmpeg").replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries", "stream=width,height",
                           "-of", "csv=p=0", out], check=True, capture_output=True, text=True).stdout.strip()
    if size != f"{W},{H}":
        raise ValueError(f"{out}: {size}")
    print(out, size, flush=True)
