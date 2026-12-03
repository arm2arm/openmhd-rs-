"""Check fixed-wave phase samples against a previously reviewed full period."""

import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path

from diagnose_harmonic import transverse
from evolution_inputs import COMPACT_CELL_AVERAGES, WIDE_CENTER_COMPACT_JUMP, require
from oblique_wave import END, GUIDE, LENGTH
from review_initial import number


TERMS = ("geometry", "raw", "correction", "target")
OMEGA = math.tau * LENGTH


def modal_value(products, weight):
    return complex(math.fsum(z.real for z in products), math.fsum(z.imag for z in products)) / weight


def phase_rates(magnetic, derivatives):
    require(abs(magnetic) > 0, "nonzero measured magnetic mode")
    rates = {name: derivative / magnetic for name, derivative in zip(TERMS, derivatives)}
    rates["total"] = rates["geometry"] + rates["raw"] + rates["correction"]
    return {name: dict(amplitude=value.real, phase=value.imag) for name, value in rates.items()}


def sample(lines, header, references, weight):
    fields = header.split()
    require(len(fields) == 4 and int(fields[2]) == len(references) == 16**3, "complete native phase sample")
    step = int(fields[1])
    time = number(fields[3])
    factor = complex(math.cos(OMEGA*time), math.sin(OMEGA*time))
    products = [[] for _ in range(6)]
    for (owner, (volume_word, initial)) in references.items():
        values = next(lines).split()
        require(len(values) == 21 and values[:3] == [b"PHASE_CELL",owner,volume_word],
                "unchanged owner and cell volume in phase sample")
        volume, *z = map(number, values[2:])
        values_by_field = [tuple(a-b for a,b in zip(z[:3], GUIDE)), z[3:6]]
        values_by_field.extend(z[6+i*3:9+i*3] for i in range(len(TERMS)))
        basis = volume * (factor * initial).conjugate()
        for field, column in zip(values_by_field, products):
            column.append(transverse(field) * basis)
    require(next(lines).split() == [b"END_PHASE_SAMPLE",str(step).encode()], "closed phase sample")
    magnetic, velocity, *derivatives = (modal_value(col, weight) for col in products)
    rates = phase_rates(magnetic, derivatives)
    return dict(step=step,time=time,magnetic_amplitude=abs(magnetic),velocity_amplitude=abs(velocity),
                magnetic_phase=math.atan2(magnetic.imag,magnetic.real),
                velocity_phase=math.atan2(velocity.imag,velocity.real),rates=rates,
                phase_rate_error=rates["total"]["phase"]-OMEGA,
                target_phase_rate_error=rates["target"]["phase"]-OMEGA)


def archived_endpoint_check(sample_row, expected):
    for name in ("magnetic", "velocity"):
        require(abs(sample_row[name+"_amplitude"]-expected[name]["amplitude_ratio"]) <= 5e-12
                and abs(sample_row[name+"_phase"]-expected[name]["phase_radians"]) <= 5e-12,
                "same endpoint mode as the independent full-period harmonic fit")


def window_rates(rows):
    phase = 0.
    for left,right in zip(rows, rows[1:]):
        difference = right["magnetic_phase"]-left["magnetic_phase"]
        phase += math.atan2(math.sin(difference),math.cos(difference))
    drift = math.fsum((b["time"]-a["time"])*(a["phase_rate_error"]+b["phase_rate_error"])/2
                      for a,b in zip(rows,rows[1:]))
    return dict(initial_phase_rate_error=rows[0]["phase_rate_error"],
                first_negative_rate_time=next((x["time"] for x in rows if x["phase_rate_error"]<0),None),
                cumulative_phase_change=phase,trapezoidal_phase_change=drift)


def review(trace, selection):
    require(selection["profile"] in (COMPACT_CELL_AVERAGES,WIDE_CENTER_COMPACT_JUMP),
            "one of the two measured fixed-wave profiles")
    base = hashlib.sha256()
    references = {}
    rows = []
    closed_initial = False
    last_step = None
    weight = 0.
    with gzip.open(trace,"rb") as lines:
        for line in lines:
            if line.startswith(b"PHASE_SAMPLE "):
                require(closed_initial,"phase sample follows the original analytic reference")
                rows.append(sample(lines,line,references,weight))
                continue
            base.update(line)
            if line.startswith(b"SNAPSHOT "):
                last_step = int(line.split()[1])
            if not closed_initial and line.startswith(b"CELL "):
                fields = line.split()
                require(len(fields)==40 and fields[1] not in references,"one original analytic reference per owner")
                volume = fields[11]
                b = tuple(number(x)-g for x,g in zip(fields[31:34],GUIDE))
                references[fields[1]] = (volume,transverse(b))
            if line == b"END_SNAPSHOT 0\n":
                require(not closed_initial and len(references) == 16**3,"closed original analytic reference")
                closed_initial = True
                weight = math.fsum(number(v)*abs(z)**2 for v,z in references.values())
                require(weight>0 and math.isfinite(weight),"finite nonzero reference mode")
    require(base.hexdigest() == selection["ordinary_sha256"],"same original ordinary full-period bytes")
    expected = sorted({0,1,2,4,8,last_step,*range(16,last_step+1,16)})
    require([x["step"] for x in rows] == expected and rows[0]["time"]==0 and rows[-1]["time"]==END
            and all(a["time"] < b["time"] for a,b in zip(rows,rows[1:])),"complete accepted-time sample inventory")
    for row, name in ((rows[0],"initial"),(rows[-1],"final")):
        archived_endpoint_check(row,selection["endpoint_harmonics"][name])
    return dict(schema="m2c-c02-fixed-wave-phase-samples-v1",selection=selection,
                exact_ordinary_trace=True,endpoints_match=True,phase=window_rates(rows),samples=rows)


def control():
    field = complex(0.5,0.25)
    values = (0.,field*complex(-0.5,2.),field*complex(0.25,-0.5),field*complex(-0.25,1.))
    rate = phase_rates(field,values)
    require(rate["total"]==dict(amplitude=-0.25,phase=1.5)
            and rate["target"]==dict(amplitude=-0.25,phase=1.),"known signed phase and amplitude rates")
    return dict(passed=True,total=rate["total"],target=rate["target"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace",type=Path)
    parser.add_argument("selection",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--control",action="store_true")
    args = parser.parse_args()
    result = control() if args.control else review(args.trace,json.loads(args.selection.read_bytes()))
    with args.out.open("x") as output:
        json.dump(result,output,indent=2,sort_keys=True,allow_nan=False)
        output.write("\n")


if __name__ == "__main__":
    main()
