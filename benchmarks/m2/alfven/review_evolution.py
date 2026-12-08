"""Measure a full-period C02 wave against an independent reference on its actual endpoint cells."""
import argparse
from array import array
from collections import Counter
from fractions import Fraction as F
import gzip
import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryFile
from uuid import UUID

from evolution_inputs import (COMPACT_PROJECTED_INITIAL, FACE_RECONSTRUCTIONS, RESIDUAL_PROFILES,
                              RIGID_REST_FRAME, RIGID_VELOCITY, boost_velocity, catalog_rows,
                              evolution_profile, sha, verify_selection)
from fourier_cell import tau_interval
from initial_geometry import harmonic, require
from jitter_geometry import FixedCartesianCover, PeriodicCover
from jitter_reference import FacePairs, cells
from oblique_wave import AMPLITUDE, END, GAMMA, GUIDE, K, phase_at_time, point, primitive
from review_initial import BUDGET_LIMIT, LOCAL_LIMIT, MEAN_LIMIT, cycle_error, field_values, maximum, number


def phase_rotation(time, parallel, boost=(0., 0., 0.)):
    low, high = phase_at_time(time, parallel)
    shift = F(time) * sum(F(b)*k for k,b in zip(K,boost))
    low, high = low-shift, high-shift
    middle = (low + high) / 2
    c0, c1, s0, s1 = harmonic((middle,)*4)
    error = tau_interval()[1] * (high - low) / 2
    return c0 - error, c1 + error, s0 - error, s1 + error


def rotated_mean(bounds, rotation, parallel):
    c0, c1, s0, s1 = map(F, bounds)
    require(0 <= c1-c0 <= F(1, 1 << 94) and 0 <= s1-s0 <= F(1, 1 << 94), "cell harmonic enclosure")
    a, b, c, d = rotation

    def product(x0, x1, y0, y1):
        products = (x0*y0, x0*y1, x1*y0, x1*y1)
        return min(products), max(products)

    cc, ss = product(c0,c1,a,b), product(s0,s1,c,d)
    sc, cs = product(s0,s1,a,b), product(c0,c1,c,d)
    cosine, sine = (cc[0]-ss[1],cc[1]-ss[0]), (sc[0]+cs[0],sc[1]+cs[1])
    require(max(cosine[1]-cosine[0], sine[1]-sine[0]) <= F(1,1 << 90), "time-shifted harmonic enclosure")
    return primitive(float(sum(cosine)/2), float(sum(sine)/2), parallel)


def initial_scales(totals):
    momentum = totals[0]*math.sqrt(2*totals[4]/totals[0])
    return [totals[0], momentum, momentum, momentum, totals[4]]


def check_motion(owner, position, winding, start, velocity, elapsed, steps):
    # A displacement multiplication and at most three wrapped unit-box additions
    # per accepted step. The sum of the actual binary64 dt words is exact here.
    for p, w, x, v in zip(position, winding, start, velocity):
        require(0 <= p < 1 and -(1 << 63) <= w < (1 << 63), owner+" wrapped position or winding")
        if v == 0:
            require(p == x and w == 0, owner+" stationary generator coordinate")
        else:
            distance = v*elapsed
            allowance = (4*steps + 2*abs(distance))*F(1,1 << 52)
            require(abs(p + w - x - distance) <= allowance, owner+" lifted endpoint is off its prescribed trajectory")


def read_stage(row, step, label, t0, cap, end):
    require(len(row) == 38 and row[:3] == [b"STAGE", str(step).encode(), label], "missing or reordered Heun stage")
    iterations, auxiliary, exchanges = map(int,row[3:6])
    winding = tuple(map(int,row[6:9]))
    z = list(map(number,row[9:]))
    old, new, dt, limit, rhs, residual, gcl = z[:7]
    require(old == t0 and new == t0+dt and 0 < dt == min(limit,cap,end-t0) and t0 < new <= end,
            "noncontiguous stage time, CFL limit or time cap")
    require(iterations >= 0 and auxiliary > 0 and exchanges > 0 and min(rhs,residual,gcl) >= 0,
            "invalid stage solver or geometry diagnostics")
    require(all(0 <= v < 1 for v in z[17:20]) and all(-(1 << 63) <= w < (1 << 63) for w in winding),
            "wrapped auxiliary origin")
    require(all(abs(signed) <= absolute for signed,absolute in zip(z[23:26],z[26:29])), "stage transfer signs")
    return z


class RawLines:
    """Bind each pass, including the polygons skipped during the position scan, to the native receipt."""
    def __init__(self, stream):
        self.stream = stream
        self.hash = hashlib.sha256()
        self.counts = Counter()
        self.size = 0

    def line(self):
        raw = self.stream.readline()
        if not raw:
            return b""
        require(raw.endswith(b"\n"), "incomplete native record")
        tag = raw.partition(b" ")[0].strip().decode("ascii")
        self.counts[tag] += 1
        self.hash.update(raw)
        self.size += len(raw)
        return raw

    def finish(self, native):
        require(not self.line() and self.hash.hexdigest() == native["stdout_sha256"] and self.size == native["native_stdout_bytes"]
                and dict(self.counts) == native["counts"], "native stdout hash, length or record counts")


