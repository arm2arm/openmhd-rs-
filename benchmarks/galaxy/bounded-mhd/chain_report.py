"""Verify the stored two-factor controls against the original compiled witnesses."""
from decimal import Decimal
import io
import json
import lzma
from pathlib import Path
import sys
import tarfile

from witness_report import HERE, check, check_witness, content, hashed, read_case, sha


ARCHIVE = HERE / "records/serial"
SOURCE = HERE / "fit-chain"
PLAN = json.loads((SOURCE / "controls.json").read_bytes())
FILES = ("chain.py", "inputs.py", "controls.py", "graphs.json", "controls.json",
         "../fit-proof/qr_proof.py")
CUTS = {"scalar": (1029, 15), "vector": (2117, 92), "interior": (0, 317), "thin": (0, 317)}


def verify(rows):
    witness = (ARCHIVE / "witness.json.xz").read_bytes()
    check(sha(witness) == "7b7db8824444c1a1f0cd878db622c5d4e0395c470017c2ddc99d3dd6109bcea5", "compiled inputs")
    original = json.loads(lzma.decompress(witness))
    wires = check_witness(original)
    hashes = {key: sha((SOURCE / key).read_bytes()) for key in FILES}
    check(len(PLAN) == 9 and set(rows) == {"preflight", *PLAN}, "inventory")
    pilot = rows["preflight"]
    check(max(row["ended"] for row in original.values()) <= pilot["started"], "input chronology")
    clean = {}
    for key, row in rows.items():
        lines = row["receipt"].splitlines()
        script = row["script"].splitlines()
        check(row["name"] == "om-chain-14f3af0-" + key and row["started"] <= row["ended"]
              and lines[4] == "4294967296" and lines[-1] == "complete", key)
        hashed(row["script"].encode(), "execute.sh", lines)
        hashed(witness, "records/serial/witness.json.xz", lines)
        for f, h in hashes.items():
            path = (SOURCE / f).resolve().relative_to(HERE.resolve()).as_posix()
            check(h + "  " + path in lines, key + " " + path)
        if key == "preflight":
            check("import only 9" in lines and "results.txz" not in row, key)
            continue
        check(pilot["ended"] <= row["started"] and lines.count("status 0") == 1, key)
        hashed(pilot["receipt"].encode(), "pilot", lines)
        invocation = f"python3 -B controls.py {key} ../records/serial/witness.json.xz out || rc=$?"
        check([s for s in script if s.startswith("python3 ")] == ["python3 -V", invocation], key)
        raw = content(row, "results.txz")
        hashed(raw, "results.txz", lines)
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:xz") as tar:
            check(len(set(tar.getnames())) == len(tar.getnames())
                  and all((f.name == "out" and f.isdir()) or
                          (f.isfile() and f.name.startswith("out/")) for f in tar), key)
            files = {f.name[4:]: tar.extractfile(f).read() for f in tar if f.isfile()}
        r = json.loads(files.pop("report.json"))
        case, expected = PLAN[key]
        verdict = "rank-ratio" if case == "thin" else "admissible"
        check(r["expected"] == r["observed"] == expected and r["case"] == case and r["id"] == key
              and r["status"] == "chain-control-only" and r["verdict"] == verdict
              and r["sources"] == hashes and r["files"] == {k: sha(v) for k, v in files.items()}, key)
        first, second = CUTS[case]
        producers = [case + "_constraints", case + "_reduced"] if first else [case]
        required = {"inputs.json", "audit.json"}
        for producer in producers:
            path = producer + ".json"
            required.add(path)
            check(files[path] == wires[producer], producer)
        if case != key:
            required.add("changed-constraint.json" if key.startswith("z-") else "changed-design.json")
        check(set(files) == required, key + " files")
        pair = files["inputs.json"], files["audit.json"]
        check(clean.setdefault(case, pair) == pair, key + " differing baseline")
        audit = json.loads(pair[1])
        a, b = audit["constraint"], audit["fit"]
        check((a is None if not first else a["verdict"] == "admissible" and len(a["proof"]) == first)
              and len(b["proof"]) == second and audit["verdict"] == b["verdict"] == verdict, key)
        if case == "thin":
            lo, hi = map(Decimal, b["rho"][-1])
            check(b["pivots"] == [0, 2, 1, 7, 6, 5, 3, 9, 4, 8] and Decimal(b["proof"]["R.9.9"][0]) > 0
                  and 0 < lo <= hi < Decimal("1e-10") and Decimal(b["kappa_F"][0]) > 10**8, key)
    check(set(clean) == set(CUTS) and sum(k == c and e == "pass" for k, (c, e) in PLAN.items()) == 4,
          "baseline inventory")


def main():
    dest = ARCHIVE / "chain.json.xz"
    if len(sys.argv) == 2:
        base = Path(sys.argv[1])
        rows = {k: read_case(base / k, "execute.sh", [] if k == "preflight" else ["results.txz"])
                for k in ["preflight", *PLAN]}
        verify(rows)
        with lzma.open(dest, "xt", preset=4) as output:
            json.dump(rows, output, sort_keys=True)
    check(len(sys.argv) in (1, 2), "usage: chain_report.py [download root]")
    verify(json.loads(lzma.decompress(dest.read_bytes())))
    print("All four weighted baselines matched. All five altered inputs failed for their registered reasons.")


if __name__ == "__main__":
    main()
