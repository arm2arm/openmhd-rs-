#!/usr/bin/env python3
"""Check the frame-zero test with gas columns continued through the atmosphere.

usage: columns_report.py                read the committed archive
       columns_report.py --pack ROOT    build it from the downloaded workflows
"""
import json
import lzma
from pathlib import Path
import re
import sys

from frame_report import IMAGE, limits, pins
from graded_controls import HERE, digest, require

ARCHIVE = HERE / "layered/columns.json.xz"
REV = "5064f3226eb4cc3518fe536a1617d75d5a4c6ab0"
LIBRARY = "d0a5dc31828b48df1f13175eacdcc875f6525be184e90cf41a33f2db995fc437"
ORIGINAL = "1808b01b2d0a69d1426feb697ded8cd4169859f994375d6bd171f3d300f21ae3"
SHORT = REV[:7]
DISC = 2_181_464
RADII = ["0–3", "3–6", "6–7.5", "7.5–9", "≥ 9"]


def pack(root):
    rows = {}
    # REANA never started three controls of collib. They ran again as colsib.
    groups = ("colpre", "colmag", "collib", "colsib", "colres", "colresk")
    folders = [d for g in groups for d in sorted((root / (g + SHORT)).iterdir()) if (d / "out/receipt").exists()]
    for d in folders:
        step, = json.loads((d / "reana.yaml").read_bytes())["workflow"]["specification"]["steps"]
        rows[f"{d.parent.name}/{d.name}"] = {
            "workflow": (d / "intent").read_text().strip() + ".1",
            "status": "finished" if (d / "out/receipt").read_text().rstrip().endswith("status 0") else "failed",
            "resources": {k: v for k, v in step.items() if k.startswith("kubernetes")},
            "image": step["environment"].split("@")[-1],
            "receipt": (d / "out/receipt").read_text(), "progress": (d / "out/progress").read_text()}
    ARCHIVE.write_bytes(lzma.compress(json.dumps(rows, sort_keys=True).encode(), preset=9))


def measure(row):
    """All named numbers, the location bins and the reasons for missing curls."""
    lines = row["progress"].splitlines()
    data, bins, worst, rejected = {}, [], {}, {}
    for line in lines:
        words = line.split(" ... ")[-1].split()  # the first value follows the test name
        if not words:
            continue
        if words[0] == "BIN":
            bins.append((words[1], int(words[2]), int(words[3]), int(words[4]),
                         [float(x) for x in words[5:]]))
        elif words[0] in ("PEAK", "PRESSURE", "ERROR"):
            worst[words[0]] = [float(x) for x in words[1:]]
        elif words[0] == "REJECT":
            rejected[" ".join(words[1:-1])] = int(words[-1])
        elif len(words) == 2 and re.fullmatch("[a-zA-Z_0-9]+", words[0]):
            name, value = words
            if name.endswith("_sha256") and re.fullmatch("[a-f0-9]{64}", value):
                data[name] = value
            elif re.fullmatch(r"-?[0-9.]+(e[-+]?[0-9]+)?", value):
                require(name not in data, name)
                data[name] = float(value)
    return data, bins, worst, rejected


