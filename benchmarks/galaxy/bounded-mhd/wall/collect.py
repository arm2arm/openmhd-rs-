"""Reduce downloaded wall reference outputs. No candidate solver is used."""

from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
DIGEST = "c0c7e921eebd1f78800d884e496365e6e6d7b08d44d051f8d9fb8cd33024d143"
CASES = "53a2e366ac6278fb57b97dffcd9a9e289146d9f18928a8a178452eb3c35b3a19"
REFERENCE_HASH = "96c43c45438a8eaa8eeb258f81cb674043cd0463653df927520d5cb7e7587bf5"
RECEIPT_HASH = "35dfcca16d67865a4ddc3fe88e78a7457618f58bb18dd0db98f37bbf98a9ad68"
PREFIX = "om-wall-" + DIGEST[:8] + "-"
SIGN = {
    "gas-edge": ["--+", "-+-", "--+", "---", "---", "---"],
    "mixed-edge": ["-+-", "-++", "---", "-+-", "-+-", "--+"],
}
NORMALS = ("xm", "xp", "ym", "yp", "zm", "zp")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def fetch(root, name):
    path = root / name
    require((path / "intent").read_text().strip() == PREFIX + name, name)
    require(sha256((path / "packet.txz").read_bytes()).hexdigest() == DIGEST, name)
    status = json.loads((path / "status.last").read_bytes())
    require(len(status) == 1 and status[0]["name"] == PREFIX + name
            and str(status[0]["run_number"]) == "1" and status[0]["status"] == "finished", name)
    receipt = (path / "out" / "receipt").read_bytes()
    lines = receipt.decode().splitlines()
    require(lines[1:3] == [DIGEST + "  packet.txz", "case " + name] and lines[-1] == "status 0", name)
    progress = (path / "out" / "progress").read_bytes()
    lines = progress.decode().splitlines()
    require(lines[:4] == [k + ": OK" for k in (
        "incidents.jsonl", "reference.py", "inputs.py", "REVIEW_INPUTS.md")], name)
    return lines[-1], [name, sha256(receipt).hexdigest(), sha256(progress).hexdigest()]


def check(rows, expected):
    counts = Counter()
    signs = Counter()
    require(len(rows) == len(expected) == len({r["case"] for r in expected}) == 252, "inventory")
    for record, incident in zip(rows, expected):
        name = incident["case"]
        branch = incident["branch"]
        require((name, branch) == (record["case"], record["branch"]), name)
        keys = {"a", "vacuum", "threshold_distance"}
        if branch not in ("threshold", "vacuum"):
            keys.update(("p", "rho", "traction"))
        require(set(record) == keys | {"case", "branch"}, name)
        require(all(isinstance(record[k], str) for k in keys), name)
        values = {k: Decimal(record[k]) for k in keys}
        require(all(v.is_finite() for v in values.values()) and values["vacuum"] > 0, name)
        delta = values["threshold_distance"]
        if branch == "threshold":
            family, normal, boost = name.rsplit("-", 2)
            predicted = SIGN[family][NORMALS.index(normal)][int(boost)]
            require(delta != 0 and ("+" if delta > 0 else "-") == predicted, name)
            signs[predicted] += 1
        elif branch == "vacuum":
            require(delta < 0, name)
        else:
            require(delta > 0 and min(values[k] for k in ("p", "rho", "traction")) > 0, name)
            a, rho = values["a"], values["rho"]
            require({"contact": a == 0 and rho == 1, "fan": a < 0 and rho < 1,
                     "shock": a > 0 and 1 < rho < 4}[branch], name)
        counts[branch] += 1
    require(counts == dict(contact=18, fan=90, shock=72, threshold=36, vacuum=36), "branches")
    require(signs == {"+": 9, "-": 27}, "edge signs")
    return counts, signs


def main():
    source = (HERE / "incidents.jsonl").read_bytes()
    require(sha256(source).hexdigest() == CASES, "changed incidents")
    inputs = [json.loads(row) for row in source.splitlines()]
    target = HERE / "references.jsonl"
    log = HERE / "receipts.jsonl"
    if len(sys.argv) == 2:
        root = Path(sys.argv[1])
        pre, receipt = fetch(root, "preflight")
        require(pre == "PREFLIGHT OK", "preflight")
        records = [fetch(root, case["case"]) for case in inputs]
        check([json.loads(r) for r, _ in records], inputs)
        require(not target.exists() and not log.exists(), "preserve existing archive")
        with target.open("x", encoding="ascii") as output, log.open("x", encoding="ascii") as audit:
            print(json.dumps(receipt), file=audit)
            for raw, hashes in records:
                print(raw, file=output)
                print(json.dumps(hashes), file=audit)
    require(sha256(target.read_bytes()).hexdigest() == REFERENCE_HASH, "changed reference archive")
    require(sha256(log.read_bytes()).hexdigest() == RECEIPT_HASH, "changed receipt archive")
    hashes = [json.loads(row) for row in log.read_bytes().splitlines()]
    require([row[0] for row in hashes] == ["preflight"] + [r["case"] for r in inputs], "receipts")
    require(all(len(row) == 3 and all(len(bytes.fromhex(d)) == 32 for d in row[1:])
                for row in hashes), "malformed hashes")
    counts, signs = check([json.loads(row) for row in target.read_bytes().splitlines()], inputs)
    print("| Contacts | Fans | Shocks | Vacuum gaps | Thresholds | Positive edge distances | Negative |")
    print("|---:|---:|---:|---:|---:|---:|---:|")
    print("| " + " | ".join(str(counts[k]) for k in ("contact", "fan", "shock", "vacuum", "threshold"))
          + f" | {signs['+']} | {signs['-']} |")


if __name__ == "__main__":
    main()