def header(line, case, parallel):
    fields = line.split()
    profile = evolution_profile(case)
    tag = b"m2c-oblique-alfven-v1" if profile is None else b"m2c-oblique-alfven-" + profile.encode()
    if case.get("frame") == RIGID_REST_FRAME:
        tag += b"-" + RIGID_REST_FRAME.encode()
    require(len(fields) == 18 and fields[:4] == [tag, case["wave"].capitalize().encode(),
            str(case["threads"]).encode(), str(case["cap_count"]).encode()], "wave evolution header or selection")
    z=list(map(number,fields[4:]))
    expected = [END,GAMMA,math.sqrt(1+AMPLITUDE**2),*GUIDE,
                *(parallel*x+b for x,b in zip(GUIDE,boost_velocity(case)))]
    require(z[0] == END and maximum(z[:9],expected) <= LOCAL_LIMIT and all(s>0 for s in z[9:]), "wave scales")
    return z[9:]


def snapshot_header(line, step, owners, time):
    fields = line.split()
    require(len(fields) == 5 and fields[:3] == [b"SNAPSHOT",str(step).encode(),str(owners).encode()]
            and number(fields[4]) == time, "snapshot step, owners or physical time")
    faces = int(fields[3])
    require(faces>0, "empty endpoint face inventory")
    return faces


def rounded_unit_lift(lifted):
    winding = math.floor(lifted)
    return F(float(lifted - winding)) + winding


def positions(stream, original, velocity, step, elapsed, *, starting_winding=None,
              once_rounded=False, round_primary=False):
    require(not round_primary or once_rounded, "primary rounding requires a split periodic translation")
    points, windings = {}, {}
    mass = [array("d") for _ in range(5)]
    row = stream.line()
    for owner, start in original.items():
        fields = row.split()
        require(len(fields) == 40 and fields[:2] == [b"CELL", owner.encode()], "native owner or cell width")
        w = tuple(map(int, fields[2:5]))
        p = tuple(F(number(x)) for x in fields[5:8])
        anchor = (0, 0, 0) if starting_winding is None else starting_winding[owner]
        if step == 0:
            require(w == anchor and p == start, owner+" different original generator")
        elif once_rounded:
            expected = tuple(F(float(x + image + elapsed * v))
                             for x, image, v in zip(start, anchor, velocity[owner]))
            if round_primary:
                expected = tuple(map(rounded_unit_lift, expected))
            require(all(0 <= point < 1 and -(1 << 63) <= image < (1 << 63)
                        for point, image in zip(p, w))
                    and tuple(x + image for x, image in zip(p, w)) == expected,
                    owner+" different rounded split translation")
        elif starting_winding is None:
            check_motion(owner, p, w, start, velocity[owner], elapsed, step)
        else:
            require(all(-(1 << 63) <= axis < (1 << 63) for axis in w), owner+" invalid winding")
            relative = tuple(axis - prior for axis, prior in zip(w, anchor))
            # The frozen trajectory multiplies one displacement from this anchor.
            check_motion(owner, p, relative, start, velocity[owner], elapsed, 1)
        points[owner], windings[owner] = p,w
        for bucket, token in zip(mass, fields[12:17]):
            bucket.append(number(token))
        row = stream.line()
        while row.startswith(b"POLYGON "):
            row = stream.line()
    require(row.split() == [b"END_SNAPSHOT",str(step).encode()], "snapshot termination or extra owner")
    return points, windings, list(map(math.fsum,mass))


def scan(stream, original, velocity, case, native, parallel):
    scales = header(stream.line(),case,parallel)
    quadratic = evolution_profile(case) in FACE_RECONSTRUCTIONS
    snapshot_header(stream.line(),0,len(original),0.)
    _, _, baseline = positions(stream,original,velocity,0,F(0))
    require(baseline[0]>0 and baseline[4]>0 and maximum(scales,initial_scales(baseline)) <= LOCAL_LIMIT,
            "reported budget scales do not match the initial gas integrals")
    cap = END/case["cap_count"]
    time, elapsed, steps = 0., F(0), 0
    extrema = dict(gas_budget=0., mean_field=0., gcl=0., solve_residual=0.,
                   minimum_pressure=math.inf, minimum_density=math.inf)
    if quadratic:
        extrema["quadratic_face_fallbacks"] = 0
    last = None
    while time < END:
        steps += 1
        predictor = read_stage(stream.line().split(),steps,b"predictor",time,cap,END)
        corrector = read_stage(stream.line().split(),steps,b"corrector",time,cap,END)
        if quadratic:
            row = stream.line().split()
            require(len(row) == 4 and row[:2] == [b"FACE_RECONSTRUCTION",str(steps).encode()]
                    and all(word.isdigit() for word in row[2:]), "missing or invalid face reconstruction counts")
            extrema["quadratic_face_fallbacks"] += sum(map(int, row[2:]))
        require(predictor[:4] == corrector[:4], "predictor and corrector used different steps")
        for z in (predictor,corrector):
            extrema["gas_budget"] = max(extrema["gas_budget"], *(abs(a-b)/s for a,b,s in zip(z[9:14],baseline,scales)))
            extrema["mean_field"] = max(extrema["mean_field"],math.dist(z[14:17],GUIDE)/math.sqrt(1+AMPLITUDE**2))
            extrema["gcl"] = max(extrema["gcl"],z[6])
            extrema["solve_residual"] = max(extrema["solve_residual"],z[5])
            extrema["minimum_density"] = min(extrema["minimum_density"],z[7])
            extrema["minimum_pressure"] = min(extrema["minimum_pressure"],z[8])
        time = corrector[1]
        elapsed += F(corrector[2])
        last = corrector
    snapshot_header(stream.line(),steps,len(original),END)
    final,winding,totals = positions(stream,original,velocity,steps,elapsed)
    require(all(abs(a-b)/s <= LOCAL_LIMIT for a,b,s in zip(totals,last[9:14],scales)),
            "final conserved integrals disagree with the accepted corrector")
    stream.finish(native)
    return steps,elapsed,final,winding,baseline,scales,extrema,last


