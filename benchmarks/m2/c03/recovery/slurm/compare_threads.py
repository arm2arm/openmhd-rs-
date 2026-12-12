"""Reconcile an independently reviewed Newton run with the registered REANA endpoint."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path


def require(condition, label):
    if not condition:
        raise ValueError(label)


def compare(campaign):
    def read(name):
        return json.loads((campaign / name).read_bytes())

    key = "rec-vortex-n64-rigid"
    newton = read("newton-rigid64.json")
    row = read(key + "/endpoint.json")
    case = row["case"]
    require(not newton["registered_row"] and case["threads"] == 8 and case["n"] == 64
            and case["name"] == key and case["source"].startswith(campaign.name)
            and newton["case"] == dict(case, name=newton["case"]["name"], threads=32),
            "mismatched release or case")
    require(row["uuid"] == read(key + "/state/result.json")["uuid"], "workflow identity")
    streams = {}
    for i, label in enumerate(("initial", "trace")):
        path = campaign / key / "state/outputs" / (label + ".gz")
        raw = newton["payloads"][label]
        with gzip.open(path, "rb") as stream:
            header = stream.readline()
            words = header.decode().split()
            require(words[3] == "8", "REANA thread count")
            words[3] = "32"
            require(" ".join(words) == raw["header"], "unexpected native header")
            whole = hashlib.sha256(header)
            body = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024**2), b""):
                whole.update(chunk)
                body.update(chunk)
        require(whole.hexdigest() == row["commands"][i]["stdout"], "changed REANA stream")
        streams[label] = dict(reana=body.hexdigest(), newton=raw["sha256"],
                              identical=body.hexdigest() == raw["sha256"])
    left, right = newton["segments"], row["segments"]
    require(left and right, "missing checkpoints")
    return dict(job=newton["job"], uuid=row["uuid"], build=case["binary_sha256"], streams=streams,
                checkpoint_matches=[a["checkpoint"] == b["checkpoint"] for a, b in zip(left, right)],
                checkpoint_count_equal=len(left) == len(right),
                accuracy_equal=newton["measurement"]["reference_accuracy"] == row["measurement"]["reference_accuracy"],
                stage_diagnostics_equal=newton["physical"]["stages"] == row["physical"]["stages"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.campaign), indent=2, allow_nan=False))
