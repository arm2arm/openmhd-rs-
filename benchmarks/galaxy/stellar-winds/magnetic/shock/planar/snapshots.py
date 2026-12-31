"""Reconstruct conservative planar reference states and audit each profiled cell."""
from math import fsum, log
from statistics import mean
from typing import NamedTuple

from plan import CASES, MODES, N, SEEDS, cases, prior, receipts, require
from readout import GAMMA, check, content, profile as entropy, verify_jump
from budget import hashes, read
from convergence import numbers

H=6/N
V=H**3
BANDS=(.5,1.5,2.5,3.5)
EVENTS=("ZERO","FIRST","TWO")
STAGES=("old","new","slip","integration","between")
COLUMNS=("mass","px","py","pz","energy","kinetic","thermal")
DEFECTS=("area","moment","yz","partition","conserved","volume")
MOMENTS=("density","pressure","L","mae","square")


class Run(NamedTuple):
    jump: tuple
    initial: tuple
    switch: tuple
    geometry: tuple
    plane: tuple
    checks: tuple
    steps: list
    cells: dict
    worst: dict


def digest(lines,tag):
    a=tuple(read(lines,tag,4))
    hashes(a[2:])
    return a


def step(line,steps,jump,worst):
    t,dt,*data=numbers(read(iter([line]),"STEP",28))
    require(dt>0,"invalid gas step")
    check(worst,"clock",t-(steps[-1]["t"] if steps else 0.))
    for k,v in zip(DEFECTS,data[:6]):
        if k=="volume":
            worst[k]=max(worst.get(k,0),abs(v))
        else:
            check(worst,k,v)
    bands={band:dict(zip(MOMENTS,data[6+5*i:11+5*i])) for i,band in enumerate(BANDS)}
    for q in bands.values():
        require(abs(q["L"])<=q["mae"]+1e-12 and q["mae"]**2<=q["square"]+1e-12,"L moments")
    return dict(t=t+dt,dt=dt,travel=(t+dt)*jump[2]/H,bands=bands)


def quantities(m,x,y,z,e):
    require(m>0,"positive mass")
    kinetic=(x*x+y*y+z*z)/(2*m)
    require(e>kinetic,"positive thermal energy")
    return (m,x,y,z,e,kinetic,e-kinetic)


def point(lines,event,jump,worst):
    label,*data=read(lines,"AT",12)
    require(label==event,"snapshot order")
    time,x,volume,a,d,b,*q=numbers(data)
    r,p,s=jump
    require(volume>0 and min(a,d,b)>=-1e-10*V and abs(x)<1.5, "invalid state volumes")
    check(worst,"parts",(fsum((a,d,b))-volume)/V)
    actual=quantities(*q)
    exact=quantities(a+r*d+b,a-b,0,0,(a+b)*1.4+d*p/(GAMMA-1.))
    mass=actual[0]/exact[0]
    pressure=actual[6]/exact[6]
    l=log(pressure)-GAMMA*log(mass)
    error=tuple((u-v)/V for u,v in zip(actual,exact))
    return dict(t=time,x=x,v=volume,left=a,down=d,right=b,travel=time*s/H,
                fraction=d/volume,m=actual[0],p=(GAMMA-1)*actual[6]/volume,
                rho=actual[0]/volume,pressure=pressure-1,density=mass-1,
                L=l,mae=abs(l),square=l*l,rho_ref=exact[0]/volume,p_ref=(GAMMA-1)*exact[6]/volume,
                actual=actual,exact=exact,error=error)


def terms(lines,start,point,worst):
    values={}
    for i,stage in enumerate(STAGES):
        k,*terms=read(lines,"TERM",8)
        row=tuple(v/V for v in numbers(terms))
        require(int(k)==i,"budget order")
        check(worst,"thermal",row[4]-row[5]-row[6])
        values[stage]=row
    for i,key in enumerate(COLUMNS):
        expected=point["error"][i]-start["error"][i]
        check(worst,"ledger",fsum(v[i] for v in values.values())-expected)
    sweep=tuple(x/V for x in numbers(read(lines,"SWEEP",3)))
    change=(point["v"]-start["v"])/V
    closure=fsum(sweep)-change
    worst["sweep"]=max(worst.get("sweep",0),abs(closure))
    point.update(terms=values,sweep=sweep,volume_change=change,sweep_error=closure)