def compare_cell(z, cell, rotation, time, parallel, boost=(0., 0., 0.), *, projected_initial=False):
    v = cell["volume"]
    volume = z[6]
    q = z[7:12]
    rho, pressure = z[19:21]
    require(z[:3] == cell["position"] and v>0 and volume>0 and q[0]>0 and rho>0 and pressure>0,
            "cell position, volume or positive gas state")
    require(abs(volume-v)/v<=LOCAL_LIMIT and maximum(z[3:6],cell["centroid_offset"])<=LOCAL_LIMIT,
            "independent endpoint volume or centroid")
    ref = rotated_mean(cell["harmonic_bounds"],rotation,parallel)
    centroid = [x+d for x,d in zip(cell["position"],cell["centroid_offset"])]
    if any(boost):
        centroid = [x-b*time for x,b in zip(centroid,boost)]
    a = point(centroid,time,parallel)["potential"]
    reference_q = [v*k for k in (1.,*ref["velocity"],ref["energy_density"])]
    if any(boost):
        reference_q[4] += math.fsum(b*p for b,p in zip(boost,reference_q[1:4])) + .5*v*math.fsum(b*b for b in boost)
        reference_q[1:4] = [p+v*b for p,b in zip(reference_q[1:4],boost)]
    require(maximum(z[21:26],reference_q)/v<=LOCAL_LIMIT and maximum(z[26:29],ref["magnetic"])<=LOCAL_LIMIT
            and maximum(z[29:32],a)<=LOCAL_LIMIT, "exported analytic references disagree with the independent cell")
    recovered = (GAMMA-1)*(q[4]/volume-.5*(sum(p*p for p in q[1:4])/(q[0]*volume)+sum(b*b for b in z[16:19])))
    require(abs(rho-q[0]/volume)<=LOCAL_LIMIT and abs(recovered-pressure)<=LOCAL_LIMIT, "reported primitive closure")
    if time == 0:
        if any(boost):
            require(maximum(q,reference_q)/v <= LOCAL_LIMIT and abs(rho-1.) <= LOCAL_LIMIT
                    and abs(z[15]) <= LOCAL_LIMIT, "boosted analytic initialization")
            if not projected_initial:
                require(maximum(z[12:15], a) <= LOCAL_LIMIT, "boosted centroid potential")
        else:
            field_values(z,cell,parallel,projected_initial=projected_initial)
    return math.dist(z[16:19],ref["magnetic"]), math.dist(z[12:15],a)


