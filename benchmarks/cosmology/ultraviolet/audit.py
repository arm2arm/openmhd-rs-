"""Resume only the independent reader on a finished REANA MPI workspace."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import audit_volume as reader


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def main(config, module, expected):
    for filename, checksum in [("plan.json", config), ("audit_volume.py", module),
                               ("audit.py", expected)]:
        reader.require(digest(filename) == checksum, filename)
    plan = json.loads(Path("plan.json").read_bytes())
    for name, value in plan["inputs"].items():
        reader.require(digest(name) == value, name)
    reader.require(digest("parent.bin") == plan["parent.bin"]["sha256"], "parent")
    reader.require(digest("solver") == plan["binary"]["raw"], "solver")
    n = plan["ranks"]
    text = Path("progress").read_text()
    ranks = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
    reader.require(sorted(int(i) for i, _ in ranks) == list(range(n))
                   and len({pid for _, pid in ranks}) == n and "STOPPED" not in text, "MPI solver")
    data = reader.inspect(plan, Path("box"), text)
    result = dict(plan=plan, plan_sha256=config, passed=True, progress=digest("progress"),
                  volume=data, reader=module, analysis=expected)
    Path("audit.json").write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n")
    print("Verified", digest("audit.json"), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