def main():
    if sys.argv[1:2] == ["--pack"]:
        pack(Path(sys.argv[2]))
    rows = json.loads(lzma.decompress(ARCHIVE.read_bytes()))
    for name, row in rows.items():
        receipt = row["receipt"].splitlines()
        require(receipt[-1] == "status 0" or row["status"] == "failed", name)
        require(row["workflow"] == "oc3-" + name.replace("/", "-") + ".1" and row["image"] == IMAGE, name)
    pilot = rows.pop(f"colpre{SHORT}/build")
    require(pilot["progress"].splitlines()[0] == REV and pilot["status"] == "finished", "preflight")
    require(LIBRARY + "  galaxy_sim" in pilot["progress"], "library")
    frames = {n.split("/")[1]: rows.pop(n) for n in list(rows) if n.startswith("colres")}
    require(len(rows) == 17, "controls")
    for name, row in rows.items():
        require(row["status"] == "finished" and row["progress"].count("running 1 test") == 1
                and "test result: ok. 1 passed; 0 failed" in row["progress"], name)
    print(f"All {len(rows)} controls passed.")

    results = []
    for mode, row in sorted(frames.items(), reverse=True):
        lines = row["progress"].splitlines()
        require(lines[:2] == [LIBRARY + "  disc", ORIGINAL + "  original"], mode)
        require(int(lines[3]) == 12 * 1024**3 and lines[-1] == "frame unchanged", mode)
        require(f"test models::graded::readiness::frame::columns_{mode} ... " in row["progress"], mode)
        data, bins, worst, rejected = measure(row)
        for name, value in pins(mode).items():
            if name != "atmosphere":
                require(data[name + "_sha256"] == value, f"{mode} {name}")
        require(sum(rejected.values()) == data["failed_fits"], "missing curls")
        failures = limits(data, (DISC, int(data["total_sites"]) - DISC))
        passed = "FRAME ZERO ONLY" in lines
        require(passed == (not failures) == (row["status"] == "finished"), mode + " verdict")
        data.pop("original_sha256")
        results.append((data, bins, worst, rejected, failures))
    require(all(r == results[0] for r in results), "the two starts differ")
    d, bins, worst, rejected, failures = results[0]
    print(f"\nMeasured: {' and '.join(sorted(frames, reverse=True))} start.\n")
    on, total = int(d["column_sites"]), int(d["total_sites"])
    print(f"{total:,} cells: {DISC:,} gas, {on - DISC:,} atmosphere on columns and {total - on:,} random.")
    print(f"{d['exposed_gas_cells']:,.0f} gas cells touch the random fill, the innermost at "
          f"{d['exposed_from_kpc']:.2f} kpc.\n")
    print("| Check | Limit | Before | Now |")
    print("|:---|---:|---:|---:|")
    old = {"over": 849, "failed_fits": 7, "fit_peak_uG": 0.143920, "fit_pressure_ratio": 1.324,
           "vector_l1": 0.109573, "energy_ratio": 1.01934, "leakage": 0.00437678,
           "fit_gradient_l1": 0.0797297, "fit_face_l1": 0.0261977}
    d["over"] = d["disc_over"] + d["atmosphere_over"]
    for key, label, limit in (
            ("over", "Neighbourhoods above 256 cells", "0"), ("failed_fits", "Missing curls", "0"),
            ("fit_peak_uG", "Recovered peak (μG)", "0.099–0.101"),
            ("fit_pressure_ratio", "Largest magnetic / thermal pressure", "< 1"),
            ("vector_l1", "Vector error", "0.1"), ("energy_ratio", "Magnetic energy / analytic", "0.9–1.1"),
            ("leakage", "Energy in the atmosphere / analytic", "< 0.01"),
            ("fit_gradient_l1", "Gradient divergence", "0.1"), ("fit_face_l1", "Face divergence", "0.1")):
        print(f"| {label} | {limit} | {old[key]:.6g} | {d[key]:.6g} |")
    print(f"\nThe largest neighbourhoods hold {d['disc_max']:.0f} cells in the gas and "
          f"{d['atmosphere_max']:.0f} in the atmosphere.")
    print(f"{d['disc_merge_candidates']:,.0f} gas cells are candidates for merging. Merge and split "
          f"candidates hold {d['adaptation_energy_share']:.1%} of the magnetic energy.")
    for reason, count in rejected.items():
        print(f"- {reason}: {count:,}")
    whole = sum(b[4][6] for b in bins)
    print("\n| Radius (kpc) | Above 256 | Peak (μG) | Largest pressure ratio | Share of vector error |")
    print("|:---|---:|---:|---:|---:|")
    for r, label in enumerate(RADII):
        part = [b[4] for b in bins if b[2] == r]
        print(f"| {label} | {sum(b[1] for b in part):,.0f} | {max(b[8] for b in part):.6g} | "
              f"{max(b[9] for b in part):.4g} | {sum(b[6] for b in part) / whole:.1%} |")
    print()
    if failures:
        print("**The start FAILS** on " + ", ".join(f"`{k}`" for k in failures) + ".")
    else:
        print("**Every frame-zero limit passes.** Evolution remains untested.")


if __name__ == "__main__":
    main()
