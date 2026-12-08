"""Compare the original checkpoint geometry and certified schedules of jobs 550 and 551."""
from fractions import Fraction
import json
from pathlib import Path
import sys

from advance_b01_slurm import closed_frame
from checkpoint_pair_data import file_pin
from evolution_inputs import require, split_checkpoint_translation
from review_checkpoint_window import read_checkpoint, read_schedule, schedule_identity, snapshot_bytes
from review_evolution import RawLines

root = Path(sys.argv[1])
frames = []
for boost, job in ((0, "550"), (1, "551")):
    role = f"standing-{boost}"
    stage, output, review, verified, _ = closed_frame(root, role, job)
    case = review["case"]
    parent_file = stage / "inputs/parent.bin"
    parent = read_checkpoint(parent_file.read_bytes(), case)
    require(parent["sha256"] == case["parent_sha256"] and parent["time"] == review["initial"]["time"],
            "the exact accepted starting checkpoint")
    with (output / "stdout.raw").open("rb") as stream:
        raw = RawLines(stream)
        require(raw.line().startswith(b"m2c-oblique-metric-split-resolved-face-checkpoint-v1 "),
                "the original split resolved-face native trace")
        require(raw.line().startswith(b"SPLIT_TRANSLATION "), "the separately recorded world frame translation")
        snapshot_bytes(raw, 0, len(parent["owners"]), parent["time"])
        schedule=read_schedule(raw,case,parent["owners"],parent["time"],parent["sha256"])
    require(schedule_identity(schedule)==review["clock"],"native clock and certificate match the sealed review")
    intervals=[(row["first"],row["last"]) for row in review["ledgers"]]
    require(len(intervals)==schedule["counts"][8] and intervals[-1][1]==schedule["ticks"],
            "complete recorded accepted time intervals")
    frames.append(dict(workflow=verified["workflow"], parent=parent, parent_pin=file_pin(parent_file),
                       translation=split_checkpoint_translation(case), cfl=schedule["cfl"],
                       components=schedule["components"], clouds=schedule["clouds"],
                       required={(tick,key) for tick,keys in schedule["required"].items() for key in keys},
                       intervals=intervals, clock=review["clock"], cert_prefix_bytes=raw.size,
                       cert_prefix_sha256=raw.hash.hexdigest()))

a,b=frames
x,y=a["parent"],b["parent"]
require(x["owners"].keys()==y["owners"].keys() and x["time"]==y["time"],"matched starting owners and time")
elapsed=Fraction(x["time"])
translation=tuple(Fraction(v) for v in b["translation"])
deltas=[]
velocities=0
for owner in x["owners"]:
    ax,aw,av,_=x["owners"][owner]
    bx,bw,bv,_=y["owners"][owner]
    velocities += av==bv
    deltas.append(tuple(Fraction(j)+wj-v*elapsed-Fraction(i)-wi
                        for i,j,wi,wj,v in zip(ax,bx,aw,bw,translation)))
ranges=[max(series)-min(series) for series in zip(*deltas)]
keys_a={key for _,key in a["required"]}
keys_b={key for _,key in b["required"]}
ticks_delta = [dict(index=i+1,baseline=x,boosted=y) for i,(x,y) in enumerate(zip(a["intervals"],b["intervals"])) if x!=y]
metadata=[]
for row in frames:
    metadata.append({key:value for key,value in row.items() if key not in ("required","intervals","parent")})
report=dict(schema="m2c-b01-window2-standing-clock-diagnostic-v1",frames=metadata,
            same_clock_extent=all(a["clock"][key]==b["clock"][key] for key in ("start","end","duration","ticks")),
            same_relative_velocity_words=velocities==len(deltas), owner_count=len(deltas),
            exact_position_residual_range=[str(v) for v in ranges],
            position_residual_range=[float(v) for v in ranges],
            nonzero_relative_residual=any(ranges),
            face_sample_intersection=len(a["required"] & b["required"]),
            face_sample_only_baseline=len(a["required"]-b["required"]),
            face_sample_only_boosted=len(b["required"]-a["required"]),
            geometric_face_keys_only_baseline=len(keys_a-keys_b),
            geometric_face_keys_only_boosted=len(keys_b-keys_a),
            differing_interval_records=len(ticks_delta),first_differing_intervals=ticks_delta[:8],
            native_executed=False,whole_B01=False)
print(json.dumps(report,indent=2,sort_keys=True))