class SnapshotMeasurement:
    def __init__(self, stream, cover, step, time, parallel, baseline, scales, boost, observe_cell, *,
                 projected_initial=False):
        self.stream = stream
        self.step = step
        self.time = time
        self.parallel = parallel
        self.baseline = baseline
        self.scales = scales
        self.boost = boost
        self.observe_cell = observe_cell
        self.projected_initial = projected_initial
        self.nfaces = snapshot_header(stream.line(), step, len(cover.points), time)
        self.seen = bytearray(self.nfaces)
        self.pending = {}
        self.sums = [array("d") for _ in range(14)]
        self.minima = [math.inf, math.inf]
        self.rotation = phase_rotation(time, parallel, boost)

    def add_cell(self, cell, winding, expected):
        owner = cell["id"]
        fields = self.stream.line().split()
        require(len(fields)==40 and fields[:2]==[b"CELL",owner.encode()] and tuple(map(int,fields[2:5]))==winding,
                "different cell identity or winding on measured pass")
        z = list(map(number,fields[5:]))
        error_b, error_a = compare_cell(z, cell, self.rotation, self.time, self.parallel, self.boost,
                                        projected_initial=self.projected_initial)
        if self.observe_cell is not None:
            self.observe_cell(self.step, self.time, owner, winding, z)
        v = z[6]
        vals = [v,v*error_b,v*error_a,*z[7:12],*(v*b for b in z[16:19]),*(v*d*d for d in z[32:35])]
        for column,val in zip(self.sums,vals):
            column.append(val)
        self.minima = [min(x,y) for x,y in zip(self.minima,z[19:21])]
        for _ in range(len(expected)):
            f = self.stream.line().split()
            require(len(f)>=18 and f[:2]==[b"POLYGON",owner.encode()], "polygon owner")
            index, sign = int(f[2]),int(f[3])
            peer = f[4].decode("ascii")
            image = tuple(map(int,f[5:8]))
            vertices = expected.pop((peer,image), None)
            require(vertices is not None and 0<=index<self.nfaces and self.seen[index]<2 and int(f[8])==len(vertices)
                    and len(f)==9+3*len(vertices), "periodic polygon peer, winding, handle or length")
            forward = owner<peer or (owner==peer and next((k for k in image if k),0)>0)
            require(sign == (1 if forward else -1), "outward face sign")
            xyz = list(map(number,f[9:]))
            require(cycle_error([xyz[i:i+3] for i in range(0,len(xyz),3)],vertices)<=LOCAL_LIMIT,
                    "outward polygon differs from independent bisectors")
            if self.seen[index]:
                require(self.pending.pop(index)==(peer,owner,tuple(-k for k in image)), "different owners on shared face handle")
            else:
                self.pending[index]=(owner,peer,image)
            self.seen[index]+=1

    def finish(self, count, reference_faces):
        require(not self.pending and self.seen.count(2)==self.nfaces==reference_faces, "closed oriented domain")
        require(self.stream.line().split()==[b"END_SNAPSHOT",str(self.step).encode()], "end of measured snapshot")
        result = list(map(math.fsum, self.sums))
        volume = result[0]
        require(abs(volume-1)<=LOCAL_LIMIT, "exported box volume")
        mean = [x/volume for x in result[8:11]]
        return dict(cells=count,faces=self.nfaces,time=self.time,step=self.step,volume=volume,gas=result[3:8],
                    gas_budget=max(abs(x-y)/s for x,y,s in zip(result[3:8],self.baseline,self.scales)),volume_mean_B=mean,
                    scaled_mean_drift=math.dist(mean,GUIDE)/math.sqrt(1+AMPLITUDE**2),minimum_density=self.minima[0],
                    minimum_pressure=self.minima[1],B_L1_over_amplitude=result[1]/(volume*AMPLITUDE),A_L1=result[2]/volume,
                    divergence_rms=dict(zip(("cell_ls","face_mean","face_limited"),(math.sqrt(v/volume) for v in result[11:14]))))


def measure_snapshots(cover, workers, measurements, observe_face=None, *, next_supports=None):
    pairs = FacePairs()
    earlier = measurements[:-1]
    last = measurements[-1]
    quant = 1 << 128
    volume_lo = volume_hi = count = 0
    for cell, exact_volume, exact_faces in cells(cover,workers):
        count += 1
        if next_supports is not None:
            next_supports[cell["id"]] = cell["support_identities"]
        quotient, remainder = divmod(exact_volume.numerator*quant,exact_volume.denominator)
        volume_lo += quotient
        volume_hi += quotient+bool(remainder)
        for key, sign, data in exact_faces:
            pairs.add(key,sign,data)
            if observe_face is not None and sign == 1:
                observe_face(key, data)
        winding = cover.winding[cell["id"]]
        polygons = {}
        for peer,image,vertices in cell["polygons"]:
            trajectory = tuple(j+a-b for j,a,b in zip(image,winding,cover.winding[peer]))
            polygons[(peer,trajectory)] = vertices
        for measurement in earlier:
            measurement.add_cell(cell, winding, polygons.copy())
        last.add_cell(cell, winding, polygons)
    require(count == len(cover.points) and volume_lo<=quant<=volume_hi and volume_hi-volume_lo<=count, "closed oriented domain")
    reference_faces = pairs.finish()
    return [measurement.finish(count, reference_faces) for measurement in measurements]


def snapshot(stream, cover, workers, step, time, parallel, baseline, scales, *,
             observe_face=None, boost=(0., 0., 0.), observe_cell=None, projected_initial=False,
             next_supports=None):
    measurement = SnapshotMeasurement(stream, cover, step, time, parallel, baseline, scales, boost, observe_cell,
                                      projected_initial=projected_initial)
    return measure_snapshots(cover, workers, [measurement], observe_face, next_supports=next_supports)[0]


def skip_stage_rows(stream, steps, quadratic):
    for _ in range(steps):
        for _stage in range(2):
            require(stream.line().startswith(b"STAGE "), "missing measured stage")
        if quadratic:
            require(stream.line().startswith(b"FACE_RECONSTRUCTION "), "missing measured face reconstruction")


def stationary_snapshots(stream, cover, workers, steps, parallel, baseline, scales, quadratic, boost, *,
                         projected_initial=False, observe_cell=None):
    # The initial snapshot is replayed from the same raw pass that supplies the
    # final snapshot and checks the native hash. Keep the spool off the heap.
    with TemporaryFile() as first:
        while raw := stream.line():
            first.write(raw)
            if raw.lstrip().startswith(b"END_SNAPSHOT"):
                break
        require(raw.split() == [b"END_SNAPSHOT", b"0"], "end of initial stationary snapshot")
        first.seek(0)
        skip_stage_rows(stream, steps, quadratic)
        initial = SnapshotMeasurement(RawLines(first), cover, 0, 0., parallel, baseline, scales, boost, observe_cell,
                                      projected_initial=projected_initial)
        final = SnapshotMeasurement(stream, cover, steps, END, parallel, baseline, scales, boost, observe_cell)
        return measure_snapshots(cover, workers, [initial, final])


