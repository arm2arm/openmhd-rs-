"""Localize the first unrepresentable wrapped point using archived dyadic words."""

import hashlib
import json
from fractions import Fraction as F
import math
from pathlib import Path
import struct
import sys


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def number(word):
    return struct.unpack(">d", bytes.fromhex(word.decode()))[0]


def bits(value):
    return struct.pack(">d", value).hex()


def pin(body):
    return dict(bytes=len(body), sha256=sha(body))


root = Path(sys.argv[1])
case = json.loads((root / "case.json").read_bytes())
receipt = json.loads((root / "result.json").read_bytes())
attempt = json.loads((root / "checkpoint.json").read_bytes())
prior = json.loads((root / "parent-review.json").read_bytes())
stderr = (root / "stderr.txt").read_bytes()
require(case["window"] == 10 and case["boost"] == 2 and case["event_level"] == 8
        and receipt["case"] == case and receipt["returncode"] == 1 and not receipt["timed_out"]
        and attempt["complete"] is False and attempt["retained_checkpoint"] is None
        and attempt["parent_sha256"] == case["parent_sha256"]
        and attempt["stdout_sha256"] == receipt["stdout_sha256"]
        and stderr == b'Error: Unrepresentable("periodic cloud recenter")\n'
        and sha(stderr) == receipt["stderr_sha256"], "exact original native geometry rejection")
trace = hashlib.sha256()
components, steps, initial, last = set(), [], {}, {}
end_snapshots = []
width = 0
with (root/"stdout.raw").open("rb") as stream:
    for line in stream:
        width += len(line)
        trace.update(line)
        tag = line.partition(b" ")[0].strip()
        if tag == b"SPLIT_TRANSLATION":
            shift = tuple(F(number(word)) for word in line.split()[1:])
        elif tag == b"CLOCK":
            clock = line.split()
        elif tag == b"EVENT_FACE":
            components.add(tuple(map(int, line.split()[7:13])))
        elif tag == b"EVENT_STEP":
            steps.append(line.split())
        elif tag == b"SNAPSHOT":
            current = int(line.split()[1])
            snap_time = line.split()[4].decode()
        elif tag == b"CELL" and current in (0, 213):
            row = line.split()
            (initial if current == 0 else last)[row[1].decode()] = (
                tuple(map(number, row[5:8])), tuple(map(int, row[2:5])))
        elif tag == b"END_SNAPSHOT":
            end_snapshots.append(int(line.split()[1]))
require(trace.hexdigest() == receipt["stdout_sha256"] and width == receipt["native_stdout_bytes"]
        and end_snapshots == list(range(214)) and len(steps) == 213
        and shift == (10, 7, -3), "matched complete prefix and trace bytes")
