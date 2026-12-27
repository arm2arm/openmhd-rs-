"""Archive and verify measurement files from completed REANA references.

Run 'python3 records.py FAMILY' to read a sealed archive, or append the
download tree for first collection. Never launch, rerun or infer a missing
observation. This is postprocessing, not a candidate comparison.
"""

from collections import Counter
from decimal import Decimal
from fractions import Fraction
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile


HERE = Path(__file__).resolve().parent
GRID_RETRY = "stale-chart-sha256"
GRID_PACKET = "2fa946ab8143f059b36ec6a77297e4d84c4fce1dfa8243f261185b359c34da79"
FAMILIES = {
    "kernel": ("auxiliary", "om-aux-6e718766-", 137),
    "grid": ("auxiliary", "om-aux-6e718766-", 33),
    "B-FIT": ("fit", "om-fit-4b4a48cd-", 225),
    "B-ADJOINT": ("fit", "om-fit-4b4a48cd-", 10),
}
PINS = {
    "auxiliary": "6e7187668233fd867746b77c903a5eb3245a0250e50dc99b65e09fab2b16a754",
    "fit": "4b4a48cd01d5ed91272d2bdf36b4d6ba0e5925c0d01897bceeb4fc05737f1400",
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def inventory(family):
    packet, _, count = FAMILIES[family]
    path = HERE / packet
    require(sha((path / "SHA256SUMS").read_bytes()) == PINS[packet], "inventory")
    for item in (path / "SHA256SUMS").read_text().splitlines():
        digest, name = item.split("  ")
        require(sha((path / name).read_bytes()) == digest, name)
    if packet == "fit":
        cases = read(path / "cases.json")
        selected = {k: v for k, v in cases.items() if v["family"] == family}
    else:
        phases = {j["case"]: j for j in read(path / "v1/plan.json")["jobs"]}
        selected = {}
        for raw in (path / "v1/cases.jsonl").read_bytes().splitlines(keepends=True):
            obj = json.loads(raw)
            name = obj["id"]
            require(sha(raw) == phases[name]["case_sha256"], name)
            if phases[name]["phase"] == family:
                selected[name] = {**obj, "input_hash": sha(raw)}
    require(len(selected) == count, "case inventory")
    return selected


def read_tar(path):
    with tarfile.open(path, "r:xz") as archive:
        data = {}
        for member in archive:
            if not member.isdir():
                require(member.isfile() and member.name not in data, "duplicate or invalid entry")
                data[member.name] = archive.extractfile(member).read()
        return data


def workflow_name(family, case):
    if family == "grid" and case == GRID_RETRY:
        return "om-aux-rescue-6e718766-" + case
    return FAMILIES[family][1] + case.lower()


def collect(family, root, names):
    packet, prefix, _ = FAMILIES[family]
    files = {}
    for case in names:
        directory = root / case
        if family == "grid" and case == GRID_RETRY:
            directory = root.parent / "aux-rescue" / case
            for key in ("reana.yaml", "packet.txz"):
                require((directory / key).read_bytes() == (root / case / key).read_bytes(),
                        "changed stalled submission " + key)
            require(sha((directory / "packet.txz").read_bytes()) == GRID_PACKET, "retry packet")
        out = directory / "out"
        status, = read(directory / "status.last")
        require(status["name"] == workflow_name(family, case) and str(status["run_number"]) == "1"
                and status["status"] == "finished", case)
        require((directory / "intent").read_text().strip() == status["name"], case)
        files[case + "/receipt"] = raw = (out / "receipt").read_bytes()
        require(raw.rstrip().endswith(b"complete"), case)
        proof = (out / "verified").read_text().strip()
        require(proof + "  " in raw.decode(), case)
        if packet == "fit" and case != "preflight":
            archive = out / "results.txz"
            require(sha(archive.read_bytes()) == proof, case)
            data = read_tar(archive)
            require(set(data) == {"outputs/" + k + ".json" for k in ("input", "reference", "result")}, case)
            for k, value in data.items():
                files[case + "/" + k.split("/")[1]] = value
        else:
            filename = (case if case in ("preflight", "reducer-check") else "reference") + ".json"
            files[case + "/" + filename] = payload = (out / filename).read_bytes()
            require(sha(payload) == proof, case)
            if packet == "auxiliary":
                files[case + "/provenance.json"] = (out / "provenance.json").read_bytes()
    return files


def verify(family, files, cases):
    packet, prefix, _ = FAMILIES[family]
    pilot = files["preflight/preflight.json"]
    info = json.loads(pilot)
    if packet == "auxiliary":
        require(info["passed"] and info["packet_sha256"] == PINS[packet], "import preflight")
        words = {r["id"]: r["keys"] for r in map(json.loads,
                 (HERE / packet / "v1/words.jsonl").read_bytes().splitlines())}
        control = files["reducer-check/reducer-check.json"]
        result = json.loads(control)
        plan = read(HERE / packet / "v1/plan.json")
        require(result == {**info, "preflight_sha256": sha(pilot),
                           "checks": plan["reducer-check"]["checks"]}, "reducer prerequisite")
        require(info["literal_review_sha256"] == sha((HERE / packet / "literal-review.json").read_bytes()),
                "literal approval")
    else:
        require(info["manifest"] == PINS[packet] and info["backend"] == "python"
                and info["mpmath"] == "1.3.0", "runtime")
    index = {}
    for case, expected in cases.items():
        name = workflow_name(family, case) + ".1"
        receipt = files[case + "/receipt"]
        require(receipt.rstrip().endswith(b"complete"), name)
        payload = files[case + "/reference.json"]
        data = json.loads(payload)
        if packet == "fit":
            raw = files[case + "/input.json"]
            inp = json.loads(raw)
            result = json.loads(files[case + "/result.json"])
            require(inp == {"case": case, "record": expected, "preflight": info,
                            "receipt_sha256": sha(pilot)}, name)
            require(result == {"case": case, "reference_sha256": sha(payload),
                               "input_sha256": sha(raw), "verdict": expected["expect"],
                               "status": "reference-only"}, name)
            require(data["verdict"] == expected["expect"], name)
            if family == "B-ADJOINT":
                projection = data.get("projection", data)
                diagonal = projection["diagonal"]
                H = projection["H"]
                require(len(H) == len(diagonal) and all(
                    len(row) == len(H) and row[i] == diagonal[i] for i, row in enumerate(H)), name)
                if case.startswith("adjoint-"):
                    n = 3 * len(data["ids"])
                    require(len(H) == n and projection["active"] == list(range(n))
                            and not projection["fixed"] and not projection["near"]
                            and projection["verdict"] == "admissible", name)
                    for pair in ("C_pair", "G_pair"):
                        require(data[pair]["lhs"] == data[pair]["rhs"], name)
                    budget = data["B9"]
                    difference = abs(Fraction(budget["derivative"]) - Fraction(budget["predicted"]))
                    require(difference <= Fraction(budget["scale"]) / 10**12, name)
                else:
                    require(projection["fixed"] == ([2] if case.endswith(("-zero", "-bad-rhs")) else [])
                            and projection["near"] == ([2] if case.endswith("-near") else []), name)
            if case.startswith("fit-"):
                attempt, = data["attempts"]
                require((attempt["rings"], attempt["radius"], attempt["audit"]["verdict"])
                        == (2, 4, "admissible") and data["verdict"] == "map", name)
                require(data["literal"] == expected["literal"] and data["target"] == expected["target"], name)
                for stage in ("constraint", "fit"):
                    qr = attempt["audit"][stage]
                    if qr is not None:
                        require(qr["verdict"] == "admissible" and Decimal(qr["kappa_F"][1]) <= Decimal("1e8")
                                and min(Decimal(r[0]) for r in qr["rho"]) >= Decimal("1e-10"), name)
                if case.endswith("-reverse"):
                    peer = case.removesuffix("-reverse") + "-given/reference.json"
                    require(payload == files[peer], name + " order changed")
        else:
            raw = files[case + "/provenance.json"]
            provenance = json.loads(raw)
            require(provenance["packet_sha256"] == PINS[packet]
                    and provenance["literal_review_sha256"] == info["literal_review_sha256"]
                    and provenance["preflight_sha256"] == sha(pilot)
                    and provenance["reducer_check_sha256"] == sha(control), name)
            if family == "grid":
                require(provenance["kernel_review_sha256"] ==
                        sha((HERE / packet / "kernel-review.json").read_bytes()), name)
            require(data["scope"] == "exact reference only" and data["id"] == case and
                    data["outcome"] == expected["expect"] and data["case_sha256"] == expected["input_hash"]
                    and data["registration_sha256"] == sha((HERE / packet / "v1/registration.json").read_bytes()), name)
            for buf, label in ((raw, "provenance.json"), (payload, "reference.json")):
                require(sha(buf) + "  " + label in receipt.decode(), name)
            if expected["kind"] == "deposit":
                dep = data["data"]
                require([w["key"] for w in dep["words"]] == words[case], name)
                require(Fraction(dep["D"]) > 0 and
                        all(Fraction(dep["N"][j]) == 0 and Fraction(dep["S"][j]) > 0
                            for j in dep["walls"]), name)
                for i, word in enumerate(dep["words"]):
                    for j in dep["walls"]:
                        pair = dep["words"][word["partners"][j]]
                        require(pair["partners"][j] == i and word["w"] == pair["w"]
                                and Fraction(word["r"][j]) == -Fraction(pair["r"][j])
                                and Fraction(word["v"][j]) == -Fraction(pair["v"][j]), name)
                if case == "center-000":
                    require((dep["D"], dep["N"], dep["S"], len(dep["words"])) ==
                            ("1", ["0"] * 3, ["1", "2", "3"], 64), name)
            if expected["kind"] == "jets":
                jets = data["data"]["jets"]
                require(len(jets) == 24 and all(Fraction(j["value"]) == 0 for j in jets
                                               if j["odd_walls"]), name)
        index[name] = [expected["expect"], sha(payload), sha(receipt)]
    return index


def main():
    label = sys.argv[1]
    family = "grid" if label == "grid-pending" else label
    packet = FAMILIES[family][0]
    cases = inventory(family)
    if label == "grid-pending":
        # A separate, explicitly incomplete snapshot. The 'grid' path
        # always requires the original 33-case inventory.
        cases.pop("stale-chart-sha256")
        require(len(cases) == 32, "unexpected pending grid inventory")
    pre = ["preflight"] + (["reducer-check"] if packet == "auxiliary" else [])
    directory = HERE / "records"
    archive = directory / (label + ".tar.xz")
    index = directory / (label + ".json")
    if len(sys.argv) == 3:
        files = collect(family, Path(sys.argv[2]), pre + list(cases))
        rows = verify(family, files, cases)
        directory.mkdir(exist_ok=True)
        require(not index.exists() and not archive.exists(), "preserve previous archive")
        with tarfile.open(archive, "x:xz", preset=4) as output:
            for name, raw in sorted(files.items()):
                entry = tarfile.TarInfo(name)
                entry.size = len(raw)
                output.addfile(entry, io.BytesIO(raw))
        with index.open("x") as f:
            json.dump(dict(archive_sha256=sha(archive.read_bytes()), cases=rows), f, indent=2)
            f.write("\n")
    record = read(index)
    require(sha(archive.read_bytes()) == record["archive_sha256"], family)
    rows = verify(family, read_tar(archive), cases)
    require(rows == record["cases"], family)
    totals = Counter(v[0] for v in rows.values())
    for key in sorted(totals):
        print(f"| {label} | {key} | {totals[key]} |")


if __name__ == "__main__":
    main()