def measure(file, case, native, original, velocity, workers, *, observe_cell=None):
    parallel = {"travelling":0,"standing":1}[case["wave"]]
    boost = boost_velocity(case)
    require(type(workers) is int and 1<=workers<=case["threads"],"declared review workers")
    with gzip.GzipFile(fileobj=file) as gz:
        steps,elapsed,final,winding,baseline,scales,extrema,last = scan(RawLines(gz),original,velocity,case,native,parallel)
    stationary = all(not any(speed) for speed in velocity.values())
    cartesian = FixedCartesianCover(case["n"], original) if case.get("mesh") == "regular" and stationary else None
    require(cartesian is None or (final == original and winding == cartesian.winding),
            "stationary Cartesian endpoint")
    file.seek(0)
    with gzip.GzipFile(fileobj=file) as gz:
        stream=RawLines(gz)
        header(stream.line(),case,parallel)
        profile = evolution_profile(case)
        quadratic = profile in FACE_RECONSTRUCTIONS
        projected = profile == COMPACT_PROJECTED_INITIAL
        starting = cartesian or PeriodicCover(case["n"],original)
        if case.get("mesh") == "jitter" and stationary and final == original and winding == starting.winding:
            a,b = stationary_snapshots(stream, starting, workers, steps, parallel, baseline, scales, quadratic, boost,
                                       projected_initial=projected, observe_cell=observe_cell)
        else:
            a=snapshot(stream,starting,workers,0,0.,parallel,baseline,scales,boost=boost,observe_cell=observe_cell,
                       projected_initial=projected)
            skip_stage_rows(stream, steps, quadratic)
            rigid = RIGID_VELOCITY if case["motion"] == "rigid" else (0., 0., 0.)
            shift=tuple((F(x)+F(b))*elapsed for x,b in zip(rigid,boost))
            end=cartesian or PeriodicCover(case["n"],final,original=original,winding=winding,translation=shift)
            b=snapshot(stream,end,workers,steps,END,parallel,baseline,scales,boost=boost,observe_cell=observe_cell)
        stream.finish(native)
    require(maximum(b["volume_mean_B"],last[14:17])<=LOCAL_LIMIT and
            maximum([b["minimum_density"],b["minimum_pressure"]],last[7:9])<=LOCAL_LIMIT,
            "final magnetic mean or minima disagree with accepted corrector")
    checks = physical_checks(a, b, extrema)
    return dict(initial=a,final=b,heun_stages=2*steps,extrema=extrema,checks=checks,passed=all(checks.values()))


def physical_checks(initial, final, stages):
    def extrema(key, *rows):
        values = [row[key] for row in rows]
        require(all(type(x) in (float, int) and math.isfinite(x) for x in values), "nonfinite " + key)
        return min(values), max(values)

    def bounded(key, limit, *rows):
        low, high = extrema(key, *rows)
        return 0 <= low <= high <= limit

    checks = dict(
        gas_budgets=bounded("gas_budget", BUDGET_LIMIT, initial, final, stages),
        mean_field=bounded("scaled_mean_drift", MEAN_LIMIT, initial, final)
                   and bounded("mean_field", MEAN_LIMIT, stages),
        positive_stages=all(extrema(k, initial, final, stages)[0] > 0
                            for k in ("minimum_density", "minimum_pressure")),
        gcl=bounded("gcl", 1e-12, stages),
        projection=bounded("solve_residual", 1e-9, stages),
    )
    if "quadratic_face_fallbacks" in stages:
        count = stages["quadratic_face_fallbacks"]
        require(type(count) is int and count >= 0, "invalid recorded face fallback count")
        checks["quadratic_face_coverage"] = count == 0
    return checks


def read(path):
    return json.loads(path.read_bytes())


def verify_uploads(inputs, outputs, service, case, required_inputs=()):
    inventory = (outputs/"inputs.json").read_bytes()
    originals = json.loads(inventory)
    require(originals["uuid"] == service["uuid"] and sha(inventory) == service["inputs"], "original input receipt")
    files = originals["files"]
    for name, meta in files.items():
        require(name == Path(name).name and name not in ("", ".", ".."), "invalid original input filename")
        path = inputs/name
        require(meta == {"bytes": path.stat().st_size, "sha256": sha(path.read_bytes())}, "uploaded " + name)
    require(files["reana.yaml"]["sha256"] == service["spec"] and files["case.json"]["sha256"] == sha((inputs/"case.json").read_bytes())
            and files["run.py"]["sha256"] == case["runner"], "native workflow specification, case or runner")
    require(files["program.gz"]["sha256"] == sha((inputs/"program.gz").read_bytes())
            and sha(gzip.decompress((inputs/"program.gz").read_bytes())) == case["binary"], "native executable")
    if "parts.json" in files:
        for name, meta in read(inputs/"parts.json").items():
            require(name == Path(name).name and name not in ("", ".", ".."), "invalid logical input filename")
            size = 0
            digest = hashlib.sha256()
            for part, count, pin in meta["parts"]:
                require(files[part] == {"bytes": count, "sha256": pin}, "original logical input piece")
                digest.update((inputs/part).read_bytes())
                size += count
            require(size == meta["bytes"] and digest.hexdigest() == meta["sha256"] == sha((inputs/name).read_bytes()),
                    "restored logical input " + name)
    linked = set(files) | (set(read(inputs/"parts.json")) if "parts.json" in files else set())
    require({"catalog.txt", "catalog.json", "mesh-index.json", *required_inputs} <= linked, "native wave inputs")