_, fraction_bits, grid, start_word, cfl_word, cap_word, duration_word = clock
grid = int(grid)
start, duration = map(F, map(number, (start_word, duration_word)))
spacing = grid >> case["event_level"]
knots = set(range(0, grid+1, spacing))
for power, a, b, c, d, witness in components:
    denominator = 1 << power
    require(0 <= a <= b < c <= d <= denominator, "closed recorded component bounds")
    left, right = a * grid // denominator, (d * grid + denominator-1) // denominator
    require(left < witness < right, "certified component witness in its outer bounds")
    if (left, right) == (0, grid):
        knots.add(witness)
    else:
        stride_limit = max(1, min((right-left) // 32, spacing))
        stride = 1 << (stride_limit.bit_length()-1)
        knots.update((left, witness, right))
        knots.update(range((left+stride-1)//stride*stride, right, stride))
knots = sorted(knots)
require(len(knots) == 259 and list(zip(knots,knots[1:]))[:213]
        == [(int(row[6]),int(row[7])) for row in steps], "entire native dyadic prefix and next compiled branch knot")
previous_tick,next_tick=knots[213:215]
def elapsed(tick):
    return F(float(duration * F(tick,grid)))
last_time = float(start+duration*F(previous_tick,grid))
next_time = float(start+duration*F(next_tick,grid))
require(bits(last_time) == snap_time == steps[-1][13].decode(), "same last accepted clock")
parent=(root/"parent.bin").read_bytes()
require(sha(parent) == prior["checkpoint"]["sha256"] == case["parent_sha256"]
        and hashlib.sha256(parent[:-32]).digest() == parent[-32:]
        and prior["passed"] and prior["checkpoint"]["time"] == float(start),
        "previous independently accepted checkpoint and matching start time")
catalog=(root/"catalog.txt").read_bytes()
require(sha(catalog) == case["catalog_sha256"], "exact original registered speeds")
velocities = {}
for row in catalog.splitlines()[1:]:
    fields = row.split()
    require(len(fields)==12 and fields[0]==b"cell","registered cell catalog record")
    velocities[fields[1].decode()] = tuple(map(float,fields[8:11]))
require(len(initial)==len(last)==len(velocities)==512 and initial.keys()==last.keys()==velocities.keys(),
        "same 512 exact owners")
owner_records = parent[-(512*160+72):-72]
failed = []
for i in range(512):
    ns, ordinal, *values = struct.unpack_from("<2Q3d3q3d9d",owner_records,i*160)
    owner=f"{ns:016x}{ordinal:016x}"
    point,winding,motion=tuple(values[0:3]),tuple(values[3:6]),tuple(values[6:9])
    require((point,winding)==initial[owner] and motion==velocities[owner], "actual pinned macro anchor words")
    for axis,(x,w,v,t) in enumerate(zip(point,winding,motion,shift)):
        anchor=F(x)+w
        require(F(float(anchor))==anchor,"original representation is exact")
        previous=F(float(anchor+elapsed(previous_tick)*(F(v)+t)))
        require(previous==F(last[owner][0][axis])+last[owner][1][axis],"last accepted point replay")
        exact=anchor + elapsed(next_tick)*(F(v)+t)
        lifted=F(float(exact))
        wrap=math.floor(lifted)
        primary=lifted-wrap
        primary_rounded=float(primary)
        if F(primary_rounded)!=primary or not 0 <= primary_rounded < 1:
            failed.append(dict(owner=owner,axis=axis,anchor_position_bits=bits(x),anchor_winding=w,
                               deformation_bits=bits(v),translation_bits=bits(float(t)),
                               old_lift_bits=bits(float(previous)),new_lift_bits=bits(float(lifted)),
                               exact_lift=str(exact),winding=wrap,ideal_primary=str(primary),
                               primary_rounded_bits=bits(primary_rounded),
                               chart_rounding_error=str(F(primary_rounded)-primary)))
require(failed and all(row["winding"]==-1 for row in failed), "the actual lost-negative-seam representation")
# Geometry arithmetic on the already-declared clock only. The native
# failure remains terminal and this evaluates no fluid stage.
position_words = []
for i in range(512):
    _, _, *values = struct.unpack_from("<2Q3d3q3d9d", owner_records, i*160)
    position_words.extend((F(x)+w, F(v)+dv) for x,w,v,dv in zip(
        values[0:3], values[3:6], values[6:9], shift))
changed_ticks = {}
largest_error = F(0)
bound = F(1,1<<54)
for tick in knots:
    tau = elapsed(tick)
    changed = 0
    for anchor, speed in position_words:
        lift = F(float(anchor+tau*speed))
        winding = math.floor(lift)
        primary = lift-winding
        p = F(float(primary))
        error = abs(p - primary)
        require(0 <= p <= 1 and error <= bound, "bounded binary64 primary chart conversion")
        if error:
            changed += 1
            largest_error = max(largest_error,error)
    if changed:
        changed_ticks[str(tick)] = changed
require(not any(int(tick) <= previous_tick for tick in changed_ticks)
        and changed_ticks[str(next_tick)] == len(failed),
        "rounding policy changes only unrepresentable words in the archived branch")

print(json.dumps(dict(schema="openmhd-b01-travelling-w10-seam-witness-v1",job="1045",case=case,
                      native_trace=dict(bytes=width,sha256=trace.hexdigest()),parent=pin(parent),
                      failure=stderr.decode().strip(),native_stderr=pin(stderr),
                      reproduced_prior_steps=213,planned_steps=258,failed_owner_axes=failed,
                      clock=dict(start_bits=start_word.decode(),duration_bits=duration_word.decode(),grid=grid,
                           previous_tick=previous_tick,previous_time=last_time,next_tick=next_tick,next_time=next_time,
                           next_elapsed_bits=bits(float(elapsed(next_tick)))),
                      chart_arithmetic=dict(accepted_prefix_unchanged=True, potential_changes_by_tick=changed_ticks,
                                            coordinate_rounding_maximum=str(largest_error),
                                            unit_box_rounding_bound=str(bound), fluid_execution=False),
                      physical_B01_passed=False),indent=2,sort_keys=True,allow_nan=False))
