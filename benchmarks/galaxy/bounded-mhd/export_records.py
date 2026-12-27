"""Verify the frozen B-FIT rejection-schema jobs without importing their checker."""

import json
import lzma
from pathlib import Path
import sys

from records import HERE, PINS, read, read_tar, require, sha


PIN = "4c437e4ad41299f83581b6840a4825476c8535f734d37f8469d2e1e43e426976"
PARTIAL = "26f747e06c86879cce0985f05df5cc09e35d0b8750a06e8090b5a77510bfeeee"
IMAGE = "sha256:aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7"
PREFIX = "om-fitex-d593ed78-"
ROOT = HERE / "records"


def collect(d):
    status, = read(d / "status.last")
    step, = read(d / "reana.yaml")["workflow"]["specification"]["steps"]
    require(step["environment"].endswith("@" + IMAGE) and step["compute_backend"] == "kubernetes"
            and step["kubernetes_cpu_request"] == step["kubernetes_cpu_limit"] == "1"
            and step["kubernetes_memory_limit"] == "4Gi", d.name)
    packet = sha((d / "packet.txz").read_bytes())
    require(step["commands"] == [f"echo '{packet}  packet.txz' | sha256sum -c - && tar xJf packet.txz "
                                 "&& timeout 900 bash execute.sh > receipt 2>&1"], d.name)
    wrapper = (d / "execute.sh").read_text()
    require(read_tar(d / "packet.txz")["execute.sh"] == wrapper.encode(), d.name)
    result = d / "out/result.txz"
    return dict(job=(d / "intent").read_text().strip() + ".1",
                status={k: status[k] for k in ("name", "run_number", "started", "ended", "status")},
                image=IMAGE, packet=packet, wrapper=wrapper, result=sha(result.read_bytes()),
                receipt=(d / "out/receipt").read_text(),
                files={k: v.decode() for k, v in read_tar(result).items()})


def completed(name, item, prefix=PREFIX):
    status = item["status"]
    job = prefix + name.lower() + ".1"
    require(item["job"] == job == status["name"] + "." + str(status["run_number"])
            and status["status"] == "finished" and status["started"] <= status["ended"], name)
    receipt = item["receipt"].splitlines()
    require(item["image"] == IMAGE and "Python 3.11.6" in receipt and "4294967296" in receipt
            and receipt[-1] == "complete", name)
    for pin, file in [(item["packet"], "packet.txz"), (sha(item["wrapper"].encode()), "execute.sh"),
                      (item["result"], "result.txz")]:
        require(pin + "  " + file in receipt, name)
    return {k: v.encode() for k, v in item["files"].items()}


def pilot(item):
    raw = completed("preflight", item)["result/receipt.json"]
    require(sha(raw) == PIN, "preflight pin")
    p = json.loads(raw)
    require(p["schema"] == "openmhd-fit-rejection-v1" and p["python"].startswith("3.11.6 ")
            and p["manifest"] == PINS["fit"] and p["index_sha256"] == sha((ROOT / "B-FIT.json").read_bytes())
            and p["registry_sha256"] == sha((HERE / "fit/cases.json").read_bytes()), "preflight")
    for filename, pin in p["sources"].items():
        require(sha((HERE / "fit-export" / filename).read_bytes()) == pin, filename)
    refs = read(ROOT / "B-FIT.json")["cases"]
    registry = read(HERE / "fit/cases.json")
    cases = {k: refs["om-fit-4b4a48cd-" + k.lower() + ".1"][:2]
             for k, c in registry.items() if c["family"] == "B-FIT" and c["expect"] not in ("map", "admissible")}
    expected = {"pass-" + k: [k, "pass"] for k in cases}
    mutations = read(HERE / "fit-export/controls.json")
    expected.update({k: v[:2] for k, v in mutations.items()})
    require(cases == p["cases"] and expected == p["controls"] and len(cases) == 31
            and len(expected) == 76 and sum(x[1] == "pass" for x in expected.values()) == 34, "controls")
    return p


def check(rows, p, preflight, *, partial=False):
    if partial:
        require(0 < len(rows) < len(p["controls"]) and rows.keys() < p["controls"].keys(), "partial inventory")
    else:
        require(rows.keys() == p["controls"].keys(), "complete control set")
    for name in rows:
        case, expected = p["controls"][name]
        item = rows[name]
        require(item["status"]["started"] >= preflight["status"]["ended"], name)
        files = completed(name, item)
        x = json.loads(files["result/report.json"])
        original = x["baseline"]
        verdict, reference = p["cases"][case]
        require(x["receipt_sha256"] == PIN and x["id"] == name and x["action"] == "control"
                and x["status"] == "schema-control-only" and x["expected"] == x["observed"] == expected, name)
        require(original["case"] == case and original["status"] == "rejection-schema-only"
                and original["verdict"] == verdict and original["reference_sha256"] == reference
                and original["candidate_sha256"] == sha(files["result/baseline.json"])
                and x["tested_sha256"] == sha(files["result/tested.json"]), name)
        changed = "result/wrong-reference.json"
        digest = sha(files[changed]) if changed in files else reference
        require(digest == x["supplied_reference_sha256"], name)
        require(name.startswith("pass-") or original["candidate_sha256"] != x["tested_sha256"]
                or digest != reference, "unchanged " + name)


def main():
    mode, *args = sys.argv[1:]
    require(mode in ("preflight", "controls", "partial"), "mode")
    path = ROOT / "export-preflight.json"
    if args and mode == "preflight":
        record = collect(Path(args[0]) / "preflight")
        pilot(record)
        with path.open("x") as f:
            json.dump(record, f, indent=2)
            f.write("\n")
    record = read(path)
    p = pilot(record)
    if mode == "preflight":
        print("The schema preflight binds 31 rejected cases and 76 controls, including 42 intended rejections.")
        return
    partial = mode == "partial"
    archive = ROOT / ("export-pending.json.xz" if partial else "export-controls.json.xz")
    if args:
        records = {name: collect(Path(args[0]) / name) for name in p["controls"]
                   if not partial or (Path(args[0]) / name / "out/verified").is_file()}
        check(records, p, record, partial=partial)
        with archive.open("xb") as f:
            f.write(lzma.compress(json.dumps(records, sort_keys=True).encode()))
    payload = archive.read_bytes()
    if partial:
        require(sha(payload) == PARTIAL, "partial archive digest")
    rows = json.loads(lzma.decompress(payload))
    check(rows, p, record, partial=partial)
    if partial:
        passed = sum(p["controls"][name][1] == "pass" for name in rows)
        print(f"Of 76 controls, {len(rows)} have verified receipts, with {passed} allowed "
              f"exports and {len(rows)-passed} intended rejections.")
        print("Missing controls are " + ", ".join(f"`{k}`" for k in sorted(p["controls"].keys()-rows.keys())) + ".")
        return
    print("All 34 accepted and 42 deliberately malformed exports gave the registered outcomes.")


if __name__ == "__main__":
    main()
