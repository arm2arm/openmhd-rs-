"""Verify the time-zero location diagnostic and summarize the archived bins."""
import json
import lzma
from math import hypot, isclose, isfinite
from pathlib import Path
import re
import sys

from frame_controls import FRAME, LIB, MAG, checked
from frame_report import DIGESTS, IMAGE, TARGET, paired, pins
from graded_controls import HERE, ORIGINAL, digest, require
from layered_report import record


REV = "9ccb726d23ed95dd2c1b0e2730651bbf4b4203c9"
BUNDLE = "d11abb89c8f15fb7fe804324b29229d041334cf222f4e7f6b855021eed9c6e6d"
LIBRARY = "673bd7a42c8bc73684637f28b31b8281ddde5bbe95a3e0ae9e49e880459b01b4"
MAGNETIC = "79ead75552bf5948ad42afc5805d8e474963d636bc976f6df1d26387eb45ea76"
FOLDER = HERE / "layered"
CASES = {**LIB, "edges": "magnetic::resolution::locations::bin_edges",
         "counts": "magnetic::resolution::locations::count_boundaries"}
GROUPS = {"locpre": {"build": ""}, "locmag": MAG, "loclib": CASES,
          "locres": {"thermal": FRAME + "locate"}}


def read(base, prefix, key):
    group = prefix + REV[:7]
    item = record(base, group, key)
    path = base / group / key
    status, = json.loads((path / "status.last").read_bytes())
    spec = json.loads((path / "reana.yaml").read_bytes())
    step, = spec["workflow"]["specification"]["steps"]
    item.update(created=status["created"], ended=status["ended"],
                image=step["environment"].split("@")[-1],
                allocation={k: v for k, v in step.items() if k.startswith("kubernetes_")})
    return item


def verify(rows):
    build = rows["build"]
    original = json.loads(TARGET.read_bytes())
    data, _, failures = paired(original)
    require(failures == ["atmosphere_over", "failed_fits", "fit_peak_uG", "fit_pressure_ratio",
                         "vector_l1"], "parent failure changed")
    preflight = FOLDER / "locate-preflight.sh"
    pilot = checked(build, "oc3-locpre" + REV[:7] + "-build.1", digest(preflight.read_bytes()))
    require(pilot[:2] == [REV, BUNDLE] and pilot[-1] == "verified", "preflight")
    binaries = {s.split()[1]: s.split()[0] for s in pilot[2:6]}
    require(binaries == {"original": ORIGINAL, "runner": digest((HERE / "locate-frame.sh").read_bytes()),
                         "magnetic_start": MAGNETIC, "galaxy_sim": LIBRARY}, "executables")
    tests = [t + ": test" for group in GROUPS.values() for t in group.values() if t]
    require(sorted(tests) == sorted(pilot[6:-1]) and len(tests) == 15, "inventory")
    require(set(rows) == {k for group in GROUPS.values() for k in group}, "cases")
    for group, cases in GROUPS.items():
        for key, name in cases.items():
            row = rows[key]
            task = f"oc3-{group}{REV[:7]}-{key}.1"
            full = key == "thermal"
            cpu = "4" if full else "1"
            resources = dict(kubernetes_cpu_request=cpu, kubernetes_cpu_limit=cpu,
                             kubernetes_memory_limit="12Gi" if full else "4Gi")
            if full:
                resources["kubernetes_memory_request"] = "12Gi"
            require(row["image"] == IMAGE and row["allocation"] == resources
                    and "x86_64" in row["receipt"].splitlines()
                    and row["created"] <= row["ended"], key)
            if key == "build":
                continue
            require(build["ended"] <= row["created"] and (full or row["ended"] <= rows["thermal"]["created"]),
                    "prerequisite " + key)
            binary = "runner" if full else ("magnetic_start" if group == "locmag" else "galaxy_sim")
            output = checked(row, task, binaries[binary])
            require(output.count("running 1 test") == 1
                    and any(s.startswith("test result: ok. 1 passed; 0 failed;") for s in output)
                    and any(s.startswith("test " + name + " ... ") for s in output), key)
    text = rows["thermal"]["progress"]
    lines = text.splitlines()
    require(lines[:2] == [LIBRARY + "  disc", ORIGINAL + "  original"] and lines[3] == "12884901888"
            and lines[4].split()[:5] == ["ROW", "0", "0", "0", "227521"] and lines[5].startswith("SAVED 0 ")
            and lines[-1] == "frame unchanged" and "DIAGNOSTIC ONLY, FRAME STILL REJECTED" in lines, "runner")
    pairs = re.findall(r"(\w+)_sha256 ([a-f0-9]{64})", text)
    require(len(pairs) == 10 and dict(pairs) == {**pins("thermal"), **{k: data[k + "_sha256"] for k in DIGESTS}},
            "physical identity")
    previous = original["thermal"]["progress"].splitlines()
    start = "centred_bodies_sha256 " + data["centred_bodies_sha256"]
    end = "support_sha256 " + data["support_sha256"]
    require("analytic_ambient_nonzero 0" in lines and
            lines[lines.index(start):lines.index(end) + 1] == previous[previous.index(start):previous.index(end) + 1],
            "geometry and phase budgets")
    return lines, data


