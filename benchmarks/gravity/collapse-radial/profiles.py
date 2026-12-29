"""Spherical finite-volume profiles for the isolated collapse reference, G=M=R=1.

Input rows are (volume-mean density, mass-mean radial velocity, volume-mean
thermal pressure). The shell representation is piecewise constant. No
particle-count cut or physical acceptance decision is applied here.
"""
from fractions import Fraction
import math


GAMMA = 5/3
BINS = 32
TIMES = (75, 80, 85)


def require(ok, label):
    if not ok:
        raise ValueError(label)


def finite(value):
    return type(value) in (float, int) and math.isfinite(value)


def validate(profile, n):
    require(type(n) is int and n > 0 and isinstance(profile, (list, tuple))
            and len(profile) in (2*n, 3*n), "expected two or three radii of shells")
    for row in profile:
        require(isinstance(row, (list, tuple)) and len(row) == 3 and all(map(finite, row))
                and row[0] > 0 and row[2] > 0, "invalid shell state")


def core_radius(n, eps):
    require(finite(eps) and eps > 0, "invalid softening")
    # Use the decimal softening so a cut on an exact shell edge counts it once.
    cut = max(3*Fraction(str(eps)), Fraction(2, n))
    require(cut < 1, "no resolved radial interval inside one radius")
    return cut


def volume(a, b):
    """Spherical volume between radii, with the difference of cubes factored."""
    lo, hi = float(a), float(b)
    value = (4*math.pi/3)*float(b-a)*(hi*hi+hi*lo+lo*lo)
    require(finite(value) and value > 0, "invalid overlap volume")
    return value


def average(profile, n, lo, hi, entropy=False):
    """Contributors are counted once per interval, including partial overlaps."""
    first, stop = math.floor(n*lo), math.ceil(n*hi)
    masses, momenta, pressures, logs = [], [], [], []
    for i in range(first, stop):
        part = volume(max(lo, Fraction(i, n)), min(hi, Fraction(i+1, n)))
        rho, v, p = profile[i]
        mass = rho*part
        masses.append(mass)
        momenta.append(v*mass)
        pressures.append(p*part)
        if entropy:
            logs.append(mass*(math.log(p)-GAMMA*math.log(rho)))
    size = volume(lo, hi)
    mass, pv = math.fsum(masses), math.fsum(pressures)
    require(min(mass, pv) > 0 and finite(mass) and finite(pv), "unrepresentable shell integrals")
    values = dict(mass=mass, rho=mass/size, vr=math.fsum(momenta)/mass,
                  pressure=pv/size, u=pv/((GAMMA-1)*mass))
    if entropy:
        values["mean_log_k"] = math.fsum(logs)/mass
    require(all(map(finite, values.values())) and min(values["rho"], values["pressure"], values["u"]) > 0,
            "invalid shell averages")
    return dict(values, count=stop-first, below_200=stop-first < 200)


def scaled(rows):
    """All normalizations use the reference (right) in the region being compared."""
    numerator, denominator = {}, {}
    for k in ("rho", "u", "vr"):
        numerator[k] = math.fsum((b["volume"] if k == "rho" else b["right"]["mass"])
                                 *abs(b["left"][k]-b["right"][k]) for b in rows)
        denominator[k] = math.fsum(b["right"]["mass"]*(abs(b["right"]["u"]) if k == "u" else 1.)
                                   for b in rows)
    require(all(v > 0 and finite(v) for v in denominator.values()), "invalid normalization")
    values = {k: numerator[k]/denominator[k] for k in numerator}
    require(all(map(finite, values.values())), "nonfinite profile difference")
    return dict(values, numerator=numerator, denominator=denominator, bin_count=len(rows),
                lo=rows[0]["lo"], hi=rows[-1]["hi"], left_mass=math.fsum(b["left"]["mass"] for b in rows),
                right_mass=denominator["rho"])


