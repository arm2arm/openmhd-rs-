"""Verify original factor witnesses or proof-control receipts without running a QR solve."""
from base64 import b64decode, b64encode
from hashlib import sha256
import io
import json
import lzma
from pathlib import Path
import re
import sys
import tarfile

HERE = Path(__file__).resolve().parent
PROOF = HERE / "fit-proof"
EXE = "577bce08fb7866ebe60d68f5a270f99c2a48c4764e7dd32958f2b95bcac66169"
REV = "36ec3c931cfa3b1930b5279284638e597b08e0cc"
SOURCE = "10302ef596ce6704ed679eb32299f36e2d8615e822c08f0476071c24476a7fc1"
IMAGE = "aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7"
NAMES = re.findall(r"^\| `(\w+)` \|", (HERE / "QR_WITNESS.md").read_text(), re.M)
SIZES = [(26, 3), (44, 4), (26, 3), (26, 3), (26, 3), None, None,
         (317, 11), (317, 11), (1029, 20), (15, 2), (2117, 28), (92, 4)]
PLAN = json.loads((PROOF / "controls.json").read_bytes())
NS = "three_d::bounded::qr::witness::tests::"


def check(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return sha256(data).hexdigest()


def read_case(d, script, files):
    state, = json.loads((d / "status.last").read_bytes())
    name = (d / "intent").read_text().strip()
    check(name == state["name"] and state["status"] == "finished" and str(state["run_number"]) == "1", name)
    step, = json.loads((d / "reana.yaml").read_bytes())["workflow"]["specification"]["steps"]
    check(step["environment"].endswith("@sha256:" + IMAGE)
          and step["kubernetes_cpu_request"] == step["kubernetes_cpu_limit"] == "1"
          and step["kubernetes_memory_limit"] == "4Gi", name)
    result = dict(name=name, started=state["started"], ended=state["ended"],
                  receipt=(d / "out/receipt").read_text(), script=(d / script).read_text())
    for key in files:
        result[key] = b64encode((d / "out" / key).read_bytes()).decode()
    return result


def collect(stage, base):
    if stage == "witness":
        rows = {"build": read_case(base / "witpre36ec3c9/build", "execute.sh", ["progress"])}
        for name, sizes in zip(NAMES, SIZES):
            files = ["progress"] + (["witness.json"] if sizes else [])
            rows[name] = read_case(base / "witcases36ec3c9" / name.replace("_", "-"), "run.sh", files)
        return rows
    return {k: read_case(base / k, "execute.sh", [] if k == "preflight" else ["results.txz"])
            for k in ["preflight", *PLAN]}


def hashed(data, key, lines):
    check(sha(data) + "  " + key in lines, key)


def content(row, key):
    return b64decode(row[key], validate=True)


def check_witness(rows):
    check(len(NAMES) == 13 and set(rows) == {"build", *NAMES}, "control inventory")
    build = rows["build"]
    check(build["name"] == "oc3-witpre36ec3c9-build" and build["receipt"].endswith("status 0\n")
          and "43a01507a4da62e467f01d17c5da97babad0e74e53083fd79ad69a5165070c24  solver"
          in build["receipt"].splitlines(), "preflight")
    check(content(build, "progress").decode().splitlines() ==
          [EXE + "  observations", "4294967296", REV, SOURCE, *(NS + k + ": test" for k in NAMES),
           "verified"], "witness inventory")
    files = {}
    for i, (k, sizes) in enumerate(zip(NAMES, SIZES)):
        row = rows[k]
        lines = row["receipt"].splitlines()
        check(row["name"] == "oc3-witcases36ec3c9-" + k.replace("_", "-")
              and build["ended"] <= row["started"] <= row["ended"]
              and lines[3] == "4294967296" and lines[-1] == "status 0" and EXE + "  solver" in lines, k)
        hashed(build["receipt"].encode(), "pilot", lines)
        hashed(row["script"].encode(), "run.sh", lines)
        check("./solver " + ("--ignored " if i >= 7 else "") + "--exact " + NS + k + " " in row["script"], k)
        log = content(row, "progress")
        hashed(log, "progress", lines)
        check(log.count(b"running 1 test") == 1 and ("test " + NS + k + " ... ok").encode() in log
              and b"test result: ok. 1 passed; 0 failed;" in log, k)
        if sizes is None:
            check("witness.json" not in row and not any(x.endswith("  witness.json") for x in lines), k)
            continue
        wire = content(row, "witness.json")
        hashed(wire, "witness.json", lines)
        obj = json.loads(wire)
        check((len(obj["cuts"]), len(obj["metrics"])) == sizes, k)
        expected = {"rank_ratio": "rank-ratio", "condition": "condition",
                    "unresolved": "BoundaryQRDecisionUnresolved", "thin": "rank-ratio"}
        suffix = k.removeprefix("witness_")
        check(obj["verdict"] == expected.get(suffix, "admissible"), k)
        files[suffix] = wire
    check(len(files) == 11, "witness count")
    return files


def check_proofs(rows, archive):
    wires = check_witness(archive)
    pilot = rows["preflight"]
    check(set(rows) == {"preflight", *PLAN} and len(PLAN) == 42, "proof inventory")
    # These 42 receipts predate the weighted replay. Bind the actual original
    # source bytes, including the then-current zero handling, to that archive.
    sources = {k: sha((PROOF / k).read_bytes()) for k in ("controls.py", "controls.json")}
    sources["qr_proof.py"] = sha((HERE / "records/serial/qr_proof_v1.py.txt").read_bytes())
    check(sources["qr_proof.py"] == "af6e5db535432f6dbb489872714806676cb1dd0a8db5704370837ff341e69307",
          "historical proof source")
    passed = 0
    for k, row in rows.items():
        lines = row["receipt"].splitlines()
        check(row["name"] == "om-proof-a33e640-" + k.lower() and lines[-1] == "complete"
              and lines[4] == "4294967296", k)
        hashed(row["script"].encode(), "execute.sh", lines)
        for key, digest in sources.items():
            check(digest + "  " + key in lines, key)
        for producer in {v[0] for v in PLAN.values()}:
            hashed(wires[producer], producer + ".json", lines)
            check(archive["witness_" + producer]["ended"] <= pilot["started"], producer)
        if k == "preflight":
            check("import only 42" in lines, k)
            continue
        check(pilot["ended"] <= row["started"] <= row["ended"] and "status 0" in lines, k)
        hashed(pilot["receipt"].encode(), "pilot", lines)
        raw = content(row, "results.txz")
        hashed(raw, "results.txz", lines)
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:xz") as tar:
            check(len(set(tar.getnames())) == len(tar.getnames()), k)
            files = {f.name: tar.extractfile(f).read() for f in tar if f.isfile()}
        r = json.loads(files.pop("out/report.json"))
        producer, expected = PLAN[k][:2]
        check(r["expected"] == r["observed"] == expected and r["id"] == k and r["sources"] == sources
              and r["status"] == "proof-control-only" and r["witness"] == "witness_" + producer
              and files["out/witness.json"] == wires[producer] and "out/factor.json" in files
              and {"out/" + f: h for f, h in r["files"].items()} == {f: sha(v) for f, v in files.items()}, k)
        passed += expected == "pass"
    check(passed == 8, "admission count")


def main():
    stage = sys.argv[1]
    check(stage in ("witness", "proof"), stage)
    folder = HERE / "records/serial"
    dest = folder / (stage + ".json.xz")
    rows = collect(stage, Path(sys.argv[2])) if len(sys.argv) == 3 else json.loads(lzma.decompress(dest.read_bytes()))
    if stage == "witness":
        check_witness(rows)
        print("All 13 Rust controls passed. All 11 emitted witnesses match the registered cut and metric counts.")
    else:
        check_proofs(rows, json.loads(lzma.decompress((folder / "witness.json.xz").read_bytes())))
        print("The 42 proof controls gave eight passes and 34 rejections for their registered reasons.")
    if len(sys.argv) == 3:
        with lzma.open(dest, "xt", preset=4) as output:
            json.dump(rows, output, sort_keys=True)


if __name__ == "__main__":
    main()
