"""Verify every passive step and compare against archived common-ID shock cells."""
from math import fsum, log
from typing import NamedTuple

from matrix import BRANCHES, MODES, N, SEEDS, cases, prior, receipts, require
from evidence import GAMMA, check, profile as archived
from budget import hashes, read
from convergence import numbers

H = 6/N
PHASES = ("PRE", "POST", "TWO")
METHODS = ("native", "donor")


class Run(NamedTuple):
    jump: tuple
    initial: tuple
    switch: tuple
    samples: list
    steps: list
    checks: tuple
    cells: dict
    worst: dict


def content(text):
    return iter(text.split(" ... ",1)[1].splitlines())


def digest(lines, tag, branch):
    row = tuple(read(lines,tag,4))
    hashes(row[2:3])
    if branch == "field":
        hashes(row[3:])
    else:
        require(row[3]=="-", "unexpected magnetic state")
    return row


def verify_jump(jump, b):
    r,p,s = jump
    require(1 < r < 4 and p > .6*r**GAMMA and s>0, "positive jump")
    def flux(r,u,p,b):
        return r*u, r*u*u+p+b*b/2, u*(.5*r*u*u+GAMMA*p/(GAMMA-1)+b*b), u*b
    for a,c in zip(flux(1,1+s,.6,b),flux(r,s,p,r*b)):
        require(abs(a-c)<1e-12, "shock-frame flux")


def flux(data, worst):
    t,dt,m,before,after,jn,gn,jd,gd = numbers(data)
    require(dt>0 and m>0 and t>=0, "gas step")
    change = (after-before)/m
    for adv,source in ((jn,gn),(jd,gd)):
        check(worst,"advective drift", adv/m)
        check(worst,"extensive gas", change-(adv+source)/m)
    return dict(t=t,dt=dt,mass=m,delta=change,native_flux=jn/m,native_residual=gn/m,
                donor_flux=jd/m,donor_residual=gd/m)


def sample(lines, current, branch, steps, worst):
    row = {}
    if branch=="field":
        fit,face,ratio,failed,linear = numbers(read(iter([current]),"FIELD",5))
        require(min(fit,face,ratio)>=0 and failed==0 and linear>=0, "magnetic diagnostics")
        row.update(fit=fit,face=face,ratio=ratio,linear=linear)
        current=next(lines)
    t,k,m,e,rho,p = numbers(read(iter([current]),"STATE",6))
    require(min(m,e,rho,p)>0, "positive state")
    check(worst,"clock",t-(steps[-1]["t"]+steps[-1]["dt"] if steps else 0.))
    check(worst,"mass",m/(6*(48/N)**2)-1.)
    return dict(row,t=t,step=int(k),mass=m,energy=e,rho_min=rho,p_min=p)


def point(lines, event, m0, l0, jump, worst):
    kind,phase,*row = next(lines).split()
    require(phase==event,"event order")
    if kind=="ABSENT":
        require(not row, "missing event")
        return None
    require(kind=="AT" and len(row)==17, "point format")
    t,x,m,v,p,heat,other,h,o,*channels = numbers(row)
    require(t>=0 and min(m,v,p)>0, "positive event")
    r,pstar,s = jump
    rho=m/v
    value=log(p/.6)-GAMMA*log(rho)
    exact=log(pstar/.6)-GAMMA*log(r)
    result = dict(t=t,travel=t*s/H,x=x/H,m=m,v=v,rho=rho,p=p,log_k=value,
                  excess=value-exact,exact=exact,heat=heat,other=other,
                  total_heat=h/m0,total_other=o/m0,mass_ratio=m/m0)
    for k,method in enumerate(METHODS):
        a,g,j,source=channels[4*k:4*k+4]
        check(worst,"specific",value-l0-fsum((a,g,heat,other)))
        check(worst,"extensive label",m/m0*value-l0-fsum((j,source,h,o))/m0)
        result[method+"_advection"]=a
        result[method+"_gas"]=g
        result[method+"_flux"]=j/m0
        result[method+"_source"]=source/m0
    return result


