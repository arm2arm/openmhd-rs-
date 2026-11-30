"""Run the production-scale Fourier integration on one independently archived F01 calibration."""
import hashlib
import json
import math
from fractions import Fraction as F
from pathlib import Path

import numpy as np
from m2b_o02 import SCALE, analytical
from m2c_shared_face_spatial import curl_from_waves, tet_waves


def require(value, message):
    if not value:
        raise ValueError(message)


def compare(source):
    case = source["case"]
    motion, background = case.split("-")
    require(source["schema"]=="openmhd-f01-one-box-fixtures-v1" and source["motion"]==motion and
            source["mean"]==background and background in ("zero","imposed"),"incorrect input fixture")
    rows = []
    seen = set()
    for packet in source["snapshots"]:
        geometry, ref = packet["geometry"], packet["reference"]
        name, t = geometry["id"], F(ref["time"])
        key = (name,t)
        require(key not in seen and name in ("box","corner"),"duplicate fixture")
        seen.add(key)
        expected, = ref["cells"]
        origin = np.array(list(map(F,geometry["site"])), dtype=float)
        vertices = np.array([list(map(F,p)) for p in geometry["vertices"]], dtype=float)
        velocity = np.array(list(map(F,ref["velocity"])),dtype=float)
        mean = np.array(list(map(F,ref["mean_b"])),dtype=float)
        require(np.array_equal(velocity,[1.,.5,-.25]) and np.array_equal(mean,
                np.zeros(3) if background=="zero" else [.3,-.2,.4]),"registered physical field")
        mass = 0.
        integral = np.zeros(6)
        low = np.zeros(6)
        truncation = 0.
        for face in geometry["outward_faces"]:
            points = vertices[face]
            center = points.mean(axis=0)
            d = points-center
            e = np.roll(d,-1,axis=0)
            arm = center-origin
            volumes = np.cross(d,e)@arm/6
            require(np.all(volumes>0),"outward fan required")
            values, previous, bound = tet_waves((origin-float(t)*velocity)[None,:],arm[None,:],
                                                d[None,:,:],e[None,:,:])
            integral += volumes@values[0]
            low += volumes@previous[0]
            mass += math.fsum(volumes)
            truncation = max(truncation,bound)
        require(abs(mass/float(F(expected["volume"]))-1)<5e-14,"closed volume")
        b = curl_from_waves((integral/mass)[None,:])[0]+mean
        b12 = curl_from_waves((low/mass)[None,:])[0]+mean
        gap = max(max(0.,float(F(lo))-float(x),float(x)-float(F(hi)))
                  for x,(lo,hi) in zip(b,expected["cell_average_b"]))
        point = np.array([list(map(F,expected["centroid"]))],dtype=float)-float(t)*velocity
        point_a_gap = np.max(np.abs(analytical(point)[0][0]-expected["centroid_point"]["reduced_a"]))
        require(gap<4e-13 and point_a_gap<3e-14 and 2*truncation+2e-12<1e-5 and
                np.max(np.abs(b-b12))/SCALE<1e-5,"fast F01 sampler disagrees with harmonic reference")
        rows.append(dict(shape=name,time=str(t),volume=mass,field=b.tolist(),max_interval_distance=float(gap),
                         point_a_difference=float(point_a_gap),order_12_difference=float(np.max(abs(b-b12))),
                         taylor_remainder=float(truncation)))
    require(seen=={(shape,t) for shape in ("box","corner") for t in (F(0),F(1,4),F(1,2),F(1))},"snapshot inventory")
    return dict(schema="openmhd-f01-fast-volume-comparison-v1",case=case,snapshots=rows,passed=True)


if __name__=="__main__":
    body=Path("reference.json").read_bytes()
    release=json.loads(Path("release.json").read_bytes())
    if hashlib.sha256(body).hexdigest()!=release["reference_sha256"]:
        raise ValueError("wrong acquired reference bytes")
    result=compare(json.loads(body))
    if result["case"]!=release["case"]:
        raise ValueError("wrong released fixture")
    result["release"]=release
    Path("comparison.json").write_text(json.dumps(result,sort_keys=True,indent=2,allow_nan=False)+"\n")
