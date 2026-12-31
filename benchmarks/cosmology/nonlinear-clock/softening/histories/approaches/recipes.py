"""Construct both matched epochs with the original input and endpoint hashes."""
from copy import deepcopy
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/"link-traces"
MID = HERE.parent/"midpoint"
sys.path.insert(0, str(OLD))
from stage import digest, encode
from crossing import DIV


def plans():
    original = json.loads((OLD/"windows.json").read_bytes())
    middle = json.loads((MID/"baselines.json").read_bytes())
    actual = json.loads(middle["refresh"]["progress"])
    refs = json.loads((MID/"interventions.json").read_bytes())
    for epoch in ("s1", "s2"):
        previous = epoch+"-fine"
        record = original[previous]
        for tag, factor in DIV.items():
            name = epoch+"-"+tag
            plan = deepcopy(record["plan"])
            plan["key"] = name
            plan["command"][6] = str(.00125/factor)
            plan["originals"] = {"particles-0000.csv": plan["initial"]}
            plan["sparse"] = {}
            if epoch == "s2" and factor == 1:
                plan["middle"] = actual["midpoint"]
            if tag == "refresh":
                report = json.loads(record["progress"])
                packet = (OLD/"traces"/(previous+".json.gz")).read_bytes()
                if digest(packet) != report["trace"]:
                    raise ValueError("previous trace digest")
                data = json.loads(gzip.decompress(packet))
                plan["originals"] = report["files"]
                plan["sparse"] = {f: digest(raw.encode()) for f, raw in data.items()}
            if epoch == "s2" and factor != 1:
                report = json.loads(refs[tag]["progress"])
                plan["originals"] = report["files"]
                plan["middle"] = report["midpoint"]
            yield name, plan


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=False)
    for name, plan in plans():
        (folder/(name+".json")).write_bytes(encode(plan))
