"""Verify the C01 uniform state and exchanges from the smooth periodic trace."""
import argparse
from fractions import Fraction
import gzip
import math
from pathlib import Path

from review_coupled_branch import audit_interval
from review_event_initial import number, require
from uniform_flow import FIELD, GAMMA, VELOCITY, UniformHistory, encoded


GEOMETRY_TOLERANCE = 2e-12


def coordinates(n):
    return {
        f"{0x433031:016x}{i:016x}": (i % n, i // n % n, i // (n * n))
        for i in range(n**3)
    }


def plane(axis, index, n):
    phase = (index + axis) % 4
    center = Fraction(8 * index + 4 + (-1, 0, 1, 0)[phase], 8 * n)
    speed = Fraction((-2, 4, -1)[axis] + (-8, 6, 2, 0)[phase], 64)
    return center, speed


def product_geometry(positions, indices, n, time):
    require(set(positions) == set(indices), "complete C01 generator coordinates")
    planes = [[None] * n for _ in range(3)]
    for owner, point in positions.items():
        for axis, (p, j) in enumerate(zip(point, indices[owner])):
            start, speed = plane(axis, j, n)
            exact = start + speed * Fraction.from_float(time)
            require(0 <= p < 1 and abs(float(exact) - p) <= GEOMETRY_TOLERANCE,
                    "prescribed C01 plane trajectory")
            observed = Fraction.from_float(p)
            old = planes[axis][j]
            require(old is None or old == observed, "separable actual plane coordinates")
            planes[axis][j] = observed
    widths, centers = [], []
    for points in planes:
        require(all(a < b for a,b in zip(points,points[1:])), "ordered fixed-support planes")
        lo = [(points[i] + points[i - 1] - (i == 0)) / 2 for i in range(n)]
        hi = [(points[i] + points[(i + 1) % n] + (i == n - 1)) / 2 for i in range(n)]
        centers.append([(a + b) / 2 for a,b in zip(lo,hi)])
        widths.append([b - a for a,b in zip(lo,hi)])
    cells, faces = {}, {}
    owner_at = {index: owner for owner,index in indices.items()}
    for owner, index in indices.items():
        sides = [widths[k][index[k]] for k in range(3)]
        centroid = [centers[k][index[k]] for k in range(3)]
        cells[owner] = float(math.prod(sides)), centroid
        for axis in range(3):
            j = index[axis]
            successor = list(index)
            successor[axis] = (j + 1) % n
            neighbor = owner_at[tuple(successor)]
            sign = 1 if j + 1 < n else -1
            image = tuple(-int(sign < 0 and k == axis) for k in range(3))
            key = min(owner, neighbor), max(owner, neighbor), image
            require(key not in faces, "one canonical periodic face in the product lattice")
            area = float(math.prod(sides[k] for k in range(3) if k != axis))
            speed = float(sign * (plane(axis, j, n)[1] + plane(axis, successor[axis], n)[1]) / 2)
            faces[key] = area, axis, sign, speed
    return cells, faces


def check_geometry(values, offsets, volume, expected):
    v, center = expected
    require(v > 0 and abs(volume - v) <= GEOMETRY_TOLERANCE * v
            and all(abs(x + dx - float(y)) <= GEOMETRY_TOLERANCE
                    for x,dx,y in zip(values,offsets,center)), "independent product volume and centroid")


def check_fluxes(faces, old, new, h, energy):
    require(len(faces) == len(old) == len(new) and set(faces) == set(old) == set(new),
            "same complete canonical face set throughout the smooth interval")
    largest = 0.
    b2 = math.fsum(b * b for b in FIELD)
    total_pressure = 1. + 0.5 * b2
    vb = math.fsum(v * b for v,b in zip(VELOCITY,FIELD))
    for key, x in faces.items():
        a0, axis, sign, speed = old[key]
        a1, axis1, sign1, speed1 = new[key]
        require((axis,sign,speed) == (axis1,sign1,speed1)
                and abs(x[0] - a0) <= GEOMETRY_TOLERANCE * a0
                and abs(x[1] - a1) <= GEOMETRY_TOLERANCE * a1, "independent face geometry")
        vn = sign * VELOCITY[axis]
        bn = sign * FIELD[axis]
        mass = vn - speed
        momentum = [v * mass + total_pressure * sign * (k == axis) - bn * b
                    for k,(v,b) in enumerate(zip(VELOCITY,FIELD))]
        expected = [mass,*momentum,energy * mass + total_pressure * vn - bn * vb,
                    *(b * mass for b in FIELD)]
        for area, rates in ((x[0],x[6:14]), (x[1],x[14:22])):
            require(area > 0, "positive stage face area")
            error = max(abs(rate / area - want) / max(1.,abs(want))
                        for rate,want in zip(rates,expected))
            largest = max(largest,error)
        require(abs(x[2] - h * a0 * speed) <= GEOMETRY_TOLERANCE * h * a0
                and abs(x[4] - h * 0.5 * (a0 + a1) * speed) <= GEOMETRY_TOLERANCE * h * max(a0,a1),
                "independent raw swept-volume quadratures")
    return largest


def fields(stream):
    return stream.readline().decode("ascii").split()


def cross(a, b):
    return [a[(k+1)%3]*b[(k+2)%3] - a[(k+2)%3]*b[(k+1)%3] for k in range(3)]


def divergence(stream, row, state, faces, field_scale):
    observed = {}
    for _ in state:
        require(len(row) == 5 and row[0] == "DIVERGENCE" and row[1] in state and row[1] not in observed,
                "one divergence record per final cell")
        observed[row[1]] = list(map(number,row[2:]))
        row = fields(stream)
    contributions = {key:[] for key in state}
    for (a,b,_),(area,axis,sign,_) in faces.items():
        flux = sign * area * 0.5 * (state[a]["b"][axis] + state[b]["b"][axis])
        contributions[a].append(flux)
        contributions[b].append(-flux)
    error = 0.
    for key, values in observed.items():
        v = state[key]["v"]
        replay = math.fsum(contributions[key]) / v
        error = max(error,abs(replay-values[1]) * v**(1./3.) / field_scale)
    require(error <= GEOMETRY_TOLERANCE, "independent final arithmetic-mean face divergence")
    total = math.fsum(c["v"] for c in state.values())
    stats = {
        name:dict(rms=math.sqrt(math.fsum(state[k]["v"]*y[j]**2 for k,y in observed.items()) / total),
                  max_abs=max(abs(y[j]) for y in observed.values()))
        for j,name in enumerate(("cell_ls","face_mean","face_limited"))
    }
    return row,stats,error


def inspect(stream, n, steps, cfl_ladder=False):
    require(n in (4,8) and steps in (10,20,40), "registered smooth C01 selection")
    header = fields(stream)
    schedule = None
    if cfl_ladder:
        require(len(header) == 5 and header[:3] == ["m2c-c01-smooth-cfl-v2",str(n),str(steps)],
                "CFL-refined trace header and selection")
        actual = int(header[3])
        limit = number(header[4])
        factor, remainder = divmod(actual,steps)
        require(0 < actual <= (2**32-1)//10 and remainder == 0 and factor > 0
                and factor & (factor-1) == 0 and math.isfinite(limit) and limit > 0.,
                "positive exact dyadic CFL subdivision")
        reserve = 0.5 * limit
        require(1. / (100*factor) <= reserve and (factor == 1 or 1. / (50*factor) > reserve),
                "smallest dyadic subdivision under half the measured initial CFL bound")
        schedule = dict(nominal_steps=steps, accepted_steps=actual, factor=factor, initial_cfl_limit=limit)
        steps = actual
    else:
        require(header == ["m2c-c01-smooth-v1",str(n),str(steps)], "trace header and selection")
    origin = fields(stream)
    require(len(origin) == 10 and origin[0] == "ORIGIN", "actual initial auxiliary origin")
    initial_origin = [float(w)+number(x) for w,x in zip(map(int,origin[1:4]),origin[4:7])]
    require(list(map(number,origin[7:])) == [0.] * 3, "initial gauge")
    indices = coordinates(n)
    history = UniformHistory(indices)
    initial = {}
    for _ in range(len(indices)):
        row = fields(stream)
        require(len(row) == 24 and row[0] == "INITIAL" and row[1] in indices
                and row[1] not in initial, "unique original owner state")
        initial[row[1]] = list(map(number,row[2:]))
    cells,faces = product_geometry({k:x[:3] for k,x in initial.items()},indices,n,0.)
    for k,x in initial.items():
        require(x[3:6] == [float(plane(axis,j,n)[1]) for axis,j in enumerate(indices[k])],
                "prescribed initial generator velocity")
        check_geometry(x[:3],x[6:9],x[9],cells[k])
    history.stages["initial"] = history.stage(
        "initial",0,((key,x[9],x[10:15],x[19:22],None,x[15:18],x[18]) for key,x in initial.items())
    )
    old = {key:dict(v=x[9],q=x[10:15],b=x[19:22]) for key,x in initial.items()}
    q0 = [math.fsum(c["q"][k] for c in old.values()) for k in range(5)]
    row = fields(stream)
    prev_epoch, area_records = None, None
    maxima = [0.] * 3
    max_flux = max_origin = max_gauge = 0.
    smallest = min(v for v,_ in cells.values())
    deformed = False
    gauge_rate = cross(VELOCITY,FIELD)
    for right in range(1,steps+1):
        left = right - 1
        require(len(row) == 8 and row[:3] == ["INTERVAL",str(left),str(right)],"exact accepted interval")
        e0,e1 = map(int,row[3:5])
        a,b,h = map(number,row[5:])
        require(e0 != e1 and (prev_epoch is None or e0 == prev_epoch)
                and a == left / (10*steps) and b == right / (10*steps) and h == b-a and h > 0,
                "connected geometry epochs and declared physical clock")
        prev_epoch = e1
        block, raw_cells, raw_faces = [],{},{}
        row = fields(stream)
        while row and row[0] not in ("INTERVAL","DIVERGENCE","COMPLETE"):
            block.append(row)
            if row[0] == "CELL":
                require(len(row) == 49 and row[2] not in raw_cells and list(map(int,row[3:6])) == [0]*3,
                        "smooth periodic owner and winding")
                raw_cells[row[2]] = list(map(number,row[6:13]))
            elif row[0] == "FACE":
                require(len(row) == 62,"actual oriented face record")
                key = row[3],row[4],tuple(map(int,row[5:8]))
                require(key not in raw_faces,"one observed face exchange")
                raw_faces[key] = list(map(number,row[8:]))
            elif row[0] == "STAGE":
                require(len(row) == 22,"origin and gauge record at each stage")
                lifted = [float(w)+number(x) for w,x in zip(map(int,row[5:8]),row[16:19])]
                gauge = list(map(number,row[19:22]))
                max_origin = max(max_origin, *(abs(x-x0-b*v) for x,x0,v in zip(lifted,initial_origin,VELOCITY)))
                max_gauge = max(max_gauge, *(abs(x-b*g) for x,g in zip(gauge,gauge_rate)))
            row = fields(stream)
        next_cells,next_faces = product_geometry({key:x[:3] for key,x in raw_cells.items()},indices,n,b)
        for key,x in raw_cells.items():
            check_geometry(x[:3],x[3:6],x[6],next_cells[key])
            deformed |= abs(x[6]-initial[key][9]) > GEOMETRY_TOLERANCE * initial[key][9]
            smallest = min(smallest,x[6])
        max_flux = max(max_flux,check_fluxes(raw_faces,faces,next_faces,h,history.expected[4]))
        clouds = {key:tuple(Fraction.from_float(z) for z in x[:3]) for key,x in raw_cells.items()}
        old, area_records, _, errors = audit_interval(
            block,old,area_records,q0,list(history.scales),GAMMA,FIELD,history.bscale,
            None,clouds,None,h,left,right,history.observe
        )
        maxima = list(map(max,maxima,errors))
        faces = next_faces
    row,divergence_stats,divergence_error = divergence(stream,row,old,faces,history.bscale)
    require(len(row) == 3 and row[:2] == ["COMPLETE",str(steps)]
            and number(row[2]) == 0.1 and not stream.read(1), "complete C01 trajectory through time 0.1")
    require(deformed and history.intervals == steps, "measured volume changes and both stages at every interval")
    require(max_flux <= 1e-10 and max_origin <= GEOMETRY_TOLERANCE and max_gauge <= GEOMETRY_TOLERANCE,
            "uniform analytic face flux, auxiliary origin and gauge")
    result = dict(schema="m2c-c01-smooth-review-v1",n=n,steps=steps,end=0.1,passed=history.passed(),
                stages=history.stages,min_volume=smallest,final_divergence=divergence_stats,
                scaled_face_mean_divergence_replay_error=divergence_error,
                max_scaled_analytic_face_flux_error=max_flux,max_origin_error=max_origin,max_gauge_error=max_gauge,
                max_scaled_face_exchange_error=maxima[0],max_relative_volume_error=maxima[1],
                max_scaled_cell_reconstruction_error=maxima[2])
    if schedule is not None:
        result.update(schema="m2c-c01-smooth-cfl-review-v2", schedule=schedule)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("raw",type=Path)
    cli.add_argument("n",type=int)
    cli.add_argument("steps",type=int)
    cli.add_argument("output",type=Path)
    cli.add_argument("--cfl-ladder",action="store_true")
    args = cli.parse_args()
    open_stream = gzip.open if args.raw.suffix == ".gz" else Path.open
    with open_stream(args.raw,"rb") as stream:
        result = inspect(stream,args.n,args.steps,args.cfl_ladder)
    with args.output.open("xb") as out:
        out.write(encoded(result))
    return int(not result["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
