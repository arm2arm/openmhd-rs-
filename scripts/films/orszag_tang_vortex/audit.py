"""Cross-check rendered fields and directions against the prepared snapshots."""
import ctypes as C
from scipy.ndimage import map_coordinates
from movie import draw,renderer,data,R,np,json,ev
from reduce import current,sha
renderer.current_grid.restype=C.POINTER(C.c_float)
renderer.segments.restype=C.POINTER(C.c_float)
rows=[]
for i in range(13):
    assert sha(data[i].tobytes())==ev["samples"][i]["render_sha256"]
for k in range(25):
    i=k//2
    n=12+18*k
    draw(n)
    B=data[i][...,:3].astype(float)
    if k%2: B=(B+data[i+1][...,:3])*.5
    mag=np.ctypeslib.as_array(renderer.current_grid(),shape=(64,64,64))
    diff=abs(current(B)-mag).max()
    assert diff<1e-5
    steps=np.ctypeslib.as_array(renderer.segments(),shape=(renderer.segment_count(),2,4)).astype(float)
    p,q=steps[:,0,:3],steps[:,1,:3]
    assert np.max(np.linalg.norm(q-p,axis=1))<.00301
    sign=steps[:,0,3]
    pos=((q+p)*32-.5).T[::-1]
    field=np.column_stack([map_coordinates(c,pos,order=1,mode="grid-wrap") for c in np.moveaxis(B,3,0)])
    def unit(v):return v/np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1e-14)
    alignment=(unit(field)*unit(q-p)).sum(axis=1)*sign
    heads=(steps[:,1,3]==28)&(sign==1)
    assert np.median(alignment)>.99999 and alignment.min()>.98
    rows.append(dict(frame=n,max_J_error=diff,median_signed_cosine=np.median(alignment),
                     min_arrow_cosine=alignment[heads].min(),min_cosine=alignment.min(),
                     nonpositive=int((alignment<=0).sum()),
                     wrap_segments=int((np.floor(p)!=np.floor(q)).any(axis=1).sum())))
(R/"directions.json").write_text(json.dumps(rows,indent=2)+"\n")
print("Worst current residual",max(r["max_J_error"] for r in rows),"minimum arrow cosine",min(r["min_arrow_cosine"] for r in rows),"reversed segments",sum(r["nonpositive"] for r in rows))
