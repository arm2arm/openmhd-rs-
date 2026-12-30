"""Replay C3 measurements and, optionally, the independent C1 snapshot comparison."""
import argparse
from base64 import b64decode
import csv
import gzip
import json
import lzma
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import replay as rates
import cosmic_groups as g
from cosmic_groups import require
from replay import sha


def controls():
    doc = json.loads((HERE/"controls.json").read_bytes())
    # These archived workflows predate the two additional motion tags.
    # The host campaign verifies the updated reader separately.
    original = "05cde7b2c2fb8a115c3b793c8724f22da7eaa490fb872b86e4b28fdef9e21a41"
    tests = rates.SCRIPTS/"test_cosmic_groups.py"
    methods = re.findall(r"def test_(\w+)\(", tests.read_text())
    require(set(doc["runs"]) == set(methods) and len(methods) == 7, "control inventory")
    for key, job in doc["runs"].items():
        text = rates.authenticate(job)
        name = "om26-c3fof30"+doc["revision"][:8]+"-"+key.replace("_", "-")+".1"
        require(job["name"] == name and job["threads"] == job["cpu"] == 1 and
                job["memory"] == "1Gi" and "Ran 1 test" in text and text.rstrip().endswith("OK")
                and job["args"] == ["python3", "-B", tests.name, "Groups.test_"+key, "-v"]
                and job["inputs"] == {"cosmic_groups.py": original, tests.name: sha(tests.read_bytes())}, key)
    return len(methods)


def diff(a, b):
    rel = abs(a-b)/max(a, b) if a or b else 0.
    require(rel <= 1.e-11, "mass comparison")
    return rel


def case(name, path, reference):
    job = json.loads(path.read_bytes())[name]
    progress = rates.authenticate(job)
    blob = (path.parent/(name+".xz")).read_bytes()
    require(f"OUTPUT {sha(blob)} {len(blob)}" in progress and
            sha(blob) == reference["archive_sha256"], "snapshot archive")
    checkpoint = b64decode(json.loads(lzma.decompress(blob))["restart.bin"], validate=True)
    data = g.measure(checkpoint)
    end = reference["history"][-1]
    require(data["a"] == end["a"] and data["steps"] == end["step"]
            and data["all_rows"]["count"]["stars"] == end["stars"], "stellar epoch")
    error = max(diff(data["all_rows"]["mass"][species], end[ledger+"_msun"])
                for species, ledger in (("stars", "stellar"), ("gas", "gas"), ("bh", "bh")))
    return dict(job=job["name"], ledger_error=error, **data)


def compare(a, b):
    for k in ("a", "h", "box_mpc_h", "steps", "link_mpc_h", "min_dark", "largest_dark_group",
              "retained_dark"):
        require(a[k] == b[k], k)
    peak = 0.
    def inventories(x):
        return [x["all_rows"], x["outside"], x["unresolved"], *x["groups"]]
    for x, y in zip(inventories(a), inventories(b), strict=True):
        require(x.get("leader_dark_row") == y.get("leader_dark_row") and x["count"] == y["count"],
                "group identity or counts")
        peak = max(peak, diff(x["total"], y["total"]),
                   *(diff(x["mass"][s], y["mass"][s]) for s in x["mass"]))
    return peak


def sources():
    n = controls()
    ref = json.loads((HERE.parent/"results.json").read_bytes())["cases"]
    cases = {k: case(k, path, ref[k]) for k, path in rates.CATALOGUES.items()}
    comparisons = {b: compare(cases[a], cases[b]) for a, b in
                   (("cold1", "cold3"), ("large4", "large8"), ("large4", "resume8"))}
    return dict(controls=n, cases=cases, rank_comparison=comparisons)


def collapsed(folder):
    controls()
    original = HERE.parents[1]/"nonlinear-clock/softening/histories/full.json.gz"
    epoch = json.loads(gzip.decompress(original.read_bytes()))["epochs"][2]
    require(epoch["scale_factor"] == 1., "C1 endpoint")
    output = {}
    for key in ("eps020-coarse", "eps020-local"):
        path = folder/key/"particles-0003.csv"
        digest = sha(path.read_bytes())
        require(digest == epoch["snapshot_sha256"][key], "C1 snapshot")
        with path.open(newline="") as stream:
            rows = [(float(r["mass"]), tuple(float(r[k]) for k in "xyz"))
                    for r in csv.DictReader(stream)]
        require(len(rows) == 64**3, "C1 count")
        cat = g.catalogue(dict(dark=rows, gas=[], stars=[], bh=[]), 100.)
        sizes = [group["count"]["dark"] for group in cat["groups"]]
        ref = epoch["snapshots"][key]
        binned = {k: sum(b["low"] <= s < b["high"] for s in sizes)
                  for k, b in ref["bins"].items()}
        pairs = sum(n*(n-1)//2 for n in sizes)
        # total_groups includes singletons. Only the bins, pairs and particle count
        # apply the 64-member cut in the original C1 measurement.
        components = len(set(g.Neighbors(rows, 100.).labels))
        require(components == ref["total_groups"] and
                len(sizes) == sum(b["groups"] for b in ref["bins"].values())
                and sum(sizes) == ref["particles"]
                and pairs == ref["same_group_pairs"]
                and binned == {k: b["groups"] for k, b in ref["bins"].items()}, "C1 catalogue")
        output[key] = dict(sha256=digest, components=components, groups=len(sizes), bins=binned,
                           retained=sum(sizes), pairs=pairs, largest=max(sizes))
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--c1", type=Path, help="directory with the original full C1 snapshots")
    args = parser.parse_args()
    print(json.dumps(collapsed(args.c1) if args.c1 else sources(), sort_keys=True,
                     indent=2, allow_nan=False))