def reference_positions(inputs, case):
    catalog = (inputs/"catalog.txt").read_bytes()
    verify_selection(case,catalog,(inputs/"catalog.json").read_bytes(),(inputs/"mesh-index.json").read_bytes())
    original, velocity = {}, {}
    boost = boost_velocity(case)
    for prefix, xyz, speeds in catalog_rows(catalog,case["n"]):
        owner=prefix.split()[1].decode("ascii")
        original[owner]=tuple(map(F,xyz))
        velocity[owner]=tuple(F(float(v)+b) for v,b in zip(speeds.split(),boost))
    return original, velocity


def verify_capture(inputs, outputs, case, required_inputs=()):
    terminal,service,native=(read(outputs/n) for n in ("terminal.json","service.json","result.json"))
    uid=str(UUID(service["uuid"]))
    require(terminal["id"]==uid and terminal["workflow"]==service["workflow"] and terminal["status"]=="finished"
            and terminal["version"]==1 and native["case"]==case and type(native["returncode"]) is int
            and native["returncode"]==0 and native["timed_out"] is False, "completed original native wave")
    verify_uploads(inputs, outputs, service, case, required_inputs)
    for name in ("result.json","stderr.txt"):
        body=(outputs/name).read_bytes()
        require(service["outputs"][name]=={"bytes":len(body),"sha256":sha(body)}, "downloaded "+name)
    require(native["stderr_sha256"]==sha((outputs/"stderr.txt").read_bytes()), "original native stderr")
    return uid, service, native


def verify_parts(file, parts, prefix):
    require(bool(parts), "empty native " + prefix + " stream")
    for i in range(len(parts)):
        meta = parts[f"{prefix}.part{i:04d}"]
        require(type(meta["bytes"]) is int and 0<meta["bytes"]<=700_000, "native part length")
        body = file.read(meta["bytes"])
        require(len(body)==meta["bytes"] and sha(body)==meta["sha256"], "original " + prefix + " part")
    require(not file.read(1), "extra native " + prefix + " data")
    file.seek(0)


def review(inputs, outputs, workers, *, observe_cell=None):
    case = read(inputs/"case.json")
    original, velocity = reference_positions(inputs, case)
    uid, service, native = verify_capture(inputs, outputs, case)
    with (outputs/"stdout.gz").open("rb") as file:
        verify_parts(file, native["parts"], "stdout")
        science=measure(file,case,native,original,velocity,workers,observe_cell=observe_cell)
    return dict(schema="m2c-full-period-wave-v1",workflow=uid,case=case,raw_sha256=native["stdout_sha256"],
                native_result_sha256=service["outputs"]["result.json"]["sha256"],**science)


NEWTON_PERIOD_SCHEMA = "m2c-newton-full-period-wave-v1"


def newton_period_ids(origin):
    digests = ("input_manifest_sha256", "native_stdout_sha256", "review_sha256")
    for field in digests:
        digest = origin[field]
        require(type(digest) is str and len(digest) == 64
                and all(c in "0123456789abcdef" for c in digest),
                "invalid Newton period " + field)
    if origin["kind"] == "login":
        return ["newton-login:" + origin["native_stdout_sha256"]]
    if origin["kind"] == "slurm":
        native = [origin["native_job_id"]]
    else:
        require(origin["kind"] == "slurm-chain", "unknown Newton period execution kind")
        native = origin["native_job_ids"]
        require(type(native) is list and len(native) >= 2, "ordered Newton Slurm segment jobs")
    reviewer = origin["review_job_id"]
    for job in (*native, reviewer):
        require(type(job) is str and job.isascii() and job.isdecimal()
                and job[0] != "0", "invalid Newton Slurm job identity")
    require(reviewer not in native, "Newton native period and independent review share a job")
    require(len(native) == len(set(native)), "duplicate Newton Slurm segment jobs")
    return ["newton-slurm:" + job for job in native]


def newton_period(case, science, origin):
    newton_period_ids(origin)
    return dict(schema=NEWTON_PERIOD_SCHEMA, case=case, origin=origin, **science)