def tracked(lines, jump, steps, branch, worst):
    cells={}
    for slot in range(512):
        ident,initial_mass,initial_log=read(lines,"LABEL",3)
        ident=int(ident)
        col=N//2-4+slot//64
        expected=512*(col//8)+(slot%64)*8+col%8
        m,l=numbers((initial_mass,initial_log))
        require(ident==expected and m>0, "initial ID")
        check(worst,"initial",l)
        points = {k:point(lines,k,m,l,jump,worst) for k in PHASES}
        a,b,c = points.values()
        require(bool(a)==bool(b) and c, "event inventory")
        if a:
            require(abs(a["x"])>a["travel"] and abs(b["x"])<=b["travel"]+1e-12
                    and a["t"]<b["t"], "first crossing")
            require(any(a["t"]==q["t"] and abs(b["t"]-q["t"]-q["dt"])<=1e-12
                        for q in steps), "crossing gas step")
        first=next(q for q in steps if (q["t"]+q["dt"])*jump[2]>=2*H)
        check(worst,"two spacings", c["t"]-first["t"]-first["dt"])
        if branch=="gas":
            require(all(p is None or (p["heat"]==p["total_heat"]==0.) for p in points.values()),
                    "heat on the gas-only path")
        cells[ident]=dict(band=abs(col+.5-N/2),mass0=m,log0=l,points=points)
    require(next(lines)=="ok","complete event histories")
    return cells


def profile(branch, mode, seed, text, jumps):
    lines=content(text)
    name,mesh,n,tile,*vals=read(lines,"START",7)
    require((name,mesh,int(n),int(tile))==(branch,mode,N,seed), "case identity")
    jump=numbers(vals)
    require(jump==jumps[branch], "wrong jump")
    initial=digest(lines,"INPUT",branch)
    require(numbers(initial[:2])==(0.,0.),"first clock")
    samples,steps,worst=[],[],{}
    current=next(lines)
    while current.startswith(("STATE ","FIELD ","FLUX ")):
        if current.startswith("FLUX "):
            step=flux(current.split()[1:],worst)
            check(worst,"clock",step["t"]-(steps[-1]["t"]+steps[-1]["dt"] if steps else 0.))
            check(worst,"mass",step["mass"]/samples[0]["mass"]-1.)
            steps.append(step)
        else:
            state=sample(lines,current,branch,steps,worst)
            require(state["step"]==len(samples),"outer step order")
            samples.append(state)
        current=next(lines)
    if current.startswith("STOP "):
        raise ValueError(f"{branch}-{mode}-{seed} guard stop: {current}")
    switch=digest(iter([current]),"SWITCH",branch)
    require(numbers(switch[:2])==(samples[-1]["t"],len(samples)-1),"switch")
    prev,target,*checks=numbers(read(lines,"CHECK",6))
    require(prev==samples[-2]["t"] and prev<target<=samples[-1]["t"]
            and abs(target-2*H/jump[2])<1e-14, "switch time")
    require(max(map(abs,checks))<=1e-10,"mass, momentum, energy, retries")
    for j,key in ((0,"mass"),(2,"energy")):
        check(worst,key+" check",samples[-1][key]/samples[0][key]-1.-checks[j])
    require(tuple(map(int,read(lines,"HISTORY",2)))==(len(steps),512), "history size")
    cells=tracked(lines,jump,steps,branch,worst)
    return Run(jump,initial,switch,samples,steps,tuple(checks),cells,worst)


def controls(raw):
    jumps = {}
    for branch in BRANCHES:
        field = branch=="field"
        name = "jump" if field else "hydro"
        jumps[branch]=numbers(read(content(raw[name]),"JUMP",3))
        verify_jump(jumps[branch], .8 if field else 0.)
        lines=content(raw["magnetic" if field else "gas"])
        entry=next(lines)
        checks=[]
        while entry.startswith("FLUX "):
            checks.append(flux(entry.split()[1:],{}))
            entry=next(lines)
        plain=digest(iter([entry]),"PLAIN",branch)
        observed=digest(lines,"OBSERVED",branch)
        require(plain==observed and checks and next(lines)=="ok","observer changed the state")
    return jumps


def compare_prior(row,mode,seed):
    tag=f"{mode}-{N}-{seed}"
    cmd=dict(prior.commands("profiles"))[tag]
    old=archived(mode,N,seed,prior.packet("profiles",tag,cmd))
    require((old.initial,old.switch)==(row.initial,row.switch),"archived field restarts")
    for ident,track in old.cells.items():
        cell=row.cells[ident]
        for event in PHASES:
            p=cell["points"][event]
            require(p is not None, "missing archived crossing")
            q=track[event]
            for key in ("t","m","v","p","heat","rho"):
                check(row.worst,"archived "+key,p[key]-q[key])
            check(row.worst,"archived entropy",p["log_k"]-log(q["K"]/.6))
            check(row.worst,"archived transport",p["native_advection"]+p["native_gas"]-q["transport"])


def verify():
    records=receipts()
    jumps=controls(records["controls"])
    rows={}
    for key in cases():
        branch,mode,seed=key
        text=records["profiles"]["-".join(map(str,key))]
        row=profile(*key,text,jumps)
        rows[key]=row
        if branch=="field":
            compare_prior(row,mode,seed)
    for mode in MODES:
        for seed in SEEDS:
            a,b=(rows[branch,mode,seed] for branch in BRANCHES)
            require(a.initial[2]==b.initial[2],"different gas input")
            require(a.cells.keys()==b.cells.keys(),"different labels")
    for seed in SEEDS:
        a,b=(rows["field",mode,seed] for mode in MODES)
        require(a.initial[2]!=b.initial[2],"missing mesh change")
    return rows
