"""One independent examination of the thermal domain on REANA."""
import json,sys
from hashlib import sha256
from pathlib import Path
assert sys.platform=="linux"
def digest(name):return sha256(Path(name).read_bytes()).hexdigest()
assert digest("plan.json")==sys.argv[1]
plan=json.loads(Path("plan.json").read_bytes())
assert all(digest(f)==ident for f,ident in plan["files"].items())
from compare import Reference,COLD,SN
from reference import state,root,balance,X,MP
ref=Reference(**plan["case"])
def lower(n):
    gas=state(n,ref.rates,temperature=1000.)
    return balance(n,ref.q,ref.rates,gas)
def signed_loss(n,log_t):
    return ref.loss(n,state(n,ref.rates,temperature=10**log_t))
def residual(x):
    n=10**x
    thermal=ref.thermal(n)
    h=(thermal[0]-COLD)/(SN/1001)
    if not 0<h<1:raise ValueError("invalid hot fraction")
    return ref.regulation(n,h,1.)
unavailable=[]
crossings=[]
preceding=None
first=None
for i in range(1537):
    x=-8+i/128
    n=10**x
    atomic,photo,cmb=lower(n)
    bottom=atomic-photo+cmb
    upper=signed_loss(n,8.)
    if not bottom<0<upper:
        signs=[signed_loss(n,3+j/256) for j in range(1281)]
        unavailable.append(dict(i=i,n=n,atomic=atomic,photo=photo,cmb=cmb,min_loss=min(signs),
                                cold_loss=bottom,hot_loss=upper))
        preceding=None
        continue
    if first is None:first=dict(i=i,n=n,cold_loss=bottom,atomic=atomic,photo=photo,cmb=cmb)
    y=residual(x)
    if preceding is not None and preceding[1]<0<y:
        crossings.append(10**root(residual,preceding[0],x))
    if y==0:crossings.append(n)
    preceding=(x,y)
Path("unavailable.json").write_text(json.dumps(unavailable,indent=2,allow_nan=False)+"\n")
expected=plan['inventory']
comparison=None
if len(crossings)==len(expected['roots'])==1:
    comparison=abs(crossings[0]*MP*1e6/X/expected["roots"][0]["value"]-1)
out=dict(case=plan['case'],plan=sys.argv[1],log=digest("unavailable.json"),
         gaps=len(unavailable),expected_gaps=expected["gaps"],
         consecutive_low=[r["i"] for r in unavailable]==list(range(len(unavailable))),
         positive_throughout=sum(r["min_loss"]>0 for r in unavailable),
         cmb_sign_reversals=sum(r["atomic"]<r["photo"] and r["cold_loss"]>0 for r in unavailable),
         last_gap=unavailable[-1] if unavailable else None,first_valid=first,
         crossings=crossings,density_relative_error=comparison)
out['agrees']=(out['gaps']==out['expected_gaps'] and comparison is not None and comparison<=1e-8)
Path("result.json").write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
print(out,flush=True)
