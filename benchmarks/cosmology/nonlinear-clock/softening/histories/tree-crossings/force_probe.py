"""One independent static acceleration probe on a measured full midpoint."""
import csv
import gzip
import json
import math
from pathlib import Path
import struct
import subprocess
from packet import SIZE, ITEM, digest, require, restore

TARGETS = (4416,31493,215643)


def proposal(norm,start,end):
    ceiling = 100*math.sqrt(.308/end**3+.692)
    limit = ceiling*math.sqrt(2*.00125*.02*start**3/norm) if norm else math.inf
    width = math.log(end)-math.log(start)
    level = 0
    while width>limit:
        width *= .5
        level += 1
        require(level<=12,"depth")
    return level


def run(plan):
    packed = Path("packed.bin").read_bytes()
    require(digest(packed)==plan["packed"],"packed")
    start,end = plan["scales"]
    initial = restore(packed,start)
    require(digest(initial)==plan["initial"],"midpoint digest")
    Path("initial.csv").write_bytes(initial)
    with Path("forces.csv").open("wb") as out:
        subprocess.run(plan["command"],timeout=900,check=True,stdout=out)
    mass = struct.unpack_from("<d",packed)[0]
    bins = bytearray()
    targets = {}
    with Path("forces.csv").open() as source:
        rows = csv.reader(source)
        require(next(rows)==["id","mass","x","y","z","gx","gy","gz"],"header")
        for i,row in enumerate(rows,1):
            ident,m,x,y,z,gx,gy,gz = row
            xyz = ITEM.unpack_from(packed,8+(i-1)*ITEM.size)[:3]
            require(int(ident)==i and float(m)==mass and xyz==tuple(map(float,(x,y,z))),"state")
            g = list(map(float,(gx,gy,gz)))
            norm = math.hypot(*g)
            require(math.isfinite(norm),"force")
            bins.append(proposal(norm,start,end))
            if i in TARGETS:
                targets[ident] = g
    require(len(bins)==SIZE,"incomplete field")
    data = gzip.compress(json.dumps(dict(bins=bins.hex(),targets=targets),sort_keys=True).encode(),
                         compresslevel=6,mtime=0)
    Path("trace.json.gz").write_bytes(data)
    print(json.dumps(dict(key=plan["key"],binary=digest(Path("solver").read_bytes()),
                          trace=digest(data),forces=digest(Path("forces.csv").read_bytes())),sort_keys=True))


if __name__=="__main__":
    run(json.loads(Path("plan.json").read_bytes()))
