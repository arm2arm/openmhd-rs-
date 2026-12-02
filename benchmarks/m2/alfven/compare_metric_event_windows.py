"""Compare two independently reviewed C02 branches on the same physical time bins."""

import argparse
from fractions import Fraction
import gzip
import json
import math
from pathlib import Path

from compare_coupled_branches import CHANNELS, LIMIT, ExchangeDifference, Face, Step, end_difference, exact
from evolution_inputs import sha
from oblique_wave import AMPLITUDE
from review_evolution import RawLines, initial_scales
from review_initial import number, require
from review_metric_event_step import event_stage_pair
from review_metric_event_window import event_interval, face_key, regular_schedule, snapshot_bytes


def exchange_terms(row):
    require(len(row)==60 and row[0]==b"EVENT_EXCHANGE","native physical face row")
    values = tuple(map(exact,row[6:]))
    return Face(values[6:14]+(values[0],),values[14:22]+(values[1],),values[30:38])


def endpoint_cells(body):
    cells = {}
    for line in body.splitlines():
        if line.startswith(b"CELL "):
            words = line.split()
            require(len(words)==40 and words[1] not in cells,"one final record per persistent owner")
            cells[words[1]] = tuple(words[2:12]),words[12:17],words[21:24]
    return cells


def records(body, native, review, clock):
    case = native["case"]
    level,cap = case["event_level"],case["cap_count"]
    steps = 1 << level
    expected = [b"m2c-oblique-metric-event-window-v1", case["wave"].capitalize().encode(),
                b"512",b"4",str(cap).encode(),str(level).encode()]
    stream = RawLines(body)
    require(stream.line().split()==expected and review["intervals"]==steps
            and review["compulsory_face_samples"]==3036,"exact scope of the independent window review")
    schedule = regular_schedule(clock,cap,level)
    initial = snapshot_bytes(stream,0,512,0.)
    scales = tuple(map(Fraction,initial_scales(review["initial"]["gas"])))
    field = Fraction(math.hypot(1.,AMPLITUDE))
    duration = Fraction(schedule["cap"])
    yield dict(level=level,initial=sha(initial),ticks=schedule["ticks"],duration=duration,
               scales=scales+(field,)*3+(duration,))
    for index in range(1,steps+1):
        begin,end,time,h = event_interval(stream.line(),schedule,index,level)
        stages = event_stage_pair([stream.line().split(),stream.line().split()])
        faces = {}
        for _ in range(stages["corrector"]["faces"]):
            row = stream.line().split()
            terms = exchange_terms(row)
            key = face_key(row)
            require(key not in faces,"one physical face per complete interval")
            faces[key] = terms
        snapshot = snapshot_bytes(stream,index,512,time)
        cells = endpoint_cells(snapshot) if end==schedule["ticks"] else {}
        yield Step(begin,end,Fraction(h),faces,cells)
    footer = stream.line().split()
    require(len(footer)==4 and footer[:3]==[b"EVENT_WINDOW_END",str(steps).encode(),str(schedule["ticks"]).encode()]
            and number(footer[3])==schedule["cap"],"the reviewed terminal endpoint")
    stream.finish(native)


def compare(coarse, fine):
    a,b = next(coarse),next(fine)
    require(a["level"]+1 == b["level"] and all(a[k]==b[k] for k in ("initial","ticks","duration","scales")),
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
            and previous==a["ticks"] and counts==[1 << a["level"],1 << b["level"]],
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
    require(review["schema"]=="m2c-oblique-metric-event-window-review-v1" and review["passed"] is True
            and review["workflow"]==pin["workflow"] and native["case"]==review["case"]
            and native["stdout_sha256"]==review["raw_sha256"]==pin["stdout_sha256"]
            and native["returncode"]==0 and native["timed_out"] is False,
            "independently reviewed original native output")
    return directory/"native.gz",native,review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    root = args.inputs
    pins = json.loads((root/"pair.json").read_bytes())
    raw = (root/"clock.gz").read_bytes()
    require(sha(raw)==pins["clock_sha256"],"same published witness clock")
    clock = gzip.decompress(raw)
    c,f = (original(root,name,pins[name]) for name in ("coarse","fine"))
    cases = [v[1]["case"] for v in (c,f)]
    invariant = lambda case: {k:v for k,v in case.items() if k not in ("args","event_level")}
    require(invariant(cases[0])==invariant(cases[1])
            and cases[0]["args"][:-1]==cases[1]["args"][:-1]
            and pins["coarse"]["workflow"]!=pins["fine"]["workflow"]
            and pins["coarse"]["reviewer"]!=pins["fine"]["reviewer"],
            "separate same-build original trials and independent reviews")
    with gzip.open(c[0],"rb") as a,gzip.open(f[0],"rb") as b:
        report = compare(records(a,*c[1:],clock),records(b,*f[1:],clock))
    with args.output.open("x") as stream:
        json.dump(dict(inputs=pins,**report),stream,default=str,sort_keys=True,indent=2,allow_nan=False)
        stream.write("\n")


if __name__=="__main__":
    main()
