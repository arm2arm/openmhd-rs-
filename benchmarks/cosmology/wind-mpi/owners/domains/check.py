"""Replay the placements, native checkpoint hashes and recorded MPI costs."""
import argparse
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
RECORDS = HERE/"evidence"
SCRIPTS = HERE.parents[4]/"scripts"
sys.path.insert(0, str(SCRIPTS))
import cosmic_profile
sys.path.insert(0, str(HERE.parent/"single-pass"))
import compare_passes as old
from compare_passes import field, require, sha, v

REV = "e20133afc"
SOLVER = "e1e5163257b28cd760eb44ddf0c9a25edaed6790b3dcaa9a615465f34ebf92c9"
MPI = "8a311d773305e02e310380531e8c11b4a420df5952b31dca7cfad22ee4933095"


def controls():
    doc = json.loads((HERE/"controls.json").read_bytes())
    reader = SCRIPTS/"cosmic_profile.py"
    tests = SCRIPTS/"test_cosmic_profile.py"
    names = re.findall(r"def test_(\w+)\(", tests.read_text())
    require(len(names) == 5 and set(names) == set(doc["runs"]), "control inventory")
    for key, row in doc["runs"].items():
        revision = doc["revision"]
        name = "om26-c3domtest30"+revision[:8]+"-"+key.replace("_", "-")+".1"
        args = ["python3", "-B", tests.name, "Placement.test_"+key, "-v"]
        text = v.verify_receipt(dict(row, source=revision), "3daf2d2fa", name, args, 1, "1Gi")
        require("Ran 1 test" in text and text.rstrip().endswith("OK") and
                row["inputs"] == {p.name: sha(p.read_bytes()) for p in (reader, tests)}, key)
    row = json.loads((RECORDS/"mixed.json").read_bytes())
    name = "om26-c3dom30"+REV[:8]+"mixed-test.1"
    text = v.verify_receipt(dict(row, source=REV), REV, name, ["python3", "-B", "mixed.py"], 2, "2Gi")
    require(text.strip() == "verified mixed profile refusal" and
            row["inputs"] == {"solver": SOLVER, "mpi.tar": MPI,
                              "mixed.py": sha((HERE/"mixed.py").read_bytes())}, "mixed modes")
    return len(names)+1


def report(small):
    result = dict(controls=controls(), cases={})
    doc = json.loads((RECORDS/"runs.json").read_bytes())
    expected = {"smallonce8", "bigonce4", "bigonce8", "resume8"}
    require(doc["revision"].startswith(REV) and doc["solver"] == SOLVER and
            (set(doc["runs"]) == expected or small and set(doc["runs"]) == {"smallonce8"}),
            "driver definition")
    before = {key: v.wind.unpack(old.base(key).read_bytes()) for key in doc["runs"]}
    recovered = old.recover(before, RECORDS)
    for key, record in doc["runs"].items():
        if small and key != "smallonce8":
            continue
        n = int(key[-1])
        name = "om26-c3dom30"+REV[:8]+key+"-test.1"
        args = ["timeout", "900", "python3", "-B", "execute_case.py", key]
        text = v.verify_receipt(dict(record, source=doc["revision"]), REV, name, args, n, "12Gi")
        phase = "small" if key == "smallonce8" else "large"
        previous = json.loads((old.RECORDS/(phase+".json")).read_bytes())["runs"][key]
        require(record["inputs"] == dict(previous["inputs"], solver=SOLVER) and
                record["inputs"]["mpi.tar"] == MPI and
                field(text, "COMMAND") == old.launch.command(key), "matched inputs")
        require(field(text, "BEFORE") == field(previous["progress"], "BEFORE"), "prior history")
        require(text.splitlines()[-1] == "verified "+key, "launcher")
        ranks = re.findall(rf"^SOURCE rank=(\d+) size={n} pid=\d+$", text, re.MULTILINE)
        require(sorted(map(int, ranks)) == list(range(n)), "source ranks")
        blob = recovered[key]
        require(f"OUTPUT {sha(blob)} {len(blob)}" in text, "packed archive")
        data = v.wind.unpack(blob)
        hashes = field(text, "FILES")
        require({k: sha(b) for k, b in data.items()} ==
                {k: b for k, b in hashes.items() if k.endswith(".tsv") or k == "restart.bin"},
                "raw files")
        require(hashes["a-0.010101.bin"] == hashes["restart.bin"], "checkpoint")
        for path, digest in field(previous["progress"], "FILES").items():
            if path != "history.tsv":
                require(hashes[path] == digest, "profile changed "+path)
        out = cosmic_profile.read(text)
        require(out["ranks"] == n and out["threads"] == [1]*n
                and out["balance"] == "CountedSinglePass" and out["peak_rank_bytes"], "layout")
        steps = 1 if key == "resume8" else 2
        a, b = [old.profiles(log, n, steps) for log in (text, previous["progress"])]
        for label in ("all", "source step", "source cells", "mass refresh", "wind pairs"):
            for value in ("sent_bytes", "peer_calls"):
                require(a[label][value] == b[label][value], label+" "+value)
        result["cases"][key] = dict(out, checkpoint=hashes["restart.bin"], steps=steps)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--small", action="store_true")
    print(json.dumps(report(parser.parse_args().small), indent=2, sort_keys=True, allow_nan=False))
