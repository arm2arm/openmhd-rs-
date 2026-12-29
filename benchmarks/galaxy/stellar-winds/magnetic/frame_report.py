"""Audit paired layered frame-zero outputs, including deliberate rejections."""

import json
from math import isfinite
from pathlib import Path
import re
import sys

import frame_controls as controls
from graded_controls import HERE, digest, require
from layered_report import record, verify
from volume_report import ROOT


TARGET = ROOT / "frames.json"
DIGESTS = ("centred_bodies", "centred_gas", "atmosphere", "sites",
           "placed_bodies", "gas", "ids", "field", "support")
PHASES = ("disc", "atmosphere")
IMAGE = "sha256:aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7"
TWELVE = "lftwelvepair" + controls.REV[:7]
PILOT = "lftwelvepre" + controls.REV[:7]
MEMORY = {"kubernetes_memory_request": "12Gi", "kubernetes_memory_limit": "12Gi"}
SPEC = "bd9e9b3a7151db53115ff5a7b0490606f19f291aa17fcc1aec5cec184d756d29"
PILOT_HASH = "a1883a420679eca4b307a0a8fc7fb61dfc90695b034fb6bd624b22b61bce805e"


def scheduling():
    raw = (ROOT / "scheduling.json").read_bytes()
    require(digest(raw) == "b08aed0a7119c2e01caa4c6adad3ece7ca4fe808c0756f9df7fbbd7319069c71",
            "recovery archive")
    rows = json.loads(raw)
    old = json.loads(controls.TARGET.read_bytes())
    controls.verify(old)
    pilot = rows["builds"]["twelve"]
    require(pilot["workflow"] == "oc3-" + PILOT + "-build.1" and pilot["state"] == "finished"
            and pilot["outputs"]["progress"] == old["build"]["progress"]
            and digest(pilot["outputs"]["receipt"].encode()) == PILOT_HASH, "resource preflight")
    for mode in controls.MODES:
        retry = rows["recovery"][mode]
        stopped = retry["retry_observation"]
        require(stopped["status"] == "stopped" and stopped["extra_file_count"] == 0
                and stopped["all_input_sizes_match"] and stopped["job"] == retry["retry"], mode)
        planned = rows["diagnostics"][mode]
        require(planned["workflow"] == "oc3-" + TWELVE + "-" + mode + ".1"
                and max(stopped["ended"], pilot["ended"]) <= planned["created"]
                and planned["cpu"] == "4" and planned["memory"] == planned["request"] == "12Gi", mode)
        require(planned["files"] == {**retry["files"], "reana.yaml": SPEC}, "input payload " + mode)
    return pilot


def check_resources(base, group, mode):
    """Only allocation fields may change in a byte-identical input campaign."""
    earlier = base / group.replace("lftwelve", "lfr") / mode
    directory = base / group / mode
    previous = json.loads((earlier / "reana.yaml").read_bytes())
    step, = previous["workflow"]["specification"]["steps"]
    step.update(MEMORY, kubernetes_cpu_request="4", kubernetes_cpu_limit="4")
    raw = (directory / "reana.yaml").read_bytes()
    require(json.loads(raw) == previous, "resource-only change")
    for key in previous["inputs"]["files"]:
        require((directory / key).read_bytes() == (earlier / key).read_bytes(), "changed " + key)
    return digest(raw)


def collect(base, twelve=False):
    rows = {}
    group = TWELVE if twelve else "lfrpair" + controls.REV[:7]
    if twelve:
        require(check_resources(base, PILOT, "build") ==
                "1879f74252588af6ef2a95a8c0148104e0d8b032e5c2d147c43513ca35bddb37", "pilot spec")
        rows["preflight"] = record(base, PILOT, "build")
        pilot, = json.loads((base / PILOT / "build/status.last").read_bytes())
    for mode in controls.MODES:
        item = record(base, group, mode)
        spec = json.loads((base / group / mode / "reana.yaml").read_bytes())
        step, = spec["workflow"]["specification"]["steps"]
        item["resources"] = {key: step[key] for key in
                             ("kubernetes_cpu_request", "kubernetes_cpu_limit", "kubernetes_memory_limit")}
        item["image"] = step["environment"].split("@")[-1]
        if twelve:
            state, = json.loads((base / group / mode / "status.last").read_bytes())
            require(pilot["ended"] <= state["created"], "frame before pilot")
            item["spec"] = check_resources(base, group, mode)
            item["resources"]["kubernetes_memory_request"] = step["kubernetes_memory_request"]
        rows[mode] = item
    return rows


