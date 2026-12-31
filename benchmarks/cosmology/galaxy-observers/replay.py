"""Reproduce the registered archive measurements, without evolving a system."""
import gzip
import json
import re
from pathlib import Path

from observers import apertures, digest, positive, require

HERE = Path(__file__).resolve().parent
COSMO = HERE.parent
ROOT = COSMO.parents[1]
PARENT = COSMO / "parent-halo"
INPUTS = {}


def read(path):
    INPUTS[str(path.relative_to(ROOT))] = digest(path)
    return path.read_text()


def coupled():
    manifest = json.loads(read(COSMO / "k08/checks.json"))
    read(COSMO / "k08/README.md")
    evidence, epochs = [], []
    for suite in ("cosmic_stars", "cosmic_holes"):
        src = f"crates/galaxy-sim/tests/{suite}.rs"
        read(ROOT / src)
        require(INPUTS[src] == manifest["source_files_sha256"][src], src)
        binary = manifest["binaries"][suite]
        for case in binary["cases"]:
            name = case["case"]
            if "driver" not in name and not name.startswith("wind_and_active_hole"):
                continue
            workflow = case["workflow"]
            path = HERE / "archive" / (workflow + ".progress.txt")
            log = read(path)
            receipt = read(HERE / "archive" / (workflow + ".receipt.txt")).splitlines()
            require(digest(path) == case["output_sha256"] and binary["sha256"] + "  solver" in receipt
                    and receipt[-1] == "status 0" and "test " + name + " ..." in log
                    and "test result: ok. 1 passed; 0 failed" in log, workflow)
            entry = dict(workflow=workflow, case=name, solver_sha256=binary["sha256"],
                         progress_sha256=digest(path))
            if "driver" in name:
                entry["step_counts"] = [int(x) for x in re.findall(r"COMPLETE a = \S+ in (\d+) steps", log)]
            else:
                pattern = r"a (\S+) local stars (\S+) mass (\S+) accreted (\S+) heat (\S+)"
                # K08 README, coupled rows in native units. Last quoted digit in each column.
                reference = [(0.010100, 7.018154, .002, 0, 0),
                             (.010101, 7.088183, .002000115946, 1.15946303e-7, 52.103670),
                             (.010102, 7.158199, .002000231905, 1.15958765e-7, 52.109270)]
                for raw, expected in zip(re.findall(pattern, log), reference, strict=True):
                    row = tuple(map(float, raw))
                    a, host, mass, accreted, heat = row
                    agrees = all(abs(x-y) <= dx for x, y, dx in
                                 zip(row, expected, (1e-6, 1e-6, 1e-12, 1e-15, 1e-6)))
                    delta = mass - epochs[-1]["hole"] if epochs else None
                    epochs.append(dict(a=a, aperture_stars=host, hole=mass,
                                       delta_hole=delta, last_accreted=accreted, last_heat=heat,
                                       difference=None if delta is None else delta - accreted,
                                       agrees_with_table=agrees))
            evidence.append(entry)
    require(len(evidence) == 4 and len(epochs) == 3, "missing K08 inputs")
    return dict(side=4, h=.678, box=50, physical_aperture_kpc_h=245, epochs=epochs,
                source_sha256=manifest["source_archive_sha256"], evidence=evidence,
                gas=None, retained=None, gross=None, sfr_density=None, baryon_residual=None,
                wind_launches=None, exported_mass=None, dm_fof=None)


def gas_box(side):
    stem = COSMO / "gas-box/rows" / f"box{side}"
    archived = json.loads(read(stem.with_suffix(".json")))
    rows = []
    for line in read(stem.with_name(stem.name + "-history.tsv")).splitlines():
        parts = line.split()
        a, step, mass = float(parts[0]), int(parts[1]), float(parts[8])
        positive(mass)
        rows.append((a, step, mass))
    require(rows[0][:2] == (1/64, 0) and rows[-1][:2] == (1., archived["steps"][0])
            and archived["side"] == side and archived["a"] == 1, "wrong gas run")
    start = rows[0][2]
    drift = [m / start - 1 for _, _, m in rows]
    original = archived["checks"]["gas_mass_change"]
    require(original["limit"] == 1e-10, "unexpected limit")
    peak = archived["halo"]
    fraction = peak["gas_part_over_cosmic"] * (.0482 / .308)
    i = max(range(len(rows)), key=lambda k: abs(drift[k]))
    return dict(side=side, box=50, rows=len(rows), initial_gas=start, final_gas=rows[-1][2],
                gas_range=[min(x[2] for x in rows), max(x[2] for x in rows)],
                signed_final_drift=drift[-1], max_abs_drift=abs(drift[i]), max_at_a=rows[i][0],
                archived_final_check=original, exact_replay=abs(drift[-1]) == original["value"],
                peak_at_a1=dict(r200=peak["r200_comoving"], m200=peak["m200"],
                                gas_share=fraction, gas_strictly_inside=peak["m200"] * fraction),
                stellar_sources=False, stellar_measurements=None, sfr_density=None)


def parent():
    path = PARENT / "report.json.gz"
    INPUTS[str(path.relative_to(ROOT))] = digest(path)
    require(digest(path) == "11039a74ea3be466c6ffc008aa0a72ce57e08c252b0a86dc7d8f6831edb9344a",
            "wrong parent archive")
    with gzip.open(path) as stream:
        cat = json.load(stream)
    result = apertures(cat["box"], cat["catalogues"]["coarse"], {})
    require(cat["a"] == 1 and cat["representative"] == 39454, "wrong parent control")
    return dict(side=64, a=1, box=cat["box"], retained=len(result["pairs"]),
                available_stellar_pairs=sum(p["stars"] is not None for p in result["pairs"]),
                target=next(p for p in result["pairs"] if p["leader"] == 39454))


def receipts():
    folder = HERE / "controls"
    test = HERE / "test_observers.py"
    scripts = {f.name: digest(f) for f in (PARENT / "parent_halo.py", HERE / "observers.py", test)}
    tests = sorted(re.findall(r"def test_(\w+)\(", test.read_text()))
    for group, keys in (("obsbuild02", ["compile"]), ("obstests02", tests)):
        records = json.loads(read(folder / (group + ".json")))
        for key, job in zip(keys, records, strict=True):
            path = folder / (key + ".txt")
            args = (["python3", "-m", "py_compile", *scripts] if key == "compile" else
                    ["python3", "-B", test.name, "Observers.test_" + key, "-v"])
            require(job["name"] == "c1a30-" + group + "-" + key.replace("_", "-") + ".1"
                    and job["inputs"] == scripts and job["args"] == args
                    and job["threads"] == job["cpu"] == 1 and job["memory"] == "1Gi"
                    and job["output_sha256"] == digest(path), key)
            if key != "compile":
                log = path.read_text()
                require("test_" + key in log and "Ran 1 test" in log and log.strip().endswith("OK"), key)
    return dict(tests=tests, source_sha256=scripts)


if __name__ == "__main__":
    report = dict(units="1e10 Msun/h, comoving Mpc/h, energy in mass units times (km/s)^2",
                  k08=coupled(), gas=[gas_box(side) for side in (32, 64, 128)], parent=parent(),
                  controls=receipts(), inputs_sha256=INPUTS)
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
