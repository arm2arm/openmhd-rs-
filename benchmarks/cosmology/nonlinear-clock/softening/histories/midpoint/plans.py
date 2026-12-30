"""Prepare the frozen cases using the earlier archived command, bytes and trace digests."""
import argparse
from copy import deepcopy
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/"link-traces"
sys.path.insert(0, str(OLD))
from stage import digest, encode
from trial import DIVISORS


def plans():
    original = json.loads((OLD/"windows.json").read_bytes())
    for key, factor in DIVISORS.items():
        previous = "s2-joint" if key == "joint" else "s2-fine"
        record = original[previous]
        plan = deepcopy(record["plan"])
        plan["key"] = key
        plan["command"][6] = str(.00125/factor)
        plan["originals"] = {"particles-0000.csv": plan["initial"]}
        plan["sparse"] = {}
        if key in ("refresh", "joint"):
            report = json.loads(record["progress"])
            packet = (OLD/"traces"/(previous+".json.gz")).read_bytes()
            if digest(packet) != report["trace"]:
                raise ValueError("previous trace digest")
            data = json.loads(gzip.decompress(packet))
            plan["originals"] = report["files"]
            plan["sparse"] = {name: digest(raw.encode()) for name, raw in data.items()}
        yield key, plan


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    opt = cli.parse_args()
    opt.folder.mkdir(parents=True, exist_ok=False)
    for name, spec in plans():
        (opt.folder/(name+".json")).write_bytes(encode(spec))
