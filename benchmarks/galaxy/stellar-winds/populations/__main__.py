"""Reduce the two archived 500 Myr snapshots. Run from stellar-winds/."""
from argparse import ArgumentParser
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import platform
from types import SimpleNamespace

import numpy as np
import scipy

import dust
import light
from movie_columns import velocities
from starlight import project
from . import Config, Library
from .catalogue import SOLAR

HERE = Path(__file__).resolve().parent
CASES = ("kinetic", "thermal")
STAGES = ("stellar", "intrinsic", "cloud")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(root, case, hashes):
    cache = root/"dust-film"/"cache"/case
    path = root/case/"frames"/"restart.bin"
    record = json.loads((HERE.parent/"evidence.json").read_text())["cases"][case]
    paths = [cache/"0000.npz", cache/"0100.npz", path]
    for p in paths:
        hashes[str(p.relative_to(root))] = digest(p)
    if hashes[str(path.relative_to(root))] != record["restart_sha256"]:
        raise ValueError(f"{case} final restart changed")
    with np.load(paths[0]) as a, np.load(paths[1]) as b:
        initial, frame = dict(a), dict(b)
    if initial["t"] != 0 or frame["t"] != .5:
        raise ValueError("unmatched epochs")
    keys = ("t", "tag", "x", "mass", "z", "born")
    for key, value in zip(keys, light.catalogue(path)):
        np.testing.assert_array_equal(frame[key], value)
    np.testing.assert_array_equal(frame["ids"], velocities(path)[0])
    rows = (HERE.parent/"movie_rows"/f"{case}.jsonl").read_text().splitlines()
    for data, line in ((initial, rows[0]), (frame, rows[-1])):
        expected = json.loads(line)
        np.testing.assert_array_equal(data["sigma"].max(axis=1), expected["max_column"])
        if data["sigma"].shape != (2, expected["stars"]) or np.any(data["sigma"] < 0):
            raise ValueError("invalid cache")
    return initial, frame


def describe(s):
    result = {}
    for tag, name in enumerate(("disc", "bulge", "new"), start=1):
        ok = s.tag == tag
        entry = dict(count=int(ok.sum()), mass_msun=s.mass[ok].sum(),
                     age_gyr=np.percentile(s.age_gyr[ok], [16, 50, 84]).tolist(),
                     z=np.percentile(s.z[ok], [16, 50, 84]).tolist(),
                     below_old_grid=int(np.sum(s.z[ok] < light.Z_GRID[0])))
        if tag != 3:
            rings = [0, 3, 7, 11, 15, np.inf] if tag == 1 else [0, 1, 2, 3.5, np.inf]
            entry["rings"] = []
            for a, b in zip(rings, rings[1:]):
                select = ok & (s.r0 >= a) & (s.r0 < b)
                entry["rings"].append(dict(inner_kpc=a, n=int(select.sum()),
                    median_age_gyr=float(np.median(s.age_gyr[select])),
                    median_dex=float(np.median(np.log10(s.z[select]/SOLAR)))))
        result[name] = entry
    return result


def sources(lib, initial, frame, config, dest, case):
    s = lib.sources(initial, frame, config)
    flux = {stage: s.bands(stage) for stage in STAGES}
    path = dest/"sources"/f"{case}.npz"
    np.savez_compressed(path, ids=s.ids, tag=s.tag, t=s.t, x=s.x, mass=s.mass, born=s.born,
                        age_gyr=s.age_gyr, z=s.z, bands=light.BANDS, q=s.q, q_gas=s.q_gas,
                        **flux)
    old = ~s.young & ~s.embedded
    np.testing.assert_array_equal(flux["intrinsic"][old], flux["cloud"][old])
    # Isolate the interpolation change from the change to the imposed profiles.
    fixed = lib.sources(initial, frame, replace(config, profiles=False))
    result = dict(components=describe(s), unbounded_tail_counts=s.tails,
                  age_floored=int(s.floor.sum()), young=int(s.young.sum()),
                  embedded=int(s.embedded.sum()), budget=s.budget(),
                  luminosity={k: v.sum(axis=0).tolist() for k, v in flux.items()},
                  fixed_age_z_stellar=fixed.bands("stellar").sum(axis=0).tolist(),
                  sha256=digest(path), views={})
    print(case, result["luminosity"], flush=True)
    return s, flux, result


