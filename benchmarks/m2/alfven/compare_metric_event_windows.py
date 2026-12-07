"""Compare two independently reviewed C02 branches on the same physical time bins."""

import argparse
from contextlib import ExitStack, closing
from fractions import Fraction
import gzip
import json
import math
from pathlib import Path

from checkpoint_pair_data import endpoint_cells, exchange_terms, records as compact_records
from compare_coupled_branches import CHANNELS, LIMIT, ExchangeDifference, Step, end_difference
from evolution_inputs import sha
from oblique_wave import AMPLITUDE
from review_evolution import RawLines, initial_scales
from review_initial import number, require
from review_metric_event_step import event_stage_pair
from review_metric_event_window import event_interval, face_key, regular_schedule, snapshot_bytes


def records(body, native, review, clock):
    case = native["case"]
    level,cap = case["event_level"],case["cap_count"]
    owners, threads = case["n"]**3, case["threads"]
    checkpoint = review["schema"] == "m2c-oblique-metric-checkpoint-review-v1"
    tag = b"m2c-oblique-metric-event-checkpoint-v1" if checkpoint else b"m2c-oblique-metric-event-window-v1"
    expected = [tag, case["wave"].capitalize().encode(), str(owners).encode(),
                str(threads).encode(), str(cap).encode(), str(level).encode()]
    stream = RawLines(body)
    require(stream.line().split()==expected, "exact independently reviewed window header")
    if checkpoint:
        from review_checkpoint_window import read_interval, read_schedule, schedule_identity

        start = review["clock"]["start"]
        initial = snapshot_bytes(stream,0,owners,start)
        catalog_owners = {key.decode("ascii") for key in endpoint_cells(initial)}
        schedule = read_schedule(stream,case,catalog_owners,start,review["parent_sha256"])
        steps = schedule["counts"][level]
        require(schedule_identity(schedule)==review["clock"] and steps==review["intervals"]
                and schedule["components"]==review["compulsory_face_samples"],
                "same independently reviewed physical clock and witnesses")
        baseline = review["initial_gas"]
    else:
        steps = 1 << level
        require(owners==512 and threads==4 and review["intervals"]==steps
                and review["compulsory_face_samples"]==3036, "exact original regular-shear review")
        schedule = regular_schedule(clock,cap,level)
        schedule.update(duration=schedule["cap"],end=schedule["cap"])
        initial = snapshot_bytes(stream,0,owners,0.)
        baseline = review["initial"]["gas"]
    scales = tuple(map(Fraction,initial_scales(baseline)))
    field = Fraction(math.hypot(1.,AMPLITUDE))
    duration = Fraction(schedule["duration"])
    yield dict(level=level,initial=sha(initial),ticks=schedule["ticks"],duration=duration,
               intervals=steps,plan_sha256=schedule.get("plan_sha256"),scales=scales+(field,)*3+(duration,))
    end = 0
    for index in range(1,steps+1):
        row = stream.line()
        if checkpoint:
            begin = end
            end,time,h,_ = read_interval(row.split(),schedule,level,begin)
        else:
            begin,end,time,h = event_interval(row,schedule,index,level)
        stages = event_stage_pair([stream.line().split(),stream.line().split()])
        faces = {}
        for _ in range(stages["corrector"]["faces"]):
            row = stream.line().split()
            terms = exchange_terms(row)
            key = face_key(row)
            require(key not in faces,"one physical face per complete interval")
            faces[key] = terms
        snapshot = snapshot_bytes(stream,index,owners,time)
        cells = endpoint_cells(snapshot) if end==schedule["ticks"] else {}
        yield Step(begin,end,Fraction(h),faces,cells)
    footer = stream.line().split()
    require(len(footer)==4 and footer[:3]==[b"EVENT_WINDOW_END",str(steps).encode(),str(schedule["ticks"]).encode()]
            and number(footer[3])==schedule["end"],"the reviewed terminal endpoint")
    if checkpoint:
        state = review["checkpoint"]
        require(stream.line().split()==[b"EVENT_CHECKPOINT",str(case["window"]).encode(),
                str(state["bytes"]).encode(),state["sha256"].encode()],
                "same independently reviewed checkpoint receipt")
    stream.finish(native)


