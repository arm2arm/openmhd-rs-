"""Read-only receipt checks and signed particle-load contrasts."""

from hashlib import sha256
import json
from pathlib import Path

from long_work import PARENT, reduce_case
from power import near, require

HERE = PARENT/"long"
SHORT = PARENT/"short"
REV = "744779848afa8f3921a1a7d98b8e6fb66d5c2b4d"
IMAGE = "aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7"
COMMON = [HERE/"planar.py", HERE/"long_work.py", PARENT/"power.py",
          SHORT/"probe.py", SHORT/"slab.py"]


def verified_file(folder, name, record):
    body = (folder/(name+".txt")).read_bytes()
    require(record["return_code"] == 0 and sha256(body).hexdigest() == record["archived_sha256"],
            name)
    require(record["trailing_lfs_removed"] >= 0, name)
    require(sha256(body+b"\n"*record["trailing_lfs_removed"]).hexdigest()
            == record["output_sha256"], name)
    return body


def source(folder, name):
    return verified_file(folder, name,
                         json.loads((folder/"provenance.json").read_bytes())["runs"][name])


def replay(a, b):
    if isinstance(a, dict):
        require(a.keys() == b.keys(), "schema")
        for key in a:
            replay(a[key], b[key])
    elif isinstance(a, list):
        require(len(a) == len(b), "length")
        for x,y in zip(a,b):
            replay(x,y)
    elif isinstance(a, float):
        near(a, b, "reader arithmetic", 1e-14)
    else:
        require(a == b, "identity")


def audit():
    common = {f.name:f.read_bytes() for f in COMMON}
    cases = {}
    names = set()
    for folder in (HERE/"controls", HERE/"rows"):
        meta = json.loads((folder/"provenance.json").read_bytes())
        tests = folder.name == "controls"
        require(meta["revision"] == REV and len(meta["runs"]) == (7 if tests else 4), "release")
        for tag,r in meta["runs"].items():
            require(r["name"] not in names and r["image_sha256"] == IMAGE, tag)
            names.add(r["name"])
            require(r["cpu"] == r["threads"] == 1 and r["memory"] == "1Gi", tag)
            data = verified_file(folder, tag, r)
            files = common.copy()
            args = ["timeout", "300", "python3", "-B"]
            if tests:
                args.extend(["test_long.py", "Long.test_"+tag, "-v"])
                files["test_long.py"] = (HERE/"test_long.py").read_bytes()
                require(("test_"+tag+" ").encode() in data and b"Ran 1 test" in data
                        and data.rstrip().endswith(b"OK"), tag)
            else:
                n,d = map(int, tag[1:].split("d"))
                args.extend(["long_work.py", str(n), str(d)])
                files["trace.txt"] = source(SHORT/("sparse" if d == 3 else "dense"), tag)
                if d == 3:
                    files["previous.txt"] = source(PARENT/"rows", f"tree-guide-{n}-4")
                result = json.loads(data)
                replay(result, json.loads(json.dumps(reduce_case(files["trace.txt"].decode(), n, d,
                                           files.get("previous.txt", b"").decode()), allow_nan=False)))
                cases[n,d] = result
            require(args == r["args"], tag)
            require({k:sha256(v).hexdigest() for k,v in files.items()} == r["inputs"], tag)
    changes = {}
    for n in (3,6):
        a,b = cases[n,3],cases[n,15]
        require(a["header"]["tag"] == b["header"]["tag"], "gas digest")
        changes[n] = {}
        for key in ("lg", "lx"):
            left,right = a["totals"][key], b["totals"][key]
            change = {k:right["terms"][k]-v for k,v in left["terms"].items()}
            change["defect"] = right["defect"]-left["defect"]
            changes[n][key] = change
    return changes


if __name__ == "__main__":
    print(json.dumps(audit(), sort_keys=True, indent=2, allow_nan=False))
