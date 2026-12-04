"""Replay the closed 27-cell affine time and boost comparison."""

from dataclasses import dataclass
import gzip
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
from uuid import UUID

END = 1 / 512
LEVELS = (1, 2, 4, 8, 16)
SCHEME = "m2c-oblique-shared-face-cubic-affine-v1"
DIRECTIONAL_SCHEME = "m2c-oblique-shared-face-cubic-directional-affine-v1"
PROJECTED_SCHEME = "m2c-oblique-shared-face-cubic-projected-affine-v1"
TRACE_SCHEME = "m2c-oblique-shared-face-cubic-donor-trace-v1"
BOOSTS = ((0., 0., 0.), (2., -1., 0.5), (10., 7., -3.))
CASES = {**{f"heun-{n}": ("heun", n, 0) for n in LEVELS},
         "rk4-32": ("rk4", 32, 0), "rk4-64": ("rk4", 64, 0),
         "boost-1": ("heun", 4, 1), "boost-2": ("heun", 4, 2)}
FIELD_SCALE = math.sqrt(1.01)
POTENTIAL_SCALE = 0.1 / (math.tau * math.sqrt(14))
Q_SCALES = (1., 0.1, 0.1, 0.1, 0.66)
LOW_BETA_PRESSURE = 0.00505
LOW_BETA_ENERGY = 0.51 + LOW_BETA_PRESSURE / (2 / 3)
GUIDE = tuple(x / math.sqrt(14) for x in (1, 2, 3))


def require(condition, label):
    if not condition:
        raise ValueError(label)


def digest(body):
    return hashlib.sha256(body).hexdigest()


def words(fields, count):
    require(len(fields) == count and all(len(w) == 16 for w in fields), "binary64 word count")
    values = tuple(struct.unpack(">d", bytes.fromhex(w))[0] for w in fields)
    require(all(map(math.isfinite, values)), "finite binary64 record")
    return values


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def energy(b):
    return 0.5 * math.fsum(x*x for x in b)


@dataclass(frozen=True)
class Cell:
    winding: tuple
    position: tuple
    offset: tuple
    volume: float
    q: tuple
    a: tuple
    phi: float
    b: tuple

    @classmethod
    def parse(cls, winding, row):
        require(row[6] > 0 and row[7] > 0, "positive cell volume and mass")
        return cls(tuple(map(int, winding)), row[:3], row[3:6], row[6],
                   row[7:12], row[12:15], row[15], row[16:19])

    @property
    def eb(self):
        return self.volume * energy(self.b)

    @property
    def pressure(self):
        return (2 / 3) * (self.q[4] - energy(self.q[1:4]) / self.q[0] - self.eb) / self.volume

    @property
    def lifted(self):
        return add(self.position, self.winding)


def read_catalog(path):
    body = path.read_bytes()
    header, *rows = [line.split() for line in body.decode("ascii").splitlines()]
    require(header == "domain periodic 0 0 0 1 1 1".split(), "one periodic unit cube")
    result = {}
    for row in rows:
        require(len(row) == 12 and row[0] == "cell" and row[1] not in result
                and row[5:8] == ["0"]*3 and row[11] == "0", "unique unrecentered generator")
        result[row[1]] = tuple(map(float, row[2:5])), tuple(map(float, row[8:11]))
    require(len(result) == 27, "exact unstructured owner inventory")
    return body, result


def cells(lines, inventory, tag, count):
    result, divergence = {}, {}
    for _ in inventory:
        label, owner, *row = next(lines)
        require(label == tag and owner in inventory and owner not in result, "unique original owner")
        values = words(row[3:], count)
        result[owner] = Cell.parse(row[:3], values)
        if tag == "CELL":
            require(values[19] > 0 and values[20] > 0, "positive recorded snapshot primitive")
            divergence[owner] = values[-3:]
            # The snapshot polygons remain available for independent geometry replay.
            while lines.peek()[0] == "POLYGON":
                p = next(lines)
                require(p[1] == owner and p[4] in inventory
                        and int(p[3]) in (-1, 1) and int(p[8]) >= 3, "oriented snapshot polygon")
                words(p[9:], 3 * int(p[8]))
    return result, divergence


class Rows:
    def __init__(self, raw):
        self.rows = iter(line.split() for line in raw.decode("ascii").splitlines())
        self.head = next(self.rows, None)

    def peek(self):
        require(self.head is not None, "unfinished native block")
        return self.head

    def __iter__(self):
        return self

    def __next__(self):
        if self.head is None:
            raise StopIteration
        line, self.head = self.head, next(self.rows, None)
        return line