def measurements(lines, data):
    points, bins, maxima = {}, {}, {}
    total = None
    for line in lines:
        tok = line.split()
        if not tok:
            continue
        tag = tok[0]
        if tag in ("PEAK", "PRESSURE", "ERROR", "OVER"):
            require(len(tok) == 13, line)
            i = int(tok[1])
            x, y, z, h = map(float, tok[2:6])
            n, active, missing = map(int, tok[6:9])
            field, pressure, reference, error = map(float, tok[9:])
            require(1_275_000 <= i < 1_275_000 + 2_585_239 and h > 0 and n > 0 and
                    all(isfinite(x) for x in map(float, tok[2:])) and min(field, pressure, reference, error) >= 0
                    and active in (0, 1) and missing in (0, 1), line)
            if tag == "OVER":
                require(n > 256 and i >= 1_275_000 + 2_181_464 and i not in points and reference == 0
                        and (not missing or (active and field == pressure == error == 0)), line)
                points[i] = (hypot(x, y), abs(z), n, active, missing)
            else:
                require(tag not in maxima, line)
                maxima[tag] = (i, hypot(x, y), abs(z), n, field, pressure)
        if tag == "BIN":
            phase, edge, r, z = tok[1:5]
            key = phase, int(edge), int(r), int(z)
            require(phase in ("disc", "atmosphere") and key[1] in (0, 1) and key[2] in range(5)
                    and key[3] in range(7) and key not in bins, line)
            bins[key] = stats(tok[5:])
        if tag == "TOTAL":
            require(total is None, "duplicate total")
            total = stats(tok[1:])
    require(set(maxima) == {"PEAK", "PRESSURE", "ERROR"} and total is not None, "outputs")
    require(total[0] == 2_585_239 and total[1] == len(points) == 849 and total[3] == 7
            and max(p[2] for p in points.values()) == 315 and total[7] > 0, "inventory")
    require(list(points) == sorted(points) and sum(p[3] for p in points.values()) == total[2] == 7
            and sum(p[4] for p in points.values()) == 7,
            "active and missing")
    for phase in ("disc", "atmosphere"):
        selected = [v for k, v in bins.items() if k[0] == phase]
        require(sum(x[0] for x in selected) == data[phase + "_cells"] and
                sum(x[1] for x in selected) == data[phase + "_over"], phase)
    for i, t in enumerate(total):
        aggregate = (sum if i < 8 else max)(v[i] for v in bins.values())
        require(aggregate == t if i < 6 else isclose(aggregate, t, rel_tol=1e-10), "bin closure")
    require(maxima["PEAK"][4] == total[8] and maxima["PRESSURE"][5] == total[9]
            and abs(total[8] - data["fit_peak_uG"]) < 1e-13 and abs(total[9] - data["fit_pressure_ratio"]) < 1e-12
            and abs(total[6] / total[7] - data["vector_l1"]) < 1e-13, "matched failure")
    return bins, total, maxima, points