def pins(mode):
    sample = verify(json.loads((ROOT / "sample.json").read_bytes()))
    sites = json.loads((ROOT / "volume-budget.json").read_bytes())["sites"]
    require(sites["status"] == "finished" and "SITES ONLY" in sites["progress"].splitlines(), "site budget")
    atmosphere, = re.findall(r"^atmosphere_sha256 ([a-f0-9]{64})$", sites["progress"], re.MULTILINE)
    earlier = (HERE / "graded" / (mode + ".log")).read_text()
    bodies, = re.findall(r"^bodies_sha256 ([a-f0-9]{64})$", earlier, re.MULTILINE)
    original = HERE.parent / "fivefold/movie_rows" / (mode + ".jsonl")
    checkpoint = json.loads(original.read_text().splitlines()[0])["checkpoint"]
    return dict(original=checkpoint, centred_gas=sample["gas_sha256"],
                centred_bodies=sample["bodies_sha256"], atmosphere=atmosphere, placed_bodies=bodies)


def header(item, mode, binary, twelve=False):
    group = TWELVE if twelve else "lfrpair" + controls.REV[:7]
    label = "oc3-" + group + "-" + mode + ".1"
    expected = dict(kubernetes_cpu_request="4", kubernetes_cpu_limit="4", kubernetes_memory_limit="16Gi")
    if twelve:
        expected.update(MEMORY)
        require(item["spec"] == SPEC, "frame resource spec")
    require(item["workflow"] == label and item["image"] == IMAGE and item["resources"] == expected, label)
    receipt = item["receipt"].splitlines()
    require("x86_64" in receipt and binary["runner"] + "  solver" in receipt, label)
    output = item["progress"].splitlines()
    require(output[:2] == [binary["galaxy_sim"] + "  disc", binary["original"] + "  original"]
            and int(output[3]) == (12 if twelve else 16) * 1024**3, mode)
    require(output[4].split()[:5] == ["ROW", "0", "0", "0", "227521"]
            and output[5].startswith("SAVED 0 ") and output[-1] == "frame unchanged", mode)
    require(output.count("running 1 test") == 1, mode)
    name = "test " + controls.FRAME + mode + " ... "
    text = "\n".join(output[6:])
    require(text.count(name) == 1, mode)
    return text.split(name)[1].strip().splitlines()


def parse(lines, mode):
    data = {}
    rejected = {}
    for line in lines:
        if not line or line in ("FRAME ZERO ONLY", "ok") or line.startswith("thread "):
            break
        if line.startswith("REJECT "):
            reason, count = line[7:].rsplit(" ", 1)
            require(reason not in rejected and int(count) > 0, reason)
            rejected[reason] = int(count)
            continue
        key, val = line.split()
        require(key not in data, key)
        if key.endswith("_sha256"):
            require(re.fullmatch("[a-f0-9]{64}", val), key)
            data[key] = val
        else:
            require(isfinite(float(val)), key)
            data[key] = float(val)
    for name, value in pins(mode).items():
        require(data[name + "_sha256"] == value, mode + " " + name)
    require({k[:-7] for k in data if k.endswith("_sha256")} == {*DIGESTS, "original"}, "digest set")
    require(sum(rejected.values()) == data["failed_fits"], "fit rejection count")
    return data, rejected


def limits(d, sizes=(2_181_464, 403_775)):
    require(d["ring_cells"] > 0 and d["median_width_h"] > 0, "annulus")
    for field in ("analytic", "fit"):
        require(0 <= d[field + "_ambient_ratio"] <= d[field + "_pressure_ratio"],
                "atmospheric pressure")
        for estimator in ("gradient", "face"):
            for metric in ("l1", "max"):
                require(d[f"{field}_{estimator}_{metric}"] >= 0, "divergence")
    require(d["wall_faces"] > 0 and d["transition_faces"] > 0 and d["max_transition_h_ratio"] >= 1,
            "wall and transition faces")
    require(0 <= d["volume_relative_error"] <= 1e-9 and 0 <= d["adaptation_energy_share"] <= 1, "geometry")
    for p, cells in zip(PHASES, sizes):
        require(d[p + "_cells"] == cells, p)
        require(0 < d[p + "_heat"] <= d[p + "_energy"] and d[p + "_mass"] > 0, p)
        for q in ("metal", "px", "py", "pz"):
            require(p == "disc" or d[p + "_" + q] == 0, "ambient budget")
        lo, mid, hi = [d[p + "_" + suffix] for suffix in ("min", "median", "max")]
        require(0 < lo <= mid <= hi and (hi > 256) == (d[p + "_over"] > 0), p)
        for key in ("over", "merge_candidates", "split_candidates"):
            v = d[p + "_" + key]
            require(v.is_integer() and 0 <= v <= cells, key)
    checks = {k: d[k] == 0 for k in
              ("disc_over", "atmosphere_over", "singular_gradient", "opposite",
               "diameter_failed", "diameter_unresolved", "analytic_ambient_nonzero", "failed_fits")}
    for field in ("analytic", "fit"):
        checks[field + "_peak_uG"] = abs(d[field + "_peak_uG"] / 0.1 - 1) <= 0.01
        checks[field + "_pressure_ratio"] = 0 <= d[field + "_pressure_ratio"] < 1
    checks["energy_ratio"] = 0.9 <= d["energy_ratio"] <= 1.1
    checks["leakage"] = 0 <= d["leakage"] < 0.01
    for key in ("vector_l1", "fit_gradient_l1", "fit_face_l1"):
        checks[key] = 0 <= d[key] <= 0.1
    return [k for k, passes in checks.items() if not passes]


