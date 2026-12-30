"""Generate compact tables from checked histories, without running a solver."""
import argparse
import gzip
import json
import lzma
import math
from study import HERE, MODES, parse_clocks, specs

METHODS = ("stock",*MODES)


def state(data):
    fields = ("DM_x","DM_q","DM_g","GAS_x","GAS_q","GAS_g","GAS_B")
    print("case","gas_growth_error","dark_growth_error","energy_defect","absolute_defect",
          "max_cfl","restarts",*("vs_fine_"+k for k in fields),*("vs_stock_"+k for k in fields),sep="\t")
    for steps in (32,64):
        for mode in METHODS:
            key = f"{mode}-{steps}"
            item = data["cases"][key]
            values = [item["growth"][k]["relative_error"] for k in ("gas","dm")]
            values.extend(item[k] for k in ("endpoint_defect","absolute_defect","max_cfl"))
            diff = [item["vs_"+control][k] for control in ("reference","stock") for k in fields]
            print(key,*(f"{v:.10e}" for v in values),item["restart_checks"],*(f"{v:.10e}" for v in diff),sep="\t")


def work(data):
    print("case","opening","last_opening","changed","finest_drifts","pair_half_kicks",
          "kinetic","force_work","absolute_work","work_error","impulse_error","peak_force","norm_check",sep="\t")
    for steps in (32,64):
        for mode in MODES:
            key = f"{mode}-{steps}"
            row = data["cases"][key]["short"]
            values = [row[k] for k in ("kinetic","work","absolute","error","impulse","max_net_force","max_norm_error")]
            print(key,*(",".join(map(str,row[k])) for k in ("opening","closing")),
                  row["changes"],row["finest_intervals"],row["kicks"],*(f"{v:.10e}" for v in values),sep="\t")


def sequence(key):
    raw = lzma.decompress((HERE/"rows"/(key+".xz")).read_bytes())
    _,history = parse_clocks(raw,specs(False)[key])
    rows = [bytes.fromhex(line.split()[2].decode()) for line in raw.splitlines() if line.startswith(b"RATES ")]
    for record,rates in zip(history,rows,strict=True):
        planes = [sorted(set(rates[i::8])) for i in range(8)]
        yield record,planes


def changes():
    print("case","interval","changes","rates_per_plane","population_per_level","scheduled_per_level",sep="\t")
    for key in specs(False):
        for info,planes in sequence(key):
            groups = "|".join(",".join(map(str,p)) for p in planes)
            counts = [",".join(str(level[k]) for level in info["levels"]) for k in ("owners","kicks")]
            print(key,info["step"],info["changed"],groups,*counts,sep="\t")


def levels():
    print("case","level","active_intervals","kicks","signed_work","sum_abs_interval_work",
          "sum_abs_particle_work","kinetic","total_work_error","impulse_error",sep="\t")
    for key in specs(False):
        records = [r["levels"] for r,_ in sequence(key)]
        for i in range(max(map(len,records))):
            active = [r[i] for r in records if i<len(r) and r[i]["owners"]]
            if not active:
                continue
            values = [math.fsum(r["work"] for r in active),math.fsum(abs(r["work"]) for r in active)]
            values.extend(math.fsum(r[field] for r in active) for field in ("absolute","kinetic","error","impulse"))
            print(key,i,len(active),sum(k["kicks"] for k in active),*(f"{v:.10e}" for v in values),sep="\t")


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("table",choices=["state","work","changes","levels"])
    args = cli.parse_args()
    if args.table=="levels":
        levels()
    elif args.table=="changes":
        changes()
    else:
        summary = json.loads(gzip.decompress((HERE/"summary.json.gz").read_bytes()))
        (state if args.table=="state" else work)(summary)
