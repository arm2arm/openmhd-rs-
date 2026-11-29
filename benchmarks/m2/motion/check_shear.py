"""Reconstruct the M02 shared signed sweeps and conservative updates from per-face records."""
import math

from records import require

REFERENCE = (1., .3, -.2, .4)
MAGNETIC = (.2, .1, -.3)


def pressure(density, gamma):
    rho, mx, my, mz, energy, bx, by, bz = density
    require(rho > 0, "nonpositive density")
    return (gamma-1)*(energy-(mx*mx+my*my+mz*mz)/(2*rho)-(bx*bx+by*by+bz*bz)/2)


def normalize(extensive, volumes):
    return [tuple(x/v for x in u) for u,v in zip(extensive,volumes,strict=True)]


def conserved_budget(state, original, scales):
    return max(abs(math.fsum(u[k] for u in state)-original[k])/scales[k] for k in range(8))


def check(reader, arguments):
    n,steps = reader.fields("2Q")
    require(arguments==["shear",str(n),str(steps)] and n in (4,8) and steps in (10,20,40), "shear selection")
    count=n**3
    gamma, = reader.vector(1)
    ref = reader.vector(8)
    expected_energy = 1/(gamma-1) + (sum(x*x for x in REFERENCE[1:])+sum(x*x for x in MAGNETIC))/2
    expected=(*REFERENCE,expected_energy,*MAGNETIC)
    require(gamma==5/3 and max(abs(a-b) for a,b in zip(ref,expected))<2e-15 and
            reader.count()==count,"registered fluid and field")
    volumes, totals, sites, speeds = [],[],[],[]
    for i in range(count):
        require(reader.count()==i,"initial owner order")
        pos, vel = reader.vector(3),reader.vector(3)
        volume, = reader.vector(1)
        u=reader.vector(8)
        center=tuple(((i//(n**k))%n+.5)/n for k in range(3))
        flow=tuple(.05*math.sin(math.tau*center[(k+1)%3]) for k in range(3))
        require(pos==center and max(abs(a-b) for a,b in zip(vel,flow))<=4e-17 and
                abs(volume*n**3-1)<=1e-12 and
                all(abs(a/volume-b)<2e-14 for a,b in zip(u,ref)), "initial shear fields")
        volumes.append(volume)
        totals.append(u)
        sites.append(pos)
        speeds.append(vel)
    initial=tuple(math.fsum(u[k] for u in totals) for k in range(8))
    c_ref=math.sqrt(gamma+sum(x*x for x in MAGNETIC))
    scales=tuple(initial[0]*c_ref + math.fsum(abs(u[k]) for u in totals) if k in (1,2,3)
                 else math.fsum(abs(u[k]) for u in totals) for k in range(8))
    history=[]
    max_ledger = max_state = max_budget = max_position = max_unit_volume = 0.
    min_volume=min(volumes)
    min_pressure=math.inf
    time=0.
    for j in range(1,steps+1):
        require(reader.count()==j,"missing shear step")
        start,end,*reported = reader.vector(6)
        require(start==time and end==j/(10*steps) and reader.count()==count,"material clock")
        dt=end-start
        next_vol, provisional, accepted = [],[],[]
        for i in range(count):
            require(reader.count()==i, "endpoint owner order")
            pos=reader.vector(3)
            v,=reader.vector(1)
            require(v>0, "nonpositive Voronoi volume")
            max_position=max(max_position,max(abs(x-(p+end*w)) for x,p,w in zip(pos,sites[i],speeds[i])))
            next_vol.append(v)
            provisional.append(reader.vector(8))
            accepted.append(reader.vector(8))
        min_volume=min(min_volume,min(next_vol))
        max_unit_volume=max(max_unit_volume,abs(math.fsum(next_vol)-1))
        face_count=reader.count()
        require(3*count<=face_count<=64*count, "unexpected periodic face count")
        old_density=normalize(totals,volumes)
        pred_density=normalize(provisional,next_vol)
        end_density=normalize(accepted,next_vol)
        contributions=[[] for _ in range(count)]
        seen=set()
        corrs=[0.,0.]
        old_only=end_only=0
        for _ in range(face_count):
            key=reader.face(count)
            lo,hi,image=key
            require(image and key not in seen, "duplicate interior face or unexpected boundary")
            seen.add(key)
            er,ec,hr,hc=reader.vector(4)
            area0,flux0=reader.vector(2)
            f0=reader.vector(8)
            area1,flux1=reader.vector(2)
            f1=reader.vector(8)
            require(min(area0,area1)>=0 and max(area0,area1)>0, "face absent from both endpoints")
            if area0==0:
                end_only+=1
                require(flux0==0 and not any(f0) and er==0 and ec==0,"absent old face has a flux")
            if area1==0:
                old_only+=1
                require(flux1==0 and not any(f1),"absent new face has a flux")
            volume_scale=min(volumes[lo],volumes[hi],next_vol[lo],next_vol[hi])
            max_ledger=max(max_ledger,abs(er-dt*flux0)/volume_scale,
                           abs(hr-dt*(flux0+flux1)/2)/volume_scale)
            corrs=[max(a,abs(x)/volume_scale) for a,x in zip(corrs,(ec,hc))]
            avg0=tuple((a+b)/2 for a,b in zip(old_density[lo],old_density[hi]))
            avg1=tuple((a+b+c+d)/4 for a,b,c,d in zip(old_density[lo],old_density[hi],pred_density[lo],pred_density[hi]))
            pflux=tuple(dt*x-c*ec for x,c in zip(f0,avg0))
            hflux=tuple(dt*(x+y)/2-c*hc for x,y,c in zip(f0,f1,avg1))
            measures=(er,er+ec,hr,hr+hc,*pflux,*hflux)
            contributions[lo].append(measures)
            contributions[hi].append(tuple(-x for x in measures))
        defects=[0.]*4
        for i,terms in enumerate(contributions):
            require(len(terms)>=4, "unclosed owner")
            row=[math.fsum(column) for column in zip(*terms)]
            dv=next_vol[i]-volumes[i]
            for k in range(4):
                defects[k]=max(defects[k],abs(dv-row[k])/max(next_vol[i],volumes[i]))
            for phase,state,offset in ((provisional,pred_density,4),(accepted,end_density,12)):
                for k,value in enumerate(phase[i]):
                    error=(totals[i][k]-row[offset+k])-value
                    max_ledger=max(max_ledger,abs(error)/(next_vol[i]*abs(ref[k])))
                    max_state=max(max_state,abs(state[i][k]/ref[k]-1))
                p=pressure(state[i], gamma)
                min_pressure=min(p,min_pressure)
                max_state=max(max_state, abs(p-1.))
        max_budget=max(max_budget,conserved_budget(provisional,initial,scales),conserved_budget(accepted,initial,scales))
        disagreement=max(abs(x-y) for x,y in zip(defects,reported))
        max_ledger=max(max_ledger,disagreement)
        history.append(dict(step=j,clock=[start,end],faces=face_count,old_only=old_only,end_only=end_only,
                            euler_raw=defects[0],euler_closed=defects[1],heun_raw=defects[2],
                            heun_closed=defects[3],euler_correction=corrs[0],heun_correction=corrs[1]))
        volumes,totals,time=next_vol,accepted,end
    reader.finish()
    maxima={k:max(r[k] for r in history) for k in
            ("euler_raw","euler_closed","heun_raw","heun_closed","euler_correction","heun_correction")}
    checks=dict(physical_clock=time==.1, positions=max_position<=3e-15, positive=min_pressure>0 and min_volume>0,
                unit_volume=max_unit_volume<=1e-12, raw_flux_update=max_ledger<=1e-12,
                corrected_volume=max(maxima["euler_closed"],maxima["heun_closed"])<=1e-12,
                uniform_state=max_state<=1e-10, budget=max_budget<=1e-10)
    if steps==40:
        checks["finest_correction"]=maxima["heun_correction"]<=1e-4
    return dict(mode="shear",arguments=arguments,resolution=n,steps=steps,history=history,
                max_face_ledger_error=max_ledger,max_uniform_state_error=max_state,max_budget_error=max_budget,
                max_position_error=max_position,min_volume=min_volume,min_pressure=min_pressure,
                max_periodic_volume_error=max_unit_volume,maxima=maxima,checks=checks,passed=all(checks.values()))