def compare(coarse, fine):
    a,b = next(coarse),next(fine)
    require(a["level"]+1 == b["level"] and all(a.get(k)==b.get(k)
            for k in ("initial","ticks","duration","scales","plan_sha256")),
            "adjacent levels of one immutable physical path")
    exchange = ExchangeDifference(a["scales"],a["duration"]/a["ticks"])
    counts = [0,0]
    previous = 0
    c = f = None
    for c in coarse:
        require(c.left==previous,"continuous coarse partition")
        counts[0] += 1
        while previous < c.right:
            f = next(fine,None)
            require(f is not None and f.left==previous and f.right<=c.right,"nested fine partition")
            exchange.add_bin(c,f)
            previous = f.right
            counts[1] += 1
    require(c is not None and f is not None and next(fine,None) is None
            and previous==a["ticks"] and counts==[row.get("intervals",1 << row["level"]) for row in (a,b)],
            "both exact complete windows")
    state = end_difference(c.cells,f.cells,a["scales"])
    fields = exchange.finish()
    return dict(schema="m2c-oblique-wave-refinement-pair-v1",levels=[a["level"],b["level"]],
                intervals=counts,last_tick=previous,channels=CHANNELS,fixed_scales=a["scales"],threshold=LIMIT,
                final_state=state,exchanges=fields,
                passed=state["within_pair_tolerance"] and fields["within_pair_tolerance"])


def original(root, role, pin):
    directory = root/role
    items = {}
    for n in ("native","review"):
        raw = (directory/(n+".json")).read_bytes()
        require(sha(raw)==pin[n+"_sha256"],"same original "+role+" "+n)
        items[n] = json.loads(raw)
    native,review = items["native"],items["review"]
    require(review["schema"] in ("m2c-oblique-metric-event-window-review-v1","m2c-oblique-metric-checkpoint-review-v1")
            and review["passed"] is True
            and review["workflow"]==pin["workflow"] and native["case"]==review["case"]
            and native["stdout_sha256"]==review["raw_sha256"]==pin["stdout_sha256"]
            and native["returncode"]==0 and native["timed_out"] is False,
            "independently reviewed original native output")
    if review["schema"]=="m2c-oblique-metric-checkpoint-review-v1":
        require(review["checkpoint"]["sha256"]==pin["checkpoint_sha256"],
                "same independently reviewed checkpoint")
    if "pair_records" in pin:
        require(pin["pair_records"] == review.get("pair_records"), "same independently published C02 pair records")
        return directory/"pair-records.gz",native,review
    return directory/"native.gz",native,review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    root = args.inputs
    pins = json.loads((root/"pair.json").read_bytes())
    c,f = (original(root,name,pins[name]) for name in ("coarse","fine"))
    require(c[2]["schema"]==f[2]["schema"],"same independent review schema")
    clock = None
    if c[2]["schema"]=="m2c-oblique-metric-event-window-review-v1":
        raw = (root/"clock.gz").read_bytes()
        require(sha(raw)==pins["clock_sha256"],"same published witness clock")
        clock = gzip.decompress(raw)
    cases = [v[1]["case"] for v in (c,f)]
    invariant = lambda case: {k:v for k,v in case.items() if k not in ("args","event_level")}
    require(invariant(cases[0])==invariant(cases[1])
            and cases[0]["args"][:5]+cases[0]["args"][6:]==cases[1]["args"][:5]+cases[1]["args"][6:]
            and pins["coarse"]["workflow"]!=pins["fine"]["workflow"]
            and pins["coarse"]["reviewer"]!=pins["fine"]["reviewer"],
            "separate same-build original trials and independent reviews")
    with ExitStack() as stack:
        def branch(selected, role):
            path, native, review = selected
            if "pair_records" in pins[role]:
                return stack.enter_context(closing(compact_records(path, native, review)))
            source = stack.enter_context(gzip.open(path, "rb"))
            return records(source, native, review, clock)

        report = compare(branch(c, "coarse"), branch(f, "fine"))
    with args.output.open("x") as stream:
        json.dump(dict(inputs=pins,**report),stream,default=str,sort_keys=True,indent=2,allow_nan=False)
        stream.write("\n")


if __name__=="__main__":
    main()
