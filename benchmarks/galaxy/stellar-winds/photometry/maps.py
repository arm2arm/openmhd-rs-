"""Reduce the existing linear UVIS2 images in their native rectangular apertures."""
import argparse
import json
from pathlib import Path

import numpy as np

from common import WIND, light, provenance, write_json


def measure(intrinsic, direct, dest):
    files = {"dust.json": WIND / "dust.json"}
    record = json.loads(files["dust.json"].read_text())
    output = {}
    for case in ("kinetic", "thermal"):
        for view, height in (("face", 2400), ("edge", 800)):
            name = f"{case}-{view}"
            measurements = {}
            totals = []
            for folder, stage in ((intrinsic, "intrinsic"), (direct, "direct")):
                path = folder / (name + ".npz")
                files[f"{stage}/{path.name}"] = path
                with np.load(path) as a:
                    np.testing.assert_array_equal(a["bands"], light.BANDS)
                    if bool(a.get("dust", False)) != (stage == "direct"):
                        raise ValueError(f"{name} inconsistent dust flag")
                    scale = float(a["kpc_per_pixel"])
                    data = a["lnu_per_kpc2"]
                    if (scale != 30/2400 or abs(float(a["time_gyr"]) - .5) > 1e-12
                            or data.shape != (height, 2400, 3) or not np.isfinite(data).all()
                            or np.min(data) < 0):
                        raise ValueError(f"invalid {name} map")
                    total = data.sum(axis=(0, 1), dtype=float) * scale**2
                totals.append(total)
                absolute = -2.5 * np.log10(total * 3.828e33 / (4*np.pi*(3.085677581491367e19)**2)) - 48.60
                measurements[stage] = dict(Lnu_solar_Hz=total.tolist(), AB_10pc=absolute.tolist(),
                                           colours_mag=np.diff(absolute)[::-1].tolist())
            loss = -2.5 * np.log10(totals[1]/totals[0])
            published = record["cases"][case]["views"][view]["attenuation_mag"]
            measurements["attenuation_mag"] = loss.tolist()
            measurements["max_abs_delta_vs_dust_json"] = float(max(abs(loss-published)))
            output[name] = measurements
    report = provenance(files, ["maps.py"])
    report.update(bands=list(light.BANDS), colours=["F336W-F438W", "F438W-F555W"], maps=output)
    dest.mkdir(parents=True, exist_ok=True)
    write_json(dest / "maps.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("intrinsic", "direct", "dest"):
        parser.add_argument(arg, type=Path)
    measure(**vars(parser.parse_args()))