def cells(lines,jump,steps,worst):
    result={}
    first=steps[0]
    two=next(q for q in steps if q["travel"]>=2.)
    for slot in range(512):
        ident=int(read(lines,"LABEL",1)[0])
        col=N//2-4+slot//64
        expected=512*(col//8)+(slot%64)*8+col%8
        require(ident==expected,"original label")
        start=point(lines,"ZERO",jump,worst)
        require(start["t"]==0 and abs(start["x"]/H-(col+.5-N/2))<.5,"initial column")
        points={"ZERO":start}
        for event,when in (("FIRST",first),("TWO",two)):
            q=point(lines,event,jump,worst)
            check(worst,"event",q["t"]-when["t"])
            terms(lines,start,q,worst)
            points[event]=q
        result[ident]=dict(band=abs(col+.5-N/2),sign=1 if col<N//2 else -1,points=points)
    require(next(lines)=="ok","profile completeness")
    for band in BANDS:
        members=[c["points"] for c in result.values() if c["band"]==band]
        require(len(members)==128,"group size")
        for event,when in (("FIRST",first),("TWO",two)):
            for key,known in when["bands"][band].items():
                check(worst,"moments",mean(p[event][key] for p in members)-known)
    return result


def profile(variant,mode,seed,text,jump):
    lines=content(text)
    v,m,n,tile,*vals=read(lines,"START",7)
    require((v,m,int(n),int(tile))==(variant,mode,N,seed) and numbers(vals)==jump,"case identity")
    geometry=numbers(read(lines,"INITIAL",8))
    mixed,largest,left,middle,right,mass,px,energy0=geometry
    worst={}
    for measured,expected in zip((left,middle,right,mass,energy0),(.75,0.,.75,1.5,2.1)):
        check(worst,"initial total",measured-expected)
    if variant!="original":
        check(worst,"initial momentum",largest)
        check(worst,"net momentum",px)
    initial=digest(lines,"INPUT")
    require(numbers(initial[:2])==(0.,0.),"zero clock")
    plane=()
    if variant in ("mirror","impulse"):
        plane=numbers(read(lines,"PLANE",4))
        count,area,force,speed=plane
        require(mixed==0 and count>=64 and force>0 and abs(area-.25)<1e-10 and speed<=1e-10,
                "aligned interface")
    steps=[]
    current=next(lines)
    while current.startswith("STEP "):
        steps.append(step(current,steps,jump,worst))
        current=next(lines)
    switch=digest(iter([current]),"SWITCH")
    check(worst,"end clock",float(switch[0])-steps[-1]["t"])
    previous,target,*checks=numbers(read(lines,"CHECK",8))
    require(previous<target<=float(switch[0]) and abs(target-2*H/jump[2])<1e-14,"outer endpoint")
    require(max(map(abs,checks[:3]))<=1e-10 and min(checks[3:5])>0 and checks[5]==0,"physical checks")
    require(tuple(map(int,read(lines,"HISTORY",2)))==(len(steps),512),"history")
    data=cells(lines,jump,steps,worst)
    return Run(jump,initial,switch,geometry,plane,tuple(checks),steps,data,worst)


def controls(raw):
    jump=numbers(read(content(raw["jump"]),"JUMP",3))
    verify_jump(jump,0.)
    for name,pair in (("mirror",("MIRROR","IMPULSE")),("observer",("PLAIN","TRACED"))):
        a,b=(digest(iter([next(l for l in raw[name].splitlines() if l.startswith(tag+" "))]),tag)
             for tag in pair)
        require(a==b,"preflight restart pairing")
    require("PLANE " in raw["pressure"] and "STEP " in raw["pressure"],"first pressure control")
    return jump


def previous(row,mode,seed,jump):
    tag=f"gas-{mode}-{seed}"
    cmd=dict(prior.commands("profiles"))[tag]
    body=prior.packet("profiles",tag,cmd)
    old=entropy("gas",mode,seed,body,{"gas":jump})
    require(row.initial[:3]==old.initial[:3] and row.switch[:3]==old.switch[:3],"archived restarts")
    for ident,track in row.cells.items():
        p=track["points"]["TWO"]
        q=old.cells[ident]["points"]["TWO"]
        check(row.worst,"archived x",p["x"]-H*q["x"])
        for k in ("v","t","m","p","rho"):
            check(row.worst,"archived "+k,p[k]-q[k])


def verify():
    raw=receipts()
    jump=controls(raw["controls"])
    rows={}
    for key in cases():
        variant,mode,seed=key
        text=raw["profiles"]["-".join(map(str,key))]
        row=profile(*key,text,jump)
        rows[key]=row
        if variant=="original":
            previous(row,mode,seed,jump)
    for mode in MODES:
        for seed in SEEDS:
            a,b,c,d=(rows[variant,mode,seed] for variant in CASES)
            require(a.initial[-1]==b.initial[-1] and a.initial[2]!=b.initial[2],"initial averaging")
            require(a.initial[-1]!=c.initial[-1],"no mesh change")
            require(c.initial==d.initial and c.plane==d.plane,"pressure control")
            require(c.steps[0]["t"]==d.steps[0]["t"],"different first impulse interval")
            for name in c.cells:
                p,q=(r.cells[name]["points"]["FIRST"] for r in (c,d))
                require(p["v"]==q["v"] and p["x"]==q["x"] and p["exact"]==q["exact"],
                        "different first move")
    return rows
