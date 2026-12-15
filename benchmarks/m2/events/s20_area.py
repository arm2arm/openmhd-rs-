"""Enclose the time integral of the positive transient DE face on a certified S20 path."""
import hashlib
import json
from fractions import Fraction as F
from math import prod
from pathlib import Path

from s20_reference import D, det, dot, encode, exact, minus, need, oracle, scale, solve, sqrt_bounds

PRECISION = 384
UNIT = 1 << PRECISION


def rounded(q, upward):
    """Directed dyadic rounding, also for a negative value."""
    scaled = q * UNIT
    numerator = -((-scaled.numerator)//scaled.denominator) if upward else scaled.numerator//scaled.denominator
    return F(numerator, UNIT)


def weight_moments(x):
    # Antiderivatives of (1-z²)² and z(1-z²)².
    return x-2*x**3/3+x**5/5, x*x/2-x**4/2+x**6/6


def weighted_integral(endpoint, curvature, divisions):
    """Integrate the linear interpolant with exact weights and a rigorous error bound."""
    need(divisions > 0 and curvature >= 0, "invalid interpolation parameters")
    span = F(2, divisions)
    left = F(-1)
    fa = endpoint(left)
    total = [F(0), F(0)]
    for _ in range(divisions):
        right = left + span
        fb = endpoint(right)
        need(0 < fa[0] <= fa[1] and 0 < fb[0] <= fb[1], "positive endpoint factor")
        w0a,w1a = weight_moments(left)
        w0b,w1b = weight_moments(right)
        mass = w0b-w0a
        right_weight = (w1b-w1a-left*mass)/span
        left_weight = mass-right_weight
        need(min(left_weight,right_weight) >= 0, "positive interpolation weights")
        truncation = mass*curvature*span**2/8
        lo = left_weight*fa[0] + right_weight*fb[0] - truncation
        hi = left_weight*fa[1] + right_weight*fb[1] + truncation
        total[0] += rounded(lo,False)
        total[1] += rounded(hi,True)
        left,fa = right,fb
    need(left==1 and total[0] <= total[1], "normalized integral interval")
    return tuple(total)


def norm_interval(u,v,sl,sh):
    """Componentwise interval enclosure of |u + s v| for sl <= s <= sh."""
    entries = [sorted((x+sl*w,x+sh*w)) for x,w in zip(u,v)]
    low = sum(min(abs(a),abs(b))**2 if a*b>0 else F(0) for a,b in entries)
    high = sum(max(abs(a),abs(b))**2 for a,b in entries)
    return sqrt_bounds(low)[0],sqrt_bounds(high)[1]


def bounds_text(t):
    return list(map(str,t))


def area_exposure(payload, certificate):
    return _area_exposure(payload, certificate, oracle)


def two_contact_area(payload):
    from s20_reference import two_contact_oracle
    return _area_exposure(payload, two_contact_oracle(payload), two_contact_oracle)


def _area_exposure(payload, certificate, check_face):
    body_hash=hashlib.sha256(encode(payload)).hexdigest()
    need(body_hash==certificate["payload_sha256"],"original payload digest")
    need(certificate==check_face(payload),"original clipped face and root certificate")
    dt=exact(payload["dt"])
    coords=[tuple(map(exact,x["position"])) for x in payload["sites"][:5]]
    a,b,c,d,e=coords
    velocity=scale(tuple(map(exact,payload["sites"][4]["velocity"])),dt)
    disp=minus(e,d)
    g=[minus(p,d) for p in (a,b,c)]
    determinant=abs(det(g))
    side=list(zip(*g))
    alpha=solve(side,disp)
    dalpha=solve(side,velocity)
    qa,qb,qc=map(F,certificate["predicate_coefficients"])
    mid=-qb/(2*qa)
    fmin=qc-qb*qb/(4*qa)
    wl,wh=sqrt_bounds(-fmin/qa)
    root0,root1=certificate["root_s_bounds"]
    need(root0==bounds_text((mid-wh,mid-wl)) and root1==bounds_text((mid+wl,mid+wh)),
         "normalized root brackets")
    need(0<wl<=wh and wh-wl <= min(F(1,10**10), 2*wl/F(10**8)), "event-relative E5 root width")

    # N = |E-D|, H = 1/prod(alpha), q=N*H. alpha is affine in s.
    sl,sh=mid-wh,mid+wh
    lower=[min(x+sl*v,x+sh*v) for x,v in zip(alpha,dalpha)]
    need(min(lower)>0 and determinant>0, "positive cone factors")
    nmin,nmax=norm_interval(disp,velocity,sl,sh)
    need(nmin>0,"distinct DE generators throughout the event")
    speed=sqrt_bounds(dot(velocity,velocity))[1]
    hmax=1/prod(lower)
    ratios=[abs(x)/m for x,m in zip(dalpha,lower)]
    slope=sum(ratios)
    qmax=nmax*hmax
    dqmax=hmax*(speed+nmax*slope)
    ddqmax=hmax*(speed*speed/nmin+2*speed*slope+nmax*(slope*slope+sum(x*x for x in ratios)))
    curvature=rounded(wh*wh*ddqmax,True)

    def endpoint(z):
        sl,sh=sorted((mid+wl*z,mid+wh*z))
        normlo,normhi=norm_interval(disp,velocity,sl,sh)
        spans=[sorted((x+sl*v,x+sh*v)) for x,v in zip(alpha,dalpha)]
        qlo=normlo/prod(h for _,h in spans)
        qhi=normhi/prod(l for l,_ in spans)
        return rounded(qlo,False),rounded(qhi,True)

    # The independently computed triangle vertices at the exact event centre
    # also bound the physical cross-product area, without the determinant formula.
    middle=certificate["quantile_polygons"][1]
    vertices=[]
    for vertex in middle["vertices"]:
        need(all(lo==hi for lo,hi in vertex),"exact midpoint triangle")
        vertices.append(tuple(F(pair[0]) for pair in vertex))
    u,v=minus(vertices[1],vertices[0]),minus(vertices[2],vertices[0])
    cross=tuple(u[(i+1)%3]*v[(i+2)%3]-u[(i+2)%3]*v[(i+1)%3] for i in D)
    cross_area=tuple(x/2 for x in sqrt_bounds(dot(cross,cross)))
    factor=fmin*fmin/(8*determinant)
    central=tuple(factor*x for x in endpoint(F(0)))
    need(max(central[0],cross_area[0])<=min(central[1],cross_area[1]),"independent triangle cross product")

    rows=[]
    for divisions in (32,64,128):
        bounded=weighted_integral(endpoint,curvature,divisions)
        enclosed=rounded(dt*wl*factor*bounded[0],False),rounded(dt*wh*factor*bounded[1],True)
        need(0<enclosed[0]<=enclosed[1],"positive time-integrated area")
        rows.append(dict(subintervals=divisions,exposure=bounds_text(enclosed)))
    brackets=[tuple(map(F,row["exposure"])) for row in rows]
    lo=max(p[0] for p in brackets)
    hi=min(p[1] for p in brackets)
    need(lo<=hi and all(b-a<=pb-pa for (pa,pb),(a,b) in zip(brackets,brackets[1:])),
         "consistent tightening enclosures")
    need(brackets[-1][1]-brackets[-1][0]<=brackets[-1][0]/1000,
         "E2a finest relative area uncertainty exceeds 0.1 percent")
    # Sensitivity of w*integral(weight*q(mid+w*z)) to its one root radius.
    root_error=rounded(dt*factor*(wh-wl)*F(16,15)*(qmax+wh*dqmax),True)
    need(root_error<=lo/10000,"root uncertainty exceeds 0.01 percent of positive area")
    return dict(schema="s20-de-time-integrated-area-v1",payload_sha256=body_hash,
                presence_certificate_sha256=hashlib.sha256(encode(certificate)).hexdigest(),
                pair=certificate["pair"],image=certificate["image"],physical_dt=str(dt),
                squared_distance_enclosure_bits=PRECISION,normalized_root_radius=bounds_text((wl,wh)),
                root_time_width_upper=str(dt*(wh-wl)),normalized_factor_curvature_upper=str(curvature),
                midpoint_cross_product_area=bounds_text(cross_area),levels=rows,
                area_time=bounds_text((lo,hi)),relative_interval_width=str((hi-lo)/lo),
                root_contribution_upper=str(root_error),root_relative_upper=str(root_error/lo),
                outside_event_area="0",units="code length squared times code time")


if __name__=="__main__":
    literal=json.loads(Path("literal.json").read_bytes())
    original=json.loads(Path("certificate.json").read_bytes())
    result=area_exposure(literal,original)
    Path("area.json").write_bytes(encode(result))