def stats(tok):
    require(len(tok) == 10, "bin fields")
    n, over, active, failed, high, dominant = map(int, tok[:6])
    values = list(map(float, tok[6:]))
    require(n > 0 and 0 <= failed <= active <= over <= n and 0 <= high <= n and 0 <= dominant <= n
            and all(isfinite(x) and x >= 0 for x in values), "bin bounds")
    return (n, over, active, failed, high, dominant, *values)


def report(bins, total, maxima, points):
    print(f"Of {len(points)} overfull supports, {total[2]} touch nonzero potential and {total[3]} lack a curl.")
    print(f"{total[4]:,} cells exceed 0.101 μG and {total[5]:,} reach or exceed pressure equality.")
    print()
    print("| Population | Direct interface face | Cells | Overfull | Missing | Share of vector error |")
    print("|:---|:---|---:|---:|---:|---:|")
    for phase in ("disc", "atmosphere"):
        for edge in (0, 1):
            values = [v for k, v in bins.items() if k[:2] == (phase, edge)]
            fields = [sum(v[i] for v in values) for i in (0, 1, 3, 6)]
            print(f"| {phase} | {'yes' if edge else 'no'} | {fields[0]:,} | {fields[1]} | "
                  f"{fields[2]} | {fields[3] / total[6]:.3%} |")
    print()
    print("| Radius (kpc) | Overfull | Missing | Above 0.101 μG | Pressure ratio ≥ 1 | Share of vector error |")
    print("|:---|---:|---:|---:|---:|---:|")
    for r, label in enumerate(["0–3", "3–6", "6–7.5", "7.5–9", "≥ 9"]):
        subset = [v for k, v in bins.items() if k[2] == r]
        fields = [sum(v[i] for v in subset) for i in (1, 3, 4, 5, 6)]
        print(f"| {label} | {fields[0]} | {fields[1]} | {fields[2]} | {fields[3]} | {fields[4] / total[6]:.3%} |")
    print()
    print("| Maximum | Cell ID | Radius (kpc) | Absolute height (pc) | Owners | Field (μG) | Pressure ratio |")
    print("|:---|---:|---:|---:|---:|---:|---:|")
    for k in ("PEAK", "PRESSURE", "ERROR"):
        i, r, z, n, field, ratio = maxima[k]
        print(f"| {k.lower()} | {i} | {r:.4f} | {1000*z:.3f} | {n} | {field:.6g} | {ratio:.6g} |")
    print()
    contact = sum(v[6] for k, v in bins.items() if k[1])
    excess = [k for k, v in bins.items() if v[4]]
    strong = [k for k, v in bins.items() if v[5]]
    require(all(k[:2] == ("disc", 1) and k[3] in (1, 2) for k in excess) and
            strong == [("atmosphere", 1, 0, 4)], "field and pressure excess locations")
    missing = [v for v in points.values() if v[4]]
    print(f"Cells on either side of the interface account for {contact / total[6]:.3%} of the vector error.")
    print("Every excessive field magnitude is in disc gas 50–125 pc from the plane with an atmospheric neighbour.")
    print("All pressure violations are in atmospheric gas 140–200 pc from the plane within 3 kpc of the centre.")
    print(f"The missing curls span radii {min(v[0] for v in missing):.3f}–{max(v[0] for v in missing):.3f} kpc "
          f"and absolute heights {1000 * min(v[1] for v in missing):.1f}–{1000 * max(v[1] for v in missing):.1f} pc.")


def main():
    out = FOLDER / "locations.json.xz"
    if len(sys.argv) == 2:
        base = Path(sys.argv[1])
        rows = {k: read(base, group, k) for group, cases in GROUPS.items() for k in cases}
        with lzma.open(out, "xt", preset=4) as target:
            json.dump(rows, target, sort_keys=True)
    require(len(sys.argv) in (1, 2), "usage: location_report.py [download root]")
    report(*measurements(*verify(json.loads(lzma.decompress(out.read_bytes())))))


if __name__ == "__main__":
    main()
