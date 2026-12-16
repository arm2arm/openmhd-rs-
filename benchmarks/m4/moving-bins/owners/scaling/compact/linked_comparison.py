"""Verify the paired solver against the previous solver on the same cores."""
from pathlib import Path
import hashlib
import json
import sys
import compare_checkpoints as check
import endpoint_rows as pairs


def read(folder, binary):
    def sha(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()
    result = dict(case=dict(mode="trial", side=4, ranks=4, workers=2), ranks=[],
                  binary=sha(binary), checkpoint=sha(folder/"checkpoint"))
    for i in range(4):
        stderr = (folder/f"rank-{i}.log").read_text().splitlines()
        stdout = (folder/f"rank-{i}.txt").read_text().splitlines()
        info, = [json.loads(v[8:]) for v in stderr if v.startswith("binding ")]
        rows = [s for s in stdout if s.startswith("TICK ")]
        diag = [s for s in stderr if s.startswith(("WINDOW ","LLOYD ","PREDICTED ","COST ","DIVB ","MEAN ","FIELD ","GAS ","FOLD ","BACKUP ","RESTORED ","WRITE ","SUPPORTS ","SWEEPS ","SYNCROWS ","DRIFT ","SCALAR ","PAIRING "))]
        check.require(len(rows) == 16 and rows[-1].split()[-1] == result["checkpoint"], "clock")
        result["ranks"].append(dict(trace=rows,diagnostics=diag,cpus=info["cpus"]))
    return result


root = Path(sys.argv[1])
control = read(root/"prior", Path("../motionrows-edd5d603e2/driver"))
trial = read(root/"trial", Path("driver"))
for l, r in zip(control["ranks"], trial["ranks"], strict=True):
    check.require(l["cpus"] == r["cpus"] and len(l["cpus"]) == 2, "affinity")
check.require(len({c for r in trial["ranks"] for c in r["cpus"]}) == 8, "overlap")
print("COUNTS", pairs.ledger(trial), flush=True)
for old,new in zip(control["ranks"], trial["ranks"],strict=True):
    for r in (old,new):
        line, = [s for s in r["diagnostics"] if s.startswith("COST ")]
        print(line,flush=True)
check.histories(pairs.equivalent(control,False),pairs.equivalent(trial,True))
count = check.compare((root/"prior/checkpoint").read_bytes(),
                      (root/"trial/checkpoint").read_bytes(),
                      control["binary"],trial["binary"])
check.require(count == 11214, "state size")
print("verified fields, work, receive bytes and", count, "native bytes")
with (root/"record.json").open("x") as f:
    json.dump([control,trial],f,allow_nan=False)
    f.write("\n")