def totals(image):
    if not np.all(np.isfinite(image) & (image >= 0)):
        raise ValueError("invalid linear image")
    return image.sum(axis=(0, 1), dtype=np.float64) * (30/2400)**2


def render(root, dest, case, s, flux, result, frame, opacity, legacy, attenuate, hashes):
    legacy_sed = legacy(np.where(s.tag == 3, s.t-s.born, s.t+np.where(s.tag == 2, 10., 5.)),
                        frame["z"], s.mass)
    legacy_frame = SimpleNamespace(tag=s.tag, born=s.born, z=frame["z"])
    result["legacy_stellar"] = legacy_sed.sum(axis=0).tolist()
    for axis, view, eye, height in dust.VIEWS:
        stem = f"{case}-{view}.npz"
        column = frame["sigma"][axis-1]
        legacy_direct = legacy_sed * attenuate(legacy_frame, s.t, column*dust.SURFACE_CGS*opacity(.55))
        after = s.direct(column, opacity)
        if np.any(after > flux["cloud"]*(1+1e-12)):
            raise ValueError("direct light exceeds the incident light")
        output = {}
        for stage, emission in [*flux.items(), ("direct", after)]:
            raw = project(s.x, emission, 2400, height, 30, axis)
            total = totals(raw)
            path = dest/stage/stem
            np.savez_compressed(path, lnu_per_kpc2=raw, bands=light.BANDS, kpc_per_pixel=30/2400,
                                time_gyr=s.t, dust=stage in ("cloud", "direct"),
                                observer=eye, stage=stage)
            output[stage] = dict(lnu=total.tolist(), sha256=digest(path))
            if stage in ("stellar", "direct"):
                folder, control = ("hst", legacy_sed) if stage == "stellar" else ("dust", legacy_direct)
                old = root/folder/stem
                hashes[str(old.relative_to(root))] = digest(old)
                with np.load(old) as f:
                    np.testing.assert_array_equal(f["bands"], light.BANDS)
                    if f["time_gyr"] != s.t or f["kpc_per_pixel"] != 30/2400:
                        raise ValueError("legacy image geometry changed")
                    reference = f["lnu_per_kpc2"]
                # This also checks the cached ray order, projection and smoothing.
                np.testing.assert_array_equal(project(s.x, control, 2400, height, 30, axis), reference)
                before = totals(reference)
                output[stage].update(legacy_lnu=before.tolist(), ratio=(total/before).tolist(),
                                     relative_l1=(totals(abs(raw-reference))/before).tolist())
        result["views"][view] = output
        print(case, view, output["direct"]["ratio"], flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("wind", type=Path, help="read-only archived wind data")
    parser.add_argument("destination", type=Path, help="new directory")
    parser.add_argument("--config", type=Path, help="JSON overrides of Config fields")
    args = parser.parse_args()
    root, dest = args.wind, args.destination
    config = Config(**json.loads(args.config.read_text())) if args.config else Config()
    lib = Library(root/"photometry")
    opacity = dust.extinction(root/"dust"/"inputs"/"mw31.dat")
    dest.mkdir(parents=True, exist_ok=False)
    for name in (*STAGES, "direct", "sources"):
        (dest/name).mkdir()
    hashes = {"photometry/bc03.tar.gz": light.BC03, "photometry/UVIS.zip": light.UVIS,
              "dust/inputs/mw31.dat": dust.DRAINE}
    report = dict(config=asdict(config), bands=light.BANDS, inputs=hashes, cases={},
                  python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                  machine=platform.machine())
    pending = {}
    for case in CASES:
        initial, frame = read(root, case, hashes)
        if pending:
            for field in ("ids", "x", "mass", "born", "tag", "z"):
                np.testing.assert_array_equal(first[field], initial[field])
        else:
            first = initial
        s, flux, result = sources(lib, initial, frame, config, dest, case)
        report["cases"][case] = result
        pending[case] = (s, flux, result, frame)
    legacy = light.model(root/"photometry")
    attenuate, _ = dust.transmission(root/"photometry", opacity)
    for case, (s, flux, result, frame) in pending.items():
        render(root, dest, case, s, flux, result, frame, opacity, legacy, attenuate, hashes)
    (dest/"measurements.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    main()
