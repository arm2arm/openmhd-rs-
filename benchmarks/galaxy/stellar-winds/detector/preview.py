#!/usr/bin/env python3
"""Make matched display plates and a compact record for the four archived cutouts."""
import json
from pathlib import Path
import sys

from astropy.io import fits
import numpy as np
from PIL import Image, ImageDraw, __version__ as pillow_version
import matplotlib

from response import BANDS, digest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drawing import INK, SOFT, NIGHT, label, ruler
from starlight import display
sys.path.pop(0)


def load_panel(folder, case, view, binning):
    record = json.loads((folder / "record.json").read_text())
    field, obs = record["field"], record["exposure"]
    if (record["case"] != case or record["view"] != view or record["time_gyr"] != .5
            or not record["dust"] or field["mpc"] != 75 or field["centre"] != [0, 0]
            or field["nx"] != 1728 or field["ny"] != (1728 if view == "face" else 384)
            or obs["seconds"] != 600 or obs["reads"] != 4):
        raise ValueError("this comparison needs the archived example settings")
    rgb = {"MODEL": [], "SCI": []}
    for b in BANDS:
        path = folder / (b + ".fits")
        if digest(path) != record["bands"][b]["sha256"]:
            raise ValueError(f"{path.name} differs from its manifest")
        with fits.open(path) as hdus:
            for name in rgb:
                h = hdus[name].header
                plane = hdus[name].data[::-1]
                height, width = plane.shape
                block = plane.reshape(height // binning, binning, width // binning, binning)
                # Average signed electron counts before any clipping or display transform.
                lnu = block.mean(axis=(1, 3)) / (h["EXPTIME"] * h["LNU2RATE"] * (h["PIXPC"]/1000)**2)
                rgb[name].append(lnu)
    panels = {k: display(np.maximum(0., np.stack(v, axis=2))) for k, v in rgb.items()}
    return panels, record


def plate(panels, name, pitch_pc):
    title = "Expected starlight" if name == "MODEL" else "Starlight with detector noise"
    image = Image.new("RGB", (1232, 965), NIGHT)
    draw = ImageDraw.Draw(image)
    label(draw, (32, 23), title, 34, INK, True)
    label(draw, (1200, 33), "MOCK  /  WFC3 UVIS2", 18, SOFT, True, "rt")
    label(draw, (33, 75), "Direct light through dust    ·    500 Myr    ·    75 Mpc    ·    4 × 600 s per filter    ·    3 × 3 pixel averages", 19, SOFT)
    for i, (case, model) in enumerate((("kinetic", "Kinetic + thermal"), ("thermal", "Thermal only"))):
        x = 32 + i * 592
        label(draw, (x, 118), model, 21, INK, True)
        image.paste(panels[case, "face"][name], (x, 154))
        image.paste(panels[case, "edge"][name], (x, 742))
        ruler(draw, x + 24, 708, round(5000 / pitch_pc / 3), "5 kpc")
    for x, text, colour in ((32, "R   F555W", "#ff947a"), (192, "G   F438W", "#74e5b3"),
                            (352, "B   F336W", "#83bfff")):
        label(draw, (x, 899), text, 19, colour, True)
    label(draw, (1200, 897), "Face-on above   /   Edge-on below", 18, SOFT, anchor="rt")
    label(draw, (1200, 927), "Central 25.13 kpc   ·   Common asinh stretch", 16, SOFT, anchor="rt")
    return image


def compare(root):
    panels, examples = {}, {}
    for case in ("kinetic", "thermal"):
        for view in ("face", "edge"):
            key = f"{case}-{view}"
            panels[case, view], record = load_panel(root / key, case, view, 3)
            examples[key] = record
    report = dict(preview_sha256=digest(Path(__file__)), pillow=pillow_version,
                  matplotlib=matplotlib.__version__, observations=examples, plates={})
    for name in ("MODEL", "SCI"):
        path = root / (name.lower() + ".png")
        plate(panels, name, record["pitch_pc"]).save(path)
        report["plates"][path.name] = digest(path)
    (root / "examples.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    compare(Path(sys.argv[1]))
