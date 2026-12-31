"""Reconcile uniform and adaptive trajectories resolving the same finest drift."""
import gzip
import json
import lzma
import sys
from schedule import extra
from study import HERE, controls, difference, endpoint, evaluate, read, reduce, require


def compare():
    earlier = reduce()
    require(earlier==json.loads(gzip.decompress((HERE/"summary.json.gz").read_bytes())),
            "original checks")
    binary = controls()
    jobs = read("matched.json")
    plans = extra()
    require(set(jobs)==set(plans) and len({j["name"] for j in jobs.values()})==6,"matching inventory")
    states = {}
    for key,flags in plans.items():
        state,particles = evaluate(key,flags,jobs[key],binary)
        steps = int(flags[-1])
        depth = int(flags[1])
        mode = ("base","half","quarter")[depth-2]
        partner = f"{mode}-{steps}"
        paired = earlier["cases"][partner]

        def previous(name):
            return endpoint(lzma.decompress((HERE/"rows"/(name+".xz")).read_bytes()))

        target = previous(f"reference-{steps}")
        short = state["short"]
        require(short["finest_intervals"]==paired["short"]["finest_intervals"]==steps*2**depth
                and not short["changes"],"same finest drift count")
        state["vs_reference"] = difference(particles,target)
        state["vs_adaptive"] = difference(particles,previous(partner))
        state["partner"] = partner
        state["fraction_saved"] = 1-paired["short"]["kicks"]/short["kicks"]
        states[key] = state
    doubled = {}
    for depth in (2,3,4):
        y,z = [states[f"level{depth}-{s}"]["amplitude"] for s in (32,64)]
        ratios = {k:abs(y[k]/z[k]-1) for k in ("gas","dm")}
        require(max(ratios.values())<.001,"growth under clock doubling")
        doubled[depth] = ratios
    return dict(cases=states,doubled=doubled),earlier["cases"]


def table(records,previous):
    print("case","adaptive","uniform_kicks","adaptive_kicks","fraction_saved","channel",
          "uniform_vs_fine","adaptive_vs_fine","adaptive_vs_uniform",sep="\t")
    for key,run in records["cases"].items():
        other = previous[run["partner"]]
        for channel in ("DM_x","DM_q","DM_g","GAS_x","GAS_q","GAS_g","GAS_B"):
            metrics = [run["vs_reference"][channel],other["vs_reference"][channel],
                       run["vs_adaptive"][channel]]
            print(key,run["partner"],run["short"]["kicks"],other["short"]["kicks"],
                  f'{run["fraction_saved"]:.8f}',channel,*(f"{r:.10e}" for r in metrics),sep="\t")


if __name__=="__main__":
    result,first = compare()
    if "--table" in sys.argv:
        table(result,first)
    else:
        print(json.dumps(result,sort_keys=True,indent=2,allow_nan=False))
