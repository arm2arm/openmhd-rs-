"""Measure the moderate-boost differences at matched accepted times around the clock split."""
import json
import mmap
from pathlib import Path
import sys
import time

from advance_b01_slurm import closed_frame
from checkpoint_pair_data import file_pin
from evolution_inputs import require, split_checkpoint_translation
from review_boost import compare_snapshot
from review_checkpoint_window import snapshot_bytes
from review_evolution import RawLines, number

root=Path(sys.argv[1])
samples=(0,1,16,64,96,128,129,131,132,160,192,226,258)
traces=[]
started=time.monotonic()
for boost,job in ((0,"550"),(1,"551")):
    role=f"standing-{boost}"
    _,out,review,verified,_=closed_frame(root,role,job)
    data = {}
    ticks = review["clock"]["ticks"]
    anchor = review["clock"]["start"]
    duration=review["clock"]["duration"]
    with (out/"stdout.raw").open("rb") as source, mmap.mmap(source.fileno(),0,access=mmap.ACCESS_READ) as mapped:
        end = 0
        for index in samples:
            tick = 0 if index==0 else review["ledgers"][index-1]["last"]
            from fractions import Fraction
            when=float(Fraction(anchor)+Fraction(duration)*Fraction(tick,ticks))
            marker=f"\nSNAPSHOT {index} ".encode("ascii")
            position=mapped.find(marker,end)
            require(position>=0,"archived snapshot at registered sample")
            mapped.seek(position+1)
            raw = RawLines(mapped)
            body = snapshot_bytes(raw,index,512,when)
            end=mapped.tell()
            cells={}
            for line in body.splitlines():
                if not line.startswith(b"CELL "):
                    continue
                tag,owner,x,y,z,*fields=line.split()
                require(tag==b"CELL" and owner not in cells and len(fields)==35,"complete archived owner row")
                cells[owner]=((int(x),int(y),int(z)),[number(v) for v in fields])
            require(len(cells)==512,"all owners at the selected accepted time")
            data[index]=(tick,when,cells)
    traces.append(dict(data=data,workflow=verified["workflow"],raw_sha=review["raw_sha256"],
                       boost=split_checkpoint_translation(review["case"]),review=verified["review"]))
a,b=traces
findings=[]
for index in samples:
    tick,when,left=a["data"][index]
    other_tick,other_time,right=b["data"][index]
    require((tick,when)==(other_tick,other_time),"matched accepted physical time")
    compared=compare_snapshot(left,right,when,b["boost"],1)
    findings.append(dict(index=index,tick=tick,time=when,geometry=compared["maximum_geometry"],
                         max_state=compared["maximum_normalized_L1"],passed=compared["state_passed"],
                         magnetic=compared["measures"]["magnetic"]["vector_L1_over_amplitude"],
                         pressure=compared["measures"]["pressure"]["vector_L1_over_amplitude"]))
print(json.dumps(dict(schema="m2c-b01-window2-standing-state-prefix-v1",native_executed=False,
                      origins=[{k:v for k,v in row.items() if k!="data"} for row in traces],
                      samples=findings,replay_seconds=time.monotonic()-started),sort_keys=True,indent=2))
