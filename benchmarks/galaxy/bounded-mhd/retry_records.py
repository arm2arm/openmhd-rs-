"""Verify REANA receipts for failed attempts inside successful B-FIT retries."""

import json
import lzma
from pathlib import Path
import sys

import export_records as rejects
from records import HERE, PINS, read, require, sha


PIN = "2c3909b8262a812a176f69f870096480aad50b9d6a9ee05adccc082d97502c51"
PREFIX = "om-fitr-a021c5f7-"
ROOT = HERE / "records"
SPEC = HERE / "fit-retries"
BUILD = ROOT / "retry-preflight.json"
ARCHIVE = ROOT / "retry-controls.json.xz"


def preflight(item):
    # This guard reuses the closed rejection schema. Keep its original
    # workflow evidence, including the last eleven delayed reports.
    old = read(ROOT / "export-preflight.json")
    controls = json.loads(lzma.decompress((ROOT / "export-controls.json.xz").read_bytes()))
    rejects.check(controls, rejects.pilot(old), old)
    require(max(r["status"]["ended"] for r in controls.values()) <= item["status"]["started"],
            "schema prerequisites")
    files = rejects.completed("preflight", item, PREFIX)
    require(set(files) == {"result/receipt.json"} and sha(files["result/receipt.json"]) == PIN,
            "retry preflight digest")
    p = json.loads(files["result/receipt.json"])
    require(p["schema"] == "openmhd-fit-retries-v1" and p["python"].startswith("3.11.6 ")
            and p["manifest"] == PINS["fit"] and p["index_sha256"] == sha((ROOT / "B-FIT.json").read_bytes())
            and p["registry_sha256"] == sha((HERE / "fit/cases.json").read_bytes())
            and p["checker_sha256"] == sha((HERE / "fit-export/schema.py").read_bytes()), "inputs")
    require(p["sources"] == {k: sha((SPEC / k).read_bytes())
                             for k in ("README.md", "jobs.py", "guard.py", "controls.json")}, "sources")
    index = read(ROOT / "B-FIT.json")["cases"]
    cases = {}
    for ring, slots in ((4, [0]), (6, [0, 1])):
        for field in ("A", "phi"):
            case = f"support-ring{ring}-{field}"
            verdict, reference, _ = index["om-fit-4b4a48cd-" + case.lower() + ".1"]
            require(verdict == "map", case)
            cases[case] = dict(reference_sha256=reference, failed_indices=slots)
    expected = {"pass-" + k: [k, "pass"] for k in cases}
    expected.update({k: v[:2] for k, v in read(SPEC / "controls.json").items()})
    require(cases == p["cases"] and expected == p["controls"] and len(expected) == 36
            and sum(v[1] == "pass" for v in expected.values()) == 6, "inventory")
    return p


def check(rows, p, build):
    require(rows.keys() == p["controls"].keys(), "complete control set")
    mutations = read(SPEC / "controls.json")
    for name, (case, expected) in p["controls"].items():
        item = rows[name]
        require(item["status"]["started"] >= build["status"]["ended"], name)
        files = rejects.completed(name, item, PREFIX)
        label = "result/wrong-reference.json"
        op, _, val = mutations[name][2:] if name in mutations else ("copy", [], None)
        need = {"result/report.json", "result/baseline.json", "result/tested.json"}
        if op == "rebind":
            need.add(label)
        require(files.keys() == need, name)
        base = files["result/baseline.json"]
        wrapper = json.loads(base)
        route = p["cases"][case]
        require(set(wrapper) == {"case", "manifest", "data"} and wrapper["case"] == case
                and wrapper["manifest"] == PINS["fit"], name)
        raw = (json.dumps(wrapper["data"], sort_keys=True, separators=(",", ":"), allow_nan=False)
               + "\n").encode("ascii")
        require(sha(raw) == route["reference_sha256"], name)
        if op == "rebind":
            require(files[label] == raw + b"\n", name)
        x = json.loads(files["result/report.json"])
        require(x["receipt_sha256"] == PIN and x["id"] == name and x["action"] == "control"
                and x["status"] == "retry-control-only" and x["expected"] == x["observed"] == expected
                and x["supplied_case"] == (val if op == "rescope" else case)
                and x["supplied_reference_sha256"] == sha(files.get(label, raw)), name)
        require(x["baseline"] == dict(case=case, status="retry-schema-only", verdict="map",
                final_index=len(route["failed_indices"]), candidate_sha256=sha(base), **route), name)
        tested = files["result/tested.json"]
        require(x["tested_sha256"] == sha(tested)
                and (tested == base) == (op in ("copy", "rebind", "rescope")), name)


def main():
    mode, *args = sys.argv[1:]
    require(mode in ("preflight", "controls") and len(args) <= 1, "mode")
    if mode == "preflight" and args:
        build = rejects.collect(Path(args[0]) / "preflight")
        preflight(build)
        with BUILD.open("x") as f:
            json.dump(build, f, indent=2)
            f.write("\n")
    build = read(BUILD)
    p = preflight(build)
    if mode == "preflight":
        print("The retry preflight verified six failed attempts in four maps and 36 control names.")
        return
    if args:
        rows = {name: rejects.collect(Path(args[0]) / name) for name in p["controls"]}
        check(rows, p, build)
        with ARCHIVE.open("xb") as f:
            f.write(lzma.compress(json.dumps(rows, sort_keys=True).encode()))
    check(json.loads(lzma.decompress(ARCHIVE.read_bytes())), p, build)
    print("All six valid retry controls and 30 intended rejections gave their registered outcomes.")


if __name__ == "__main__":
    main()