def read_newton_period(case_file, review_file, input_manifest, origin_file):
    case, origin = read(case_file), read(origin_file)
    reviewed_bytes = review_file.read_bytes()
    require(sha(reviewed_bytes) == origin["review_sha256"]
            and sha(input_manifest.read_bytes()) == origin["input_manifest_sha256"],
            "Newton period review or inputs differ from the captured receipts")
    reviewed = json.loads(reviewed_bytes)
    if origin["kind"] == "slurm-chain":
        require(reviewed["schema"] == "m2c-slurm-rigid-rest32-period-v1"
                and reviewed["job"] == origin["review_job_id"] and reviewed["passed"] is True,
                "original independent Newton segmented-period review")
        chain, assembled = reviewed["chain"], reviewed["assembled"]
        require([entry["job"] for entry in chain] == origin["native_job_ids"]
                and len(chain) == assembled["part_count"] == len(assembled["segments"])
                and assembled["sha256"] == origin["native_stdout_sha256"],
                "the complete original Newton segment jobs and trace")
        first, parent, time = 0, "-", 0.
        for index, (entry, proof) in enumerate(zip(chain, assembled["segments"])):
            final = index == len(chain) - 1
            marker = entry["checkpoint"]
            require({key: proof[key] for key in marker} == marker
                    and marker["first"] == first and marker["parent"] == parent
                    and marker["last"] > first and marker["finished"] is final
                    and time < marker["time"] <= END and (marker["time"] == END) is final,
                    "continuous Newton restart checkpoint chain")
            first, parent, time = marker["last"], marker["digest"], marker["time"]
        require(assembled["final_checkpoint"] == parent
                and assembled["accepted_steps"] == first == reviewed["physical"]["final"]["step"]
                and assembled["final_time"] == time == reviewed["physical"]["final"]["time"] == END,
                "exact independently reviewed Newton chain endpoint")
    else:
        require(reviewed["native"]["stdout_sha256"] == origin["native_stdout_sha256"],
                "Newton period review names a different native trace")
    if "case" in reviewed:
        require(reviewed["case"] == case, "Newton period review names a different case")
        science = reviewed["physical"]
    else:
        require(origin["kind"] == "login" and reviewed["executable"]["sha256"] == case["binary"]
                and case["build"] == "newton-login-" + reviewed["source_manifest"]["sha256"],
                "Newton login review names a different executable or build")
        science = reviewed["measurement"]
    require(science["initial"]["cells"] == science["final"]["cells"] == case["n"]**3,
            "Newton period resolution differs from the case")
    return newton_period(case, science, origin)


def period_workflows(report):
    if report["schema"] == NEWTON_PERIOD_SCHEMA:
        return newton_period_ids(report["origin"])
    if report["schema"] == "m2c-full-period-wave-v1":
        return [str(UUID(report["workflow"]))]
    mixed = report["schema"] == "m2c-segmented-full-period-wave-v2"
    require((mixed or report["schema"] == "m2c-segmented-full-period-wave-v1")
            and evolution_profile(report["case"]) in RESIDUAL_PROFILES, "full-period measurement schema")
    if mixed:
        from slurm_residual_segments import slurm_identity

    assembled = report["assembled"]
    segments, receipts = report["segments"], assembled["segments"]
    require(segments and len(segments) == len(receipts) == assembled["part_count"],
            "complete reviewed segment inventory")
    previous, first, time, parent = None, 0, 0., "-"
    ids = []
    seen_slurm = False
    for i, (segment, receipt) in enumerate(zip(segments, receipts)):
        if "slurm" in segment:
            require(mixed and "workflow" not in segment, "explicit Slurm segment origin")
            uid = slurm_identity(segment["slurm"])
            origin = dict(slurm=segment["slurm"])
            seen_slurm = True
        else:
            require(not seen_slurm, "REANA segments precede the Slurm continuation")
            uid = str(UUID(segment["workflow"]))
            origin = dict(workflow=uid)
        request = segment["request"]
        last, stop = receipt["last"], receipt["time"]
        size, digest = receipt["size"], receipt["digest"]
        require(type(receipt["first"]) is int and type(last) is int and type(request["steps"]) is int
                and type(size) is int and size > 0 and isinstance(digest, str)
                and len(digest) == 64 and all(c in "0123456789abcdef" for c in digest),
                "reviewed checkpoint identity")
        final = i == len(segments)-1
        count = last-first
        require(request["previous"] == previous and receipt["first"] == first and receipt["parent"] == parent
                and receipt["finished"] is final and time < stop <= END and (stop == END) is final
                and 0 < count <= request["steps"] and (final or count == request["steps"]),
                "contiguous reviewed checkpoint chain")
        previous = dict(**origin, step=last, bytes=size, sha256=digest)
        first, time, parent = last, stop, digest
        ids.append(uid)
    require(mixed is seen_slurm and len(ids) == len(set(ids)) and
            assembled["final_time"] == time == report["final"]["time"] == END
            and assembled["accepted_steps"] == first == report["final"]["step"]
            and assembled["final_checkpoint"] == parent, "reviewed checkpoint terminal endpoint")
    return ids