def compare(left, nl, right, nr, eps):
    """Compare common [0,2] in 64 bins. Only core/resolved use the cut fragments."""
    validate(left, nl)
    validate(right, nr)
    cut = core_radius(min(nl, nr), eps)

    def bin_row(i, lo, hi):
        return dict(i=i, lo=float(lo), hi=float(hi), volume=volume(lo, hi),
                    left=average(left, nl, lo, hi), right=average(right, nr, lo, hi))

    bins, core, resolved, split = [], [], [], None
    for i in range(2*BINS):
        lo, hi = Fraction(i, BINS), Fraction(i+1, BINS)
        row = bin_row(i, lo, hi)
        bins.append(row)
        if i >= BINS:
            continue
        if hi <= cut:
            core.append(row)
        elif lo >= cut:
            resolved.append(row)
        else:
            split = dict(core=bin_row(i, lo, cut), resolved=bin_row(i, cut, hi))
            core.append(split["core"])
            resolved.append(split["resolved"])
    regions = dict(full=scaled(bins[:BINS]), resolved=scaled(resolved), core=scaled(core),
                   exterior=scaled(bins[BINS:]), all=scaled(bins))
    return dict(nl=nl, nr=nr, eps=eps, core_radius=float(cut), bins=bins, split_bin=split,
                regions=regions)


def peak(profile, n, cut):
    """Choose the strongest positive pressure drop first, without a fallback peak."""
    scores = [(n*(math.log(profile[f-1][2])-math.log(profile[f][2])), f)
              for f in range((3*n+99)//100, 3*n//4+1)]
    slope, f = max(scores, key=lambda pair: pair[0])
    out = dict(face=None, radius=None, gradient=None, in_core=None, flank_touches_core=None,
               supported=False, reasons=[])
    if slope <= 0:
        return dict(out, reasons=["no_pressure_drop"])
    r = Fraction(f, n)
    out.update(face=f, radius=float(r), gradient=slope, in_core=r <= cut)
    # Face f lies between shells f-1 and f. Omit these two shells entirely.
    if f < 4 or f+4 > len(profile):
        return dict(out, reasons=["insufficient_flanks"])
    a, b = Fraction(f-4, n), Fraction(f+4, n)
    d = average(profile, n, a, Fraction(f-1, n), entropy=True)
    u = average(profile, n, Fraction(f+1, n), b, entropy=True)
    reasons = ["no_"+name for k, name in (("rho", "density_rise"), ("vr", "compression"),
                                         ("pressure", "pressure_rise"), ("mean_log_k", "entropy_rise"))
               if d[k] <= u[k]]
    return dict(out, downstream=d, upstream=u, supported=True, flank_touches_core=a <= cut,
                reasons=reasons)


def shock(series, n, eps):
    """Track three pressure candidates. A failed screen has no inferred shock radius."""
    require(isinstance(series, dict) and set(series) == set(TIMES)
            and all(type(t) is int for t in series), "expected times 75, 80 and 85")
    for t in TIMES:
        validate(series[t], n)
    require(len({len(s) for s in series.values()}) == 1, "changed radial domain")
    cut = core_radius(n, eps)
    frames = {str(t): peak(series[t], n, cut) for t in TIMES}
    reasons = [f"{t}_{reason}" for t, frame in frames.items() for reason in frame["reasons"]]
    first, center, last = (frames[str(t)] for t in TIMES)
    radii = [f["radius"] for f in (first, center, last)]
    speed = mach = outward = None
    if None not in radii:
        outward = radii[0] < radii[1] < radii[2]
        speed = (radii[2]-radii[0])/.10
        if not outward:
            reasons.append("not_outward")
        if center["supported"]:
            upstream = center["upstream"]
            sound = math.sqrt(GAMMA*upstream["pressure"]/upstream["rho"])
            require(finite(sound) and sound > 0, "invalid upstream sound speed")
            mach = (speed-upstream["vr"])/sound
            require(finite(mach), "invalid upstream Mach number")
            if mach <= 1:
                reasons.append("not_supersonic")
    return dict(detected=not reasons, radius=None if reasons else center["radius"],
                candidate_radius=center["radius"], speed=speed, mach=mach, outward=outward,
                in_core=center["in_core"], core_radius=float(cut), dr=1/n,
                frames=frames, reasons=reasons)