def read_run(raw, choice, inventory, scheme=SCHEME, wave="Travelling"):
    method, count, boost = choice
    dt = END / count
    lines = Rows(raw)
    header = next(lines)
    require(header[:6] == [scheme, wave, method, str(count), str(boost), "2"]
            and words(header[6:], 2) == (dt, END), "one frozen native selection")
    states, snapshots, stages, ledger, stages_rk4 = {}, {}, {}, {}, {}
    for row in lines:
        tag, *p = row
        if tag == "AFFINE_STATE":
            name, number, length, time = p
            i = int(number)
            require(int(length) == len(inventory) and (name, i) not in states
                    and words((time,), 1)[0] == i*dt, "unique state with represented time")
            states[name, i], _ = cells(lines, inventory, "AFFINE_CELL", 19)
            require(next(lines) == ["END_AFFINE_STATE", name, number], "closed affine state")
        elif tag == "SNAPSHOT":
            number, count_cells, count_faces, time = p
            i = int(number)
            require(i in (0, count) and i not in snapshots and int(count_cells) == len(inventory)
                    and int(count_faces) > 0 and words((time,), 1)[0] == i*dt, "snapshot time and counts")
            snapshots[i] = cells(lines, inventory, "CELL", 35)
            require(next(lines) == ["END_SNAPSHOT", number], "closed original snapshot")
        elif tag == "AFFINE_STAGE":
            i, name, iterations = int(p[0]), p[1], int(p[2])
            stage = (i, name)
            r = words(p[3:], 9)
            require(stage not in stages and r[0] == i*dt and iterations >= 0
                    and r[1] >= 0 and r[2] >= 0 and r[3] >= 0, "exact stage metadata")
            stages[stage] = r
        elif tag == "AFFINE_ENERGY":
            i, name, owner = int(p[0]), p[1], p[2]
            row = ledger.setdefault((i, name), {})
            require(owner in inventory and owner not in row, "unique energy terms")
            row[owner] = words(p[3:], 3)
        elif tag == "AFFINE_RK4":
            i = int(p[0])
            require(i not in stages_rk4, "unique reference solve history")
            r = words(p[1:], 5)
            require(r[0] == i*dt and all(v >= 0. for v in r[1:]), "exact RK4 solve metadata")
            stages_rk4[i] = r[1:]
        else:
            raise ValueError("unexpected native affine record " + tag)
    require(set(snapshots) == {0, count}, "both boundary snapshots")
    if method == "heun":
        expected = {(i, name) for i in range(1, count+1) for name in ("predictor", "corrector")}
        require(set(states) == {("initial", 0), ("predictor", 1),
                                *(("accepted", i) for i in range(1, count+1))}
                and set(stages) == set(ledger) == expected
                and all(set(row) == set(inventory) for row in ledger.values())
                and not stages_rk4, "all Heun states, stages and energy entries")
        end = states["accepted", count]
    else:
        require(set(states) == {("initial", 0), *(("reference", count//n) for n in LEVELS)}
                and set(stages_rk4) == set(range(1, count+1)) and not stages and not ledger,
                "all RK4 stage times and matched reference nodes")
        end = states["reference", count]
    initial = states["initial", 0]
    require(initial == snapshots[0][0] and end == snapshots[count][0], "same native states in both views")
    return initial, end, states, snapshots[count][1], stages, ledger, stages_rk4


def check_run(choice, data, catalog):
    method, count, boost = choice
    initial, end, states, divergence, stages, ledger, rk4 = data
    speed = BOOSTS[boost]
    q0 = [math.fsum(c.q[k] for c in initial.values()) for k in range(5)]
    momentum = math.sqrt(2 * q0[0] * q0[4])
    scales = (q0[0], momentum, momentum, momentum, q0[4])
    budget = geometry = mean_error = 0.
    min_pressure = math.inf
    for (name, i), state in states.items():
        require(abs(math.fsum(c.volume for c in state.values()) - 1.) <= 1e-10, "closed volume partition")
        volume_mean = [math.fsum(c.volume*c.b[k] for c in state.values()) for k in range(3)]
        mean_error = max(mean_error, *(abs(a-b)/FIELD_SCALE for a,b in zip(volume_mean,GUIDE)))
        for owner,c in state.items():
            origin, u = catalog[owner]
            expected = add(origin, tuple(END*i/count*v for v in add(u, speed)))
            geometry = max(geometry, math.dist(c.lifted, expected))
        min_pressure = min(min_pressure, *(c.pressure for c in state.values()))
        budget = max(budget, *(abs(math.fsum(c.q[k] for c in state.values())-q0[k])/scales[k]
                               for k in range(5)))
    max_ledger = 0.
    for (i, name), row in ledger.items():
        # All corrector states and the first predictor were retained.
        if name == "corrector" or i == 1:
            before = initial if i == 1 else states["accepted", i-1]
            after = states["accepted" if name == "corrector" else "predictor", i]
            max_ledger = max(max_ledger, *(abs(math.fsum(terms) - after[id_].eb + before[id_].eb)
                                           for id_, terms in row.items()))
    worst_solve = max([r[1] for r in stages.values()] + [x for row in rk4.values() for x in row])
    gcl = max((r[2] for r in stages.values()), default=0.)
    stage_positive = all(r[4] > 0. and r[5] > 0. for r in stages.values())
    stage_mean = max((abs(x-b)/FIELD_SCALE for r in stages.values() for x,b in zip(r[6:],GUIDE)),
                     default=0.)
    div_rms = [math.sqrt(math.fsum(end[owner].volume*row[k]**2 for owner,row in divergence.items()))
               for k in range(3)]
    passed = (budget <= 1e-10 and mean_error <= 1e-9 and stage_mean <= 1e-9 and geometry <= 2e-11
              and min_pressure > 0 and stage_positive and worst_solve <= 1e-9
              and gcl <= 1e-12 and max_ledger <= 1e-12)
    return dict(passed=passed, budget=budget, mean=mean_error, stage_mean=stage_mean, path=geometry,
                min_pressure=min_pressure, stage_positive=stage_positive, solve=worst_solve,
                gcl=gcl, energy_ledger=max_ledger, divergence_rms=div_rms)


def unboost(q, b):
    m, *p, e = q
    momentum = tuple(pv-m*bv for pv,bv in zip(p,b))
    return (m,*momentum,e-math.fsum(bv*pv for bv,pv in zip(b,p))+m*energy(b))


def low_beta_initial(state, boost):
    beta = [cell.pressure / energy(cell.b) for cell in state.values()]
    density_error = max(abs(cell.q[0] / cell.volume - 1.) for cell in state.values())
    energy_error = max(
        abs(unboost(cell.q, boost)[4] / cell.volume - LOW_BETA_ENERGY)
        for cell in state.values()
    )
    return dict(passed=density_error <= 2e-12 and energy_error <= 2e-12
                       and 0. < min(beta) <= max(beta) <= 0.05,
                density_error=density_error, energy_error=energy_error,
                beta_min=min(beta), beta_max=max(beta))


def distance(base, other, time, boost=(0.,0.,0.), *, q_scales=Q_SCALES, pressure_scale=0.1):
    weights = []
    for owner,x in base.items():
        y = other[owner]
        material = unboost(y.q, boost)
        delta_q = [(u/x.volume-v/y.volume)/s for u,v,s in zip(x.q,material,q_scales)]
        delta_x = math.dist(x.lifted, tuple(z-time*b for z,b in zip(y.lifted,boost)))
        weights.append((x.volume, (math.dist(x.b,y.b)/0.1, math.dist(x.a,y.a)/POTENTIAL_SCALE,
                                  math.hypot(*delta_q), abs(x.pressure-y.pressure)/pressure_scale),
                        max(delta_x, math.dist(x.offset,y.offset), abs(x.volume-y.volume)/x.volume)))
    return (dict(zip(("B","A","Q","pressure"), (math.fsum(v*r[k] for v,r,_ in weights) for k in range(4)))),
            max(d for _,_,d in weights))


def order(errors):
    x = [math.log2(n) for n in LEVELS]
    center = math.fsum(x)/len(x)
    if not all(e > 0. for e in errors):
        return None
    return -math.fsum((a-center)*math.log2(e) for a,e in zip(x,errors))/math.fsum((a-center)**2 for a in x)


def legacy_donor_trace(root, pins, catalog, sites):
    baseline = json.loads((root/"legacy-reference.json").read_bytes())
    trace = json.loads((root/"legacy-trace.json").read_bytes())
    old_case, new_case = (r["observed"]["case"] for r in (baseline,trace))
    require(baseline["workflow"]["uuid"] == pins["legacy_baseline"]
            and trace["workflow"]["uuid"] == pins["legacy_trace"]
            and new_case["profile"] == "legacy-trace"
            and (new_case["source"],new_case["build"],new_case["binary"]) == (pins["source"],pins["build"],pins["binary"])
            and old_case["args"] == ["shared-face-cubic-affine-rk4","travelling","catalog.txt","2","64","0"]
            and new_case["args"] == ["shared-face-cubic-affine-donor-trace",*old_case["args"][1:]]
            and old_case["catalog_sha256"] == new_case["catalog_sha256"] == digest(catalog),
            "same legacy trajectory and passive trace selection")
    bodies = []
    for label, proof in (("legacy-reference",baseline),("legacy-trace",trace)):
        packed = (root/(label+".gz")).read_bytes()
        required = proof["observed"]
        require(proof["complete"] is True and required["returncode"] == 0
                and required["timed_out"] is False
                and digest(packed) == proof["compressed"]["sha256"] == pins[label],
                "actual legacy reference and trace output identities")
        raw = gzip.decompress(packed)
        require(digest(raw) == required["stdout_sha256"]
                and len(raw) == required["native_stdout_bytes"], "same observed legacy raw output")
        bodies.append(raw)
    old, new = bodies
    require(old.startswith(SCHEME.encode()+b" ") and new.startswith(TRACE_SCHEME.encode()+b" "),
            "explicit passive legacy trace header")
    rows = new.splitlines(keepends=True)
    without_trace = b"".join(row for row in rows if not row.startswith(b"AFFINE_DONOR "))
    require(without_trace.replace(TRACE_SCHEME.encode(),SCHEME.encode(),1) == old,
            "passive donor observations reproduce every science byte")
    by_step = {}
    for raw in rows:
        if not raw.startswith(b"AFFINE_DONOR "):
            continue
        _, step, owner, lo, hi, ix,iy,iz,forward,*encoded = raw.decode("ascii").split()
        k = int(step)
        key = (owner,lo,hi,int(ix),int(iy),int(iz),forward)
        seq = by_step.setdefault(k,{})
        time, signal, weight, *jump = words(encoded,6)
        require(32 <= k <= 64 and time == END*k/64 and key not in seq
                and lo in sites and hi in sites and forward in ("0","1")
                and owner == (lo if forward == "1" else hi), "one oriented donor per represented face and owner")
        seq[key] = (signal,weight,jump)
    faces = int(next(row.split()[3] for row in new.splitlines() if row.startswith(b"SNAPSHOT 0 ")))
    keys = set(by_step[32])
    require(sorted(by_step) == list(range(32,65)) and len(keys) == 2*faces
            and all(set(values)==keys for values in by_step.values()), "exact matched second-half donor inventory")
    switches = []
    for k in range(32,64):
        for key in sorted(keys):
            a,w,u = by_step[k][key]
            b,z,v = by_step[k+1][key]
            if (a < 0.) == (b < 0.):
                continue
            fraction = -a/(b-a)
            weight = w+fraction*(z-w)
            value = [p+fraction*(q-p) for p,q in zip(u,v)]
            switches.append(dict(face=list(key),step=[k,k+1],signal=[a,b],
                                 weight=[w,z], interpolated_rate_jump=abs(weight)*math.hypot(*value)))
    return dict(passive_byte_match=True,faces=faces,accepted_trace_samples=len(by_step),
                switches=switches,max_interpolated_rate_jump=max(
                    (row["interpolated_rate_jump"] for row in switches),default=0.))


def review(root):
    pins = json.loads((root/"index.json").read_bytes())
    profile = pins.get("profile","legacy")
    require(profile in ("legacy", "directional", "directional-low-beta", "projected-low-beta"),
            "explicit affine transport profile")
    low_beta = profile in ("directional-low-beta", "projected-low-beta")
    scheme, command = {
        "legacy": (SCHEME, "shared-face-cubic-affine"),
        "directional": (DIRECTIONAL_SCHEME, "shared-face-cubic-directional"),
        "directional-low-beta": (DIRECTIONAL_SCHEME, "shared-face-cubic-directional"),
        "projected-low-beta": (PROJECTED_SCHEME, "shared-face-cubic-projected"),
    }[profile]
    wave_arg, wave_name = ("travelling-low-beta", "TravellingLowBeta") if low_beta else ("travelling", "Travelling")
    distance_scales = (dict(q_scales=(*Q_SCALES[:4], LOW_BETA_ENERGY),
                            pressure_scale=LOW_BETA_PRESSURE) if low_beta else {})
    catalog, sites = read_catalog(root/"catalog.txt")
    require(set(pins["cases"]) == set(CASES), "exact nine-case review inventory")
    measured, outcomes, uuids = {}, {}, set()
    for label, choice in CASES.items():
        method, count, boost = choice
        pin = pins["cases"][label]
        proof = json.loads((root/(label+".json")).read_bytes())
        case = proof["observed"]["case"]
        uid = proof["workflow"]["uuid"]
        packed = (root/(label+".gz")).read_bytes()
        require(digest(packed) == pin["compressed"] == proof["compressed"]["sha256"]
                and uid == pin["workflow"] and str(UUID(uid)) == uid and uid not in uuids
                and case["catalog_sha256"] == digest(catalog)
                and (case["source"], case["build"], case["binary"]) == (pins["source"], pins["build"], pins["binary"])
                and (case["method"], case["steps"], case["boost"], case["label"]) == (*choice, label)
                and case.get("profile","legacy") == profile
                and case["args"] == [f"{command}-{method}", wave_arg, "catalog.txt",
                                     "2", str(count), str(boost)]
                and proof["complete"] is True and proof["observed"]["returncode"] == 0
                and proof["observed"]["timed_out"] is False, "native case, catalog and exact transport")
        uuids.add(uid)
        raw = gzip.decompress(packed)
        require(digest(raw) == proof["observed"]["stdout_sha256"]
                and len(raw) == proof["observed"]["native_stdout_bytes"], "same observed raw stdout")
        data = read_run(raw, choice, sites, scheme, wave_name)
        measured[label] = data
        outcome = check_run(choice, data, sites)
        if low_beta:
            initial = low_beta_initial(data[0], BOOSTS[boost])
            outcome["low_beta_initial"] = initial
            outcome["passed"] = outcome["passed"] and initial["passed"]
        outcomes[label] = outcome
    if low_beta:
        require(all(measured[label][0] == measured["heun-1"][0]
                    for label, choice in CASES.items() if not choice[2]),
                "identical unboosted low-beta initial integrals")
    coarse, fine = measured["rk4-32"][2], measured["rk4-64"][2]
    errors = {"predictor":{}, "final":{}}
    uncertainty = {"predictor":{}, "final":{}}
    geometries = []
    energies = {}
    initial_eb = math.fsum(c.eb for c in measured["heun-1"][0].values())
    for n in LEVELS:
        for label, t in (("predictor", END/n), ("final", END)):
            intervals = n if label == "predictor" else 1
            ref = fine["reference",64//intervals]
            uncertainty[label][n], geom = distance(ref, coarse["reference",32//intervals], t,
                                                    **distance_scales)
            geometries.append(geom)
            native = measured[f"heun-{n}"]
            errors[label][n], geom = distance(
                ref, native[2]["predictor",1] if label == "predictor" else native[1],
                t, **distance_scales)
            geometries.append(geom)
            if label == "final":
                de = [native[1][owner].eb-c.eb for owner,c in ref.items()]
                energies[n] = dict(signed=math.fsum(de)/initial_eb, absolute=math.fsum(map(abs,de))/initial_eb)
    norms = ("B","A","Q")
    orders = {label:{key:order([table[n][key] for n in LEVELS]) for key in norms}
              for label,table in errors.items()}
    temporal = all(orders[label][k] is not None and orders[label][k] >= 1.8
                   and all(uncertainty[label][n][k] <= 1e-10
                           and errors[label][n][k] > uncertainty[label][n][k] for n in LEVELS)
                   for label in errors for k in norms)
    boost_rows = {i: [distance(measured["heun-4"][which], measured[f"boost-{i}"][which],
                               t, BOOSTS[i], **distance_scales)
                      for which,t in ((0,0.),(1,END))] for i in (1,2)}
    frame = all(g <= 2e-11 and max(err[k] for k in ("B","Q","pressure")) <= 1e-8
                for rows in boost_rows.values() for err,g in rows)
    partition = all(max(abs(row["signed"]),row["absolute"]) <= 1e-3 for row in energies.values())
    manifest = dict(schema="openmhd-cubic-affine-review-v1", source=pins["source"], native_uuids=sorted(uuids),
                cases=outcomes, errors=errors, reference_difference=uncertainty,
                orders=orders, temporal=temporal, geometry=max(geometries),
                boosts=boost_rows, frame=frame, energies=energies, partition=partition,
                passed=all(row["passed"] for row in outcomes.values()) and max(geometries) <= 2e-11
                       and temporal and frame and partition,
                full_cf_qualification=False)
    if profile == "directional":
        trace = legacy_donor_trace(root,pins,catalog,sites)
        require(pins["legacy_trace"] not in uuids and pins["legacy_baseline"] not in uuids,
                "separate legacy, traced and directional identities")
        manifest.update(profile=profile,legacy_donor_trace=trace)
    if low_beta:
        manifest.update(profile=profile, analytic_beta=0.01,
                        analytic_pressure=LOW_BETA_PRESSURE, q_scales=distance_scales["q_scales"])
    return manifest


if __name__ == "__main__":
    folder, output = map(Path, sys.argv[1:])
    verdict = review(folder)
    with output.open("x") as stream:
        json.dump(verdict, stream, indent=2, allow_nan=False)
        stream.write("\n")