def paired(rows):
    original_controls = json.loads(controls.TARGET.read_bytes())
    binary = controls.verify(original_controls)
    twelve = "preflight" in rows
    require(set(rows) == set(controls.MODES) | ({"preflight"} if twelve else set()), "feedback modes")
    if twelve:
        pre = rows["preflight"]
        require(scheduling()["outputs"] == {k: pre[k] for k in ("receipt", "progress")}, "pilot receipts")
        require(pre["progress"] == original_controls["build"]["progress"] and
                digest(pre["receipt"].encode()) == PILOT_HASH, "identical preflight")
        controls.checked(pre, "oc3-" + PILOT + "-build.1", digest((ROOT / "frame-preflight.sh").read_bytes()))
    results = []
    original = set()
    for mode in controls.MODES:
        item = rows[mode]
        lines = header(item, mode, binary, twelve)
        data, rejected = parse(lines, mode)
        failures = limits(data)
        original.add(data.pop("original_sha256"))
        receipt = item["receipt"].splitlines()
        if failures:
            require(item["status"] == "failed" and receipt[-1] == "status 101"
                    and "rejected frame zero" in lines and "FRAME ZERO ONLY" not in lines
                    and "test result: FAILED. 0 passed; 1 failed;" in item["progress"], mode)
        else:
            require(item["status"] == "finished" and receipt[-1] == "status 0"
                    and "FRAME ZERO ONLY" in lines
                    and "test result: ok. 1 passed; 0 failed;" in item["progress"], mode)
        results.append((data, rejected, failures))
    require(len(original) == 2 and results[0] == results[1], "feedback identity or physical mismatch")
    return results[0]


def main():
    if sys.argv[1:] == ["--scheduling"]:
        scheduling()
        print("The 12 GiB preflight reproduced the original inventory. Both frame requests retain every input file.")
        return
    if len(sys.argv) > 1:
        require(len(sys.argv) == 2 or sys.argv[2:] == ["--twelve"], "frame report arguments")
        rows = collect(Path(sys.argv[1]), len(sys.argv) == 3)
        # Preserve unexpected failures before interpreting the measurements.
        # A missing receipt is an incomplete download, never a paired result.
        with TARGET.open("x") as f:
            json.dump(rows, f, indent=2)
            f.write("\n")
    if not TARGET.exists():
        raise SystemExit("No paired frame archive. No geometry or field verdict.")
    d, rejected, failures = paired(json.loads(TARGET.read_bytes()))
    print("Both original checkpoints are distinct. All nine physical digests and both reports agree.")
    print()
    print("| Population | Cells | Minimum | Median | Maximum | Above 256 | Merge candidates | Split candidates |")
    print("|:---|---:|---:|---:|---:|---:|---:|---:|")
    for phase in PHASES:
        keys = ("cells", "min", "median", "max", "over", "merge_candidates", "split_candidates")
        print(f"| {phase} | " + " | ".join(f"{d[phase + '_' + k]:,.10g}" for k in keys) + " |")
    print()
    print(f"The relative box volume error is {d['volume_relative_error']:.3g}. The largest h ratio "
          f"across the disc boundary is {d['max_transition_h_ratio']:.4g}.")
    print(f"The adaptation candidates contain {d['adaptation_energy_share']:.3%} of the analytic magnetic energy.")
    print(f"There are {d['diameter_failed']:,.0f} diameter violations and "
          f"{d['diameter_unresolved']:,.0f} unresolved diameter bounds.")
    print(f"Failed curl fits total {d['failed_fits']:,.0f}.")
    for reason, count in rejected.items():
        print(f"- {reason} ({count:,})")
    print()
    print("| Field | Peak (μG) | Max magnetic / thermal pressure | Max in atmosphere | Gradient divergence | Face divergence |")
    print("|:---|---:|---:|---:|---:|---:|")
    for field in ("analytic", "fit"):
        keys = ("peak_uG", "pressure_ratio", "ambient_ratio", "gradient_l1", "face_l1")
        print(f"| {field} | " + " | ".join(f"{d[field + '_' + k]:.6g}" for k in keys) + " |")
    print()
    print(f"Vector L1 is {d['vector_l1']:.6g}, energy ratio {d['energy_ratio']:.6g} and "
          f"atmospheric energy relative to the analytic total {d['leakage']:.6g}.")
    if failures:
        print("Both frame-zero checks FAIL on " + ", ".join(f"`{k}`" for k in failures) + ".")
    else:
        print("Both frame-zero screens pass. Evolution remains unqualified.")


if __name__ == "__main__":
    main()
