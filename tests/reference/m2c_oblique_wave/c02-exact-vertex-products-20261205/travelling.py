
import hashlib
import json
import os
from pathlib import Path
import time
import sys

import fourier_cell
import initial_geometry
import review_checkpoint_window as reviewer
from checkpoint_pair_data import file_pin
from review_evolution import RawLines, SnapshotMeasurement
from review_initial import require

stage, dest, mode = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
output=stage/"runs"/"532"
inputs=stage/"inputs"
native=json.loads((output/"result.json").read_bytes())
original=json.loads((output/"review.json").read_bytes())
accepted=json.loads((output/"verified.json").read_bytes())
case=native["case"]
require(case["wave"]=="travelling" and case["boost"]==2 and case["window"]==1
        and accepted["workflow"]=="slurm/532" and accepted["passed"] is True
        and accepted["review"]==file_pin(output/"review.json")
        and accepted["native"]==file_pin(output/"result.json"),"the authentic largest-boost first-window review")
cpus=sorted(os.sched_getaffinity(0))[:2]
require(len(cpus)==2,"two available replay cores")
os.sched_setaffinity(0,set(cpus))

capture=hashlib.sha256()
row_digest=hashlib.sha256()
cells=0
add_cell=SnapshotMeasurement.add_cell
reports=[]
sums=[]
class AfterFirstInterval(Exception):
    pass
def checked_add(state,cell,winding,expected):
    global cells
    cells += 1
    row_digest.update(json.dumps(cell, sort_keys=True, separators=(',', ':'), allow_nan=False).encode() + b'\n')
    capture.update(json.dumps([state.step,cell["id"],cell["harmonic_bounds"]],separators=(",",":")).encode()+b"\n")
    return add_cell(state,cell,winding,expected)
SnapshotMeasurement.add_cell=checked_add
original_snapshot=reviewer.measure_snapshot
def measured(*args,**kwargs):
    result=original_snapshot(*args,**kwargs)
    reports.append(dict(snapshot=result[0],faces=sorted(result[1].items())))
    return result
reviewer.measure_snapshot=measured
check=reviewer.verify_ledger
def first_interval(*args,**kwargs):
    sums.append(check(*args,**kwargs))
    raise AfterFirstInterval
reviewer.verify_ledger=first_interval
ts=time.perf_counter()
with (output/"stdout.raw").open("rb") as stream:
    raw=RawLines(stream)
    try:
        reviewer.measure(raw,native,(inputs/"catalog.txt").read_bytes(),(output/"checkpoint.bin").read_bytes(),2)
    except AfterFirstInterval:
        pass
    else:
        raise ValueError("the comparison did not stop after the first validated interval")
seconds=time.perf_counter()-ts
require(len(reports)==2 and len(sums)==1 and cells==1024 and reports[0]["snapshot"]==original["initial"]
        and json.loads(json.dumps(sums[0]))==original["ledgers"][0]["ledger"],"first interval reproduces the original review")
value=dict(workflow=accepted["workflow"], boost=case["boost"], elapsed_prefix_bytes=raw.size,
           elapsed_prefix_sha256=raw.hash.hexdigest(), reviewed_cells=cells, harmonic_bounds=capture.hexdigest(),
           ledgers=sums,reports=reports)
with dest.open("x") as stream:
    json.dump(value,stream,sort_keys=True,indent=2,allow_nan=False)
    stream.write("\n")
print(json.dumps(dict(arm=mode,workers=2,cpu_affinity=cpus,seconds=seconds, result=file_pin(dest),
    cells=cells, rows_sha256=row_digest.hexdigest(), sources={m.__name__+".py":file_pin(Path(m.__file__)) for m in (fourier_cell,initial_geometry)}),
    sort_keys=True))
