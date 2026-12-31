"""Audit the recorded seed queries and reapply the G3 box comparison."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
G3 = HERE.parent / "stellar-mpi"
sys.path.insert(0, str(G3))
import compare as stellar

BOX = ("serial", "divided1", "divided2", "divided4")
PM = "mesh::slabs::tests::"
SITE = "cosmic::seed::tests::"
TESTS = {
    "specific": PM + "point_potentials_match_serial_even_with_empty_owners",
    "force": PM + "one_rank_repeats_the_serial_force_bits",
    "minimum": SITE + "periodic_minimum_and_ties",
    "malformed": SITE + "bad_row_rejected_on_every_rank",
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(raw):
    return sha256(raw).hexdigest()


def verify(folder):
    records = json.loads((folder / "receipts.json").read_text())
    require(set(records) == set(BOX) | set(TESTS), "case list")
    binaries = {}
    for case, r in records.items():
        group = "pm" if case in ("specific", "force") else ("site" if case in TESTS else case)
        source = {"pm": "322c6bcb", "site": "a6cd8db5"}.get(group, "68cf6402")
        require(r["source"].startswith(source), case + " revision")
        key = case if case in TESTS else "box"
        require(r["name"] == f"om26-seed30{source}{group}-{key}.1", case + " workflow")
        if case in TESTS:
            raw = r["progress"].encode()
            name = TESTS[case]
            args = ["timeout", "600", "./solver", "--exact", name, "--nocapture"]
            require(f"test {name} ... ok" in r["progress"] and "1 passed; 0 failed" in r["progress"],
                    case + " test")
            cpu, mem = 1, "3Gi"
        else:
            raw = (folder / f"{case}.txt").read_bytes()
            mode = case.rstrip("124")
            cpu, mem = int(case[len(mode):] or "1"), "6Gi"
            args = ["timeout", "900", "python3", "-B", "case.py", str(cpu), mode]
            require(r["inputs"]["case.py"] == digest((HERE / "case.py").read_bytes()), "wrapper")
            group = "box"
        require((r["args"], r["cpu"], r["memory"], r["threads"]) == (args, cpu, mem, 1),
                case + " command or resources")
        require(binaries.setdefault(group, r["inputs"]) == r["inputs"], case + " inputs")
        lines = r["receipt"].splitlines()
        for path, sha in r["inputs"].items():
            require(f"{sha}  {path}" in lines, case + " input " + path)
        require(lines[-2:] == ["status 0", f"{digest(raw)}  progress"] and
                digest(raw) == r["output_sha256"], case + " output")


def sites(path):
    rows = [json.loads(s[5:]) for s in path.read_text().splitlines() if s.startswith("SITE ")]
    require([r["step"] for r in rows] == [1, 2, 3], "site endpoints")
    for row in rows:
        xyz = row["position"]
        require(all(0 <= v < 1 for v in xyz), "position outside periodic cube")
        require(struct.pack("<3d", *xyz) == struct.pack("<3Q", *row["bits"]), "position bits")
    return rows


def replay():
    folder = HERE / "evidence"
    verify(folder)
    reference = sites(folder / "serial.txt")
    boxes = {}
    for name in BOX:
        require(sites(folder / f"{name}.txt") == reference, name + " site")
        boxes[name] = stellar.read(folder, name)
        require(boxes[name] == stellar.read(G3 / "evidence/rerun", name),
                name + " query changed G3 diagnostics")
    result = stellar.compare(boxes, control=stellar.read(G3 / "evidence/rerun", "plain"))
    require(not result["failures"], "G3 comparison")
    require(all(b > a for a, b in zip([0] + result["count"], result["count"])), "births")
    result["sites"] = reference
    result["box_sums_identical_to_serial"] = {
        case: boxes[case] == boxes["serial"] for case in BOX
    }
    return result


if __name__ == "__main__":
    print(json.dumps(replay(), sort_keys=True, indent=2, allow_nan=False))