def ladder(rows):
    require(len(rows)==4, "four full-period measurements")
    require(all("boost" not in r["case"] for r in rows), "B01 boost comparisons use their own reduction")
    rows=sorted(rows,key=lambda r:r["case"]["n"])
    origins = [period_workflows(row) for row in rows]
    ids = [uid.removeprefix("newton-slurm:").removeprefix("slurm/") for chain in origins for uid in chain]
    require([r["case"]["n"] for r in rows]==[8,16,32,64] and len(set(ids))==len(ids),
            "four distinct original resolutions and native workflows")
    def family(r):
        case=r["case"]
        ratio,rest=divmod(case["cap_count"],case["n"])
        require(not rest and ratio in (16,32),"registered timestep cap")
        return (case["wave"], case["mesh"], case["motion"], ratio, case["source"], case["binary"],
                evolution_profile(case), case.get("frame"), boost_velocity(case))
    expected = family(rows[0])
    require(all(family(r)==expected for r in rows),
            "mixed wave, mesh, motion, cap, induction profile, face reconstruction or native generation")
    for r in rows:
        case=r["case"]
        require(r["final"]["cells"]==case["n"]**3 and r["final"]["time"]==END and
                r["initial"]["cells"]==case["n"]**3 and r["initial"]["time"] == 0 and r["initial"]["step"]==0 and
                r["final"]["step"]>=case["cap_count"] and r["heun_stages"]==2*r["final"]["step"],"incomplete final endpoint")
        require(("quadratic_face_fallbacks" in r["extrema"]) == (expected[6] in FACE_RECONSTRUCTIONS),
                "missing or unexpected quadratic reconstruction counts")
        checks = physical_checks(r["initial"], r["final"], r["extrema"])
        require(r["checks"].keys() == checks.keys() and all(r["checks"][k] is v for k,v in checks.items())
                and r["passed"] is all(checks.values()), "case verdict contradicts original physical measurements")
    errors=[r["final"]["B_L1_over_amplitude"] for r in rows]
    require(all(math.isfinite(e) and e>=0 for e in errors),"invalid magnetic error")
    slope=uncertainty=None
    if all(e>0 for e in errors[1:]):
        # OLS on log2(N); the three finest abscissae are equally spaced.
        y=[math.log2(e) for e in errors[1:]]
        slope=(y[0]-y[2])/2
        center=math.fsum(y)/3
        uncertainty=math.sqrt(math.fsum((v-(center-slope*x))**2 for x,v in zip((-1,0,1),y))/2)
    checks=dict(all_cases=all(r["passed"] is True for r in rows),finest_three_order=slope is not None and slope>=1.8,
                finest_relative_error=errors[-1]<=.02)
    if expected[6] in FACE_RECONSTRUCTIONS:
        profile = {"face_reconstruction": expected[6]}
    else:
        profile = {} if expected[6] is None else {"induction_transport": expected[6]}
    if any(row["schema"] == NEWTON_PERIOD_SCHEMA for row in rows):
        schema = "m2c-full-period-wave-ladder-v3"
        provenance = dict(
            native_runs=origins,
            newton_period_origins=[row.get("origin") for row in rows],
        )
    elif any(row["schema"] == "m2c-segmented-full-period-wave-v2" for row in rows):
        schema, provenance = "m2c-full-period-wave-ladder-v3", {"native_origins": origins}
    elif any(row["schema"] == "m2c-segmented-full-period-wave-v1" for row in rows):
        schema, provenance = "m2c-full-period-wave-ladder-v2", {"native_workflows": origins}
    else:
        schema, provenance = "m2c-full-period-wave-ladder-v1", {"workflows": [r["workflow"] for r in rows]}
    builds = [r["case"].get("build") if r["schema"] == NEWTON_PERIOD_SCHEMA and r["origin"]["kind"] != "login"
              else r["case"]["build"] for r in rows]
    return dict(schema=schema,wave=expected[0],mesh=expected[1],motion=expected[2],cap_per_axis=expected[3],
                **provenance, **({"frame": expected[7]} if expected[7] is not None else {}),
                native_builds=builds, source=rows[0]["case"]["source"],binary=rows[0]["case"]["binary"],
                resolutions=[8,16,32,64],B_L1_over_amplitude=errors,finest_three_order=slope,
                slope_standard_error=uncertainty,checks=checks,passed=all(checks.values()),**profile)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    one=sub.add_parser("case")
    one.add_argument("inputs",type=Path)
    one.add_argument("outputs",type=Path)
    one.add_argument("result",type=Path)
    one.add_argument("--workers",type=int,default=1)
    newton = sub.add_parser("newton-period")
    newton.add_argument("case_file", type=Path)
    newton.add_argument("review_file", type=Path)
    newton.add_argument("input_manifest", type=Path)
    newton.add_argument("origin_file", type=Path)
    newton.add_argument("result", type=Path)
    four=sub.add_parser("ladder")
    four.add_argument("reports",nargs=4,type=Path)
    four.add_argument("result",type=Path)
    args=parser.parse_args()
    if args.command == "case":
        data = review(args.inputs, args.outputs, args.workers)
    elif args.command == "newton-period":
        data = read_newton_period(args.case_file, args.review_file, args.input_manifest, args.origin_file)
    else:
        data = ladder(list(map(read, args.reports)))
    with args.result.open("x") as dest:
        json.dump(data,dest,sort_keys=True,indent=2,allow_nan=False)
        dest.write("\n")
    raise SystemExit(0 if data["passed"] else 1)
