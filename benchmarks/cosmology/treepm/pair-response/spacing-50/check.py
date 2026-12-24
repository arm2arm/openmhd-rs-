import csv, json, math
from pathlib import Path
def rows(i):
    with open(Path(__file__).with_name("phase%d.csv" % i)) as f:
        return [{k:float(v) for k,v in row.items()} for row in csv.DictReader(f)]
radii=[0.04,0.056,0.112,0.25,0.5,1.0,1.5,2.0,4.]
seen=set()
err=[]
outer=[]
ratios={}
for i in range(4):
    assert len(rows(i))==72
    for d in rows(i):
        assert all(map(math.isfinite,d.values()))
        r=d["r_over_cell"]
        assert d["phase"]==i and r in radii
        assert d["direction"] in range(4) and abs(d["sign"])==1
        assert abs(r*195.3125-d["r_ckpc_h"])<1e-10
        key=(i,r,d["direction"],d["sign"])
        assert key not in seen
        seen.add(key)
        ref=d["point_inward"]
        a=d["treepm_inward"]
        assert a>0 and ref>0 and abs(a/ref-d["ratio"])<1e-12
        if r>=.112:
            outer.append(d["relative_vector_error"])
        x=r/.112
        # Central spline mass inside r. The only two interior radii have x <= 1/2.
        if x<1:
            assert x<=.5
            m=32*(x**3/3-6*x**5/5+x**6)
        else:
            m=1.
        # Keep the periodic image contribution unmodified.
        inward=ref+(m-1.)*43.0187083681447*.5093952007948054/(.1953125*r)**2
        err.append(abs(a/inward-1.))
        ratios.setdefault(r,[]).append(a/ref)
assert len(seen)==288 and len(outer)==224
assert 0<=min(outer) and max(outer)<.002 and max(err)<.002
eq=[]
for i,n in enumerate([2,4,-2,-4],4):
    d,=rows(i)
    assert d['signed_cell_offset']==n
    assert all(map(math.isfinite,d.values()))
    assert d['pm_ratio']<0 and abs(d['treepm_ratio']-1)<.0005
    eq.append([n,d['pm_ratio'],d['treepm_ratio']])
print(json.dumps(dict(samples=len(err),point_samples=len(outer),max_vector_outside=max(outer),
    max_spline_radial=max(err),signed_equal=eq,
    ratios={str(r*195.3125):[min(v),max(v)] for r,v in ratios.items()}),sort_keys=True,allow_nan=False))
