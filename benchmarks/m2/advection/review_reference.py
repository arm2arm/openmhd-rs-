"""Compare the six archived F01 reference outputs with an independent volume integral."""

import json
import math
import sys
from fractions import Fraction as F
from itertools import product
from pathlib import Path


FLOW = (1, 0.5, -0.25)
SITE = (F(31, 32), F(5, 16), F(1, 8))
A = F(3, 64)
TIMES = (F(0), F(1, 4), F(1, 2), F(1))
# Gauss-Legendre nodes and weights on [-1,1], explicitly independent of
# the tetrahedral Fourier integrator used in the reference workflows.
GL = (
    (-0.9324695142031521, 0.1713244923791704),
    (-0.6612093864662645, 0.3607615730481386),
    (-0.2386191860831969, 0.4679139345726910),
    (0.2386191860831969, 0.4679139345726910),
    (0.6612093864662645, 0.3607615730481386),
    (0.9324695142031521, 0.1713244923791704),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def periodic_values(x, t, half=(0, 0, 0)):
    angle = [math.tau * ((float(p) - float(t)*v) % 1) for p, v in zip(x, FLOW)]
    w = [math.tau * float(h) for h in half]
    sinc = [math.sin(z)/z if z else 1 for z in w]
    s = [math.sin(z)*q for z, q in zip(angle, sinc)]
    c = [math.cos(z)*q for z, q in zip(angle, sinc)]
    return (s[1]*s[2], s[2]*s[0], s[0]*s[1],
            math.tau*s[0]*(c[1]-c[2]), math.tau*s[1]*(c[2]-c[0]), math.tau*s[2]*(c[0]-c[1]))


def expected(motion, shape, t):
    drift = {"fixed": (0,0,0), "comoving": (1,F(1,2),F(-1,4)),
             "deforming": (F(1,8),0,F(-1,16))}[motion]
    site = tuple(c + t*v for c, v in zip(SITE, drift))
    if shape == "box":
        half = (A, 3*A/4, 5*A/4 + (A*t/4 if motion=="deforming" else 0))
        return math.prod(2*h for h in half), site, periodic_values(site, t, half)
    # Integrate a cube in closed form, then subtract its missing tetrahedron.
    # The collapsed coordinates (r,s,q) map [0,1]^3 into that tetrahedron.
    d = A * (1 - (t/4 if motion=="deforming" else 0))
    whole, cut = (2*A)**3, d**3/6
    center = tuple(c - cut*(A-d/4)/(whole-cut) for c in site)
    nodes = [((x+1)/2, w/2) for x, w in GL]
    parts = [[] for _ in range(6)]
    for (r, wr), (s, ws), (q, wq) in product(nodes, repeat=3):
        xyz = (r, (1-r)*s, (1-r)*(1-s)*q)
        point = [float(c+A) - float(d)*bary for c,bary in zip(site,xyz)]
        weight = 6*wr*ws*wq*(1-r)**2*(1-s)
        for part, value in zip(parts, periodic_values(point, t)):
            part.append(weight*value)
    cube = periodic_values(site, t, (A,)*3)
    full, missing = float(whole), float(cut)
    fields = tuple((full*c - missing*math.fsum(part))/(full-missing)
                   for c, part in zip(cube, parts))
    return whole-cut, center, fields


def review(directory):
    rows = {}
    max_difference = max_width = max_point_gap = 0.
    rigid_drift = 0.
    for motion, mean in product(("fixed","comoving","deforming"), ("zero","imposed")):
        key = f"{motion}-{mean}"
        data = json.loads((directory/(key+".json")).read_bytes())
        require(data["schema"]=="openmhd-f01-one-box-fixtures-v1" and
                (data["case"],data["motion"],data["mean"])==(key,motion,mean), key+" profile")
        background = {"zero": (0.,0.,0.), "imposed": (0.3,-0.2,0.4)}[mean]
        seen = set()
        initial = {}
        for row in data["snapshots"]:
            ref, cell = row["reference"], row["geometry"]
            t, shape = F(ref["time"]), cell["id"]
            require(ref["schema"]=="openmhd-f01-volume-reference-v1" and
                    shape in ("box","corner") and t in TIMES and (t,shape) not in seen, key+" sample")
            require(tuple(map(F,ref["mean_b"]))==tuple(map(F,background)) and
                    tuple(map(F,ref["velocity"]))==tuple(map(F,FLOW)) and
                    ref["velocity"]==ref["spatial_frame_velocity"],key+" frame")
            seen.add((t,shape))
            result, = ref["cells"]
            vol, centroid, field = expected(motion,shape,t)
            require(result["id"]==shape and tuple(map(F,result["centroid"]))==centroid and
                    F(result["volume"])==vol, key+" volume and centroid")
            bx,by,bz = map(F,background)
            require(tuple(map(F,result["uniform_k"])) == (t*(bz/2+by/4), t*(-bx/4-bz), t*(by-bx/2)),
                    key+" harmonic offset")
            intervals = result["cell_average_reduced_a"]+result["cell_average_b"]
            at_center = periodic_values(centroid,t)
            actual_point = result["centroid_point"]["reduced_a"]+result["centroid_point"]["b"]
            require(len(intervals)==len(actual_point)==6, key+" component inventory")
            averages = []
            for i,(interval,v) in enumerate(zip(intervals,field)):
                lo,hi = map(F,interval)
                require(lo<=hi and hi-lo<=F(1,10**25), key+" Fourier interval")
                mid = float((lo+hi)/2)
                averages.append(mid)
                offset = background[i-3] if i>=3 else 0
                require(abs(actual_point[i]-at_center[i]-offset)<3e-13, key+" centroid point")
                difference = max(0.,float(lo)-(v+offset),v+offset-float(hi))
                require(difference<3e-13, key+" independent volume integral")
                max_difference = max(max_difference,difference)
                max_width = max(max_width,float(hi-lo))
                if i>=3:
                    max_point_gap = max(max_point_gap,abs(mid-actual_point[i]))
            if t==0:
                initial[shape] = tuple(averages)
            if motion=="comoving":
                require(shape in initial,key+" initial comoving shape")
                rigid_drift = max(rigid_drift, math.dist(initial[shape],averages))
        require(seen==set(product(TIMES,("box","corner"))),key+" exact inventory")
        rows[key] = len(seen)
    require(rigid_drift==0 and max_point_gap>0.001,"rigid invariance and sampling sensitivity")
    return {"schema":"openmhd-f01-reference-check-v1","cases":rows,
            "max_abs_independent_integral_difference":max_difference,
            "max_interval_width":max_width,"max_component_centroid_to_average_b":max_point_gap,
            "max_comoving_drift":rigid_drift}


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1])),indent=2,sort_keys=True,allow_nan=False))
