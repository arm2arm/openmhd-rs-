"""Public analytic source benchmark for #546. No external radiation inputs."""
import json
from math import asinh, exp, log, log10, pi, sqrt
import sys

# SI constants and cgs number densities, as in COOLING_RATES_SPEC sections 3–5.
KB = 1.380649e-23
MP = 1.67262192595e-27
ME = 9.1093837139e-31
SIGMA = 6.6524587051e-29
C = 299792458.
PLANCK = 6.62607015e-34
TCMB = 2.72548
ARAD = 8*pi**5*KB**4 / (15*(PLANCK*C)**3)
X, Y = .76, .24
HE = Y/(4*X)
NE_MAX = 1+2*HE
H0 = 70000/3.0856775814913673e22
GIGAYEAR = 1e9*365.25*86400
NH = 1e-6
T_INITIAL = 20000.
FIXTURE = (1e-13, 6e-14, 2e-15, 4e-25, 5e-25, 4e-26)
NAMES = ("u", "temperature", "electron", "hi", "hii", "hei", "heii", "heiii",
         "atomic", "photo", "cmb")


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def age(a):
    return 2*asinh(sqrt(.7/.3)*a**1.5)/(3*H0*sqrt(.7))


def radiation(q, lit):
    # A branch that agrees on either side of every lit knot.
    need(0 <= q <= 1.25, "epoch")
    if not lit:
        return (0.,)*6
    need(q <= 1, "unsupported light")
    if q <= .25:
        factor = 10**(4*q-1)
    elif q <= .5:
        factor = 4**(4*q-1)
    elif q <= .75:
        factor = 4**(3-4*q)
    else:
        factor = 10**(15-20*q)
    return tuple(factor*v for v in FIXTURE)


def fractions(t, n_h, electron, rates):
    """Normalized H and He population weights from products of chain rates."""
    d = sqrt(t)/(1+sqrt(t/1e5))
    r = (t/1e3)**(-.2)/(sqrt(t)*(1+(t/1e6)**.7))
    die = exp(-470000/t)*(1+.3*exp(-94000/t))/t**1.5
    # In collisional equilibrium cancel ne before evaluating the neutral limit.
    m = n_h*electron if rates[0] else 1.
    up_h = rates[0]+m*5.85e-11*d*exp(-157809.1/t)
    dn_h = m*8.4e-11*r
    up1 = rates[1]+m*2.38e-11*d*exp(-285335.4/t)
    up2 = rates[2]+m*5.68e-12*d*exp(-631515/t)
    dn1 = m*(1.5e-10*t**(-.6353)+1.9e-3*die)
    dn2 = m*3.36e-10*r
    h = dn_h+up_h
    he = dn1*dn2+up1*(dn2+up2)
    return dn_h/h, up_h/h, dn1*dn2/he, up1*dn2/he, up1*up2/he


def state(n_h, rates, *, u=None, temperature=None):
    """Eliminate temperature analytically at fixed u. Only xe = ne/nH is unknown."""
    need((u is not None) != (temperature is not None), "select energy or temperature")
    gas = 1.5*KB*X/MP
    low, high = 0., NE_MAX
    for _ in range(60):
        x = (low+high)*.5
        t = temperature if u is None else u/(gas*(1+HE+x))
        species = fractions(t, n_h, x, rates)
        charge = species[1]+HE*(species[3]+2*species[4])
        if charge >= x:
            low = x
        else:
            high = x
        if high-low <= 2e-16:
            break
    need(abs(charge-x) <= 1e-12, "charge solve")
    actual = gas*t*(1+HE+charge)
    if u is not None:
        need(abs(actual-u) <= 1e-12*u, "caloric identity")
    return (actual, t, charge, *species)


def balance(n_h, q, rates, gas):
    """Specific atomic loss, photo gain, signed CMB loss in J/(kg s)."""
    _, t, xe, hi, hii, hei, heii, heiii = gas
    rho = n_h*1e6*MP/X
    sqrt_t = sqrt(t)
    damp = 1+sqrt(t/1e5)
    rec = sqrt_t*(t/1e3)**(-.2)/(1+(t/1e6)**.7)
    die = exp(-470000/t)*(1+.3*exp(-94000/t))/t**1.5
    gaunt = 1.1+.34*exp(-(5.5-log10(t))**2/3)
    # Group terms by absorber instead of following the solver's channel array.
    h_loss = (hi*(7.50e-19*exp(-118348/t)+1.27e-21*sqrt_t*exp(-157809.1/t))/damp
              + hii*8.70e-27*rec)
    he_loss = (hei*9.38e-22*sqrt_t*exp(-285335.4/t)/damp
               + heii*((5.54e-17*t**(-.397)*exp(-473638/t)
                        + 4.95e-22*sqrt_t*exp(-631515/t))/damp
                       + 1.55e-26*t**.3647+1.24e-13*die)
               + heiii*3.48e-26*rec)
    brems = 1.42e-27*gaunt*sqrt_t*(hii+HE*(heii+4*heiii))
    atom = .1*xe*n_h*n_h*(h_loss+HE*he_loss+brems)/rho
    photo = .1*n_h*(hi*rates[3]+HE*(hei*rates[4]+heii*rates[5]))/rho
    bg = TCMB*10**q
    cmb = 4*SIGMA*ARAD*bg**4*KB*(t-bg)*xe*X/(ME*C*MP)
    return atom, photo, cmb


def observe(q, lit, y):
    gas = state(NH, radiation(q, lit), u=y[0])
    return dict(q=q, **dict(zip(NAMES, (*gas, *y[1:]), strict=True)))


def rhs(q, lit, u):
    rates = radiation(q, lit)
    gas = state(NH, rates, u=u)
    dt = log(10)/(H0*sqrt(.3*10**(3*q)+.7))
    atom, photo, cmb = (v*dt for v in balance(NH, q, rates, gas))
    return (photo-atom-cmb, atom, photo, cmb)


def integrate(mode, steps):
    """Classical RK4 in elapsed log scale factor. Split the UV turn-on exactly."""
    need(mode in ("zero", "test") and steps in (2048, 4096), "unregistered trajectory")
    start = state(NH, radiation(1.25, False), temperature=T_INITIAL)[0]
    y = (start, 0., 0., 0.)
    h = .25/steps
    history = [observe(1.25, False, y)]
    for i in range(steps*5):
        q = 1.25-i*h
        lit = mode == "test" and i >= steps
        k1 = rhs(q, lit, y[0])
        k2 = rhs(q-.5*h, lit, y[0]+.5*h*k1[0])
        k3 = rhs(q-.5*h, lit, y[0]+.5*h*k2[0])
        k4 = rhs(q-h, lit, y[0]+h*k3[0])
        y = tuple(old+h*(a+2*(b+c)+d)/6 for old, a, b, c, d in zip(y, k1, k2, k3, k4))
        if (i+1) % (steps//8) == 0:
            history.append(observe(q-h, lit, y))
    return dict(mode=mode, steps=steps, rows=history)


def root(function, lo, hi):
    """Increasing sign bracket. No claim of global branch uniqueness."""
    need(function(lo) < 0 < function(hi), "dense root bracket")
    for _ in range(75):
        mid = (lo+hi)/2
        if function(mid) < 0:
            lo = mid
        else:
            hi = mid
    return (lo+hi)/2


def dense(q):
    """Compare the G3 reference and an epoch-specific full-net-loss calibration."""
    u4 = 1.5*KB*1e4*(2*X+.75*Y)/MP
    cold = 1.5*KB*1e3*(X+.25*Y)/MP
    sn = u4*1e4
    hot = cold+sn/1001
    fraction = (u4-cold)/(hot-cold)
    gain = (.1*sn-.9*cold)/(2.1*GIGAYEAR)

    def loss(n_h, f, q, lit):
        rates = radiation(q, lit)
        ion = state(n_h*f, rates, u=hot)
        atom, photo, cmb = balance(n_h*f, q, rates, ion)
        return f*(atom-photo+cmb)/gain-(1-f)

    def gate(q, lit):
        return 10**root(lambda x: loss(10**x, fraction, q, lit), -8., 4.)

    fixed = gate(0., False)
    lit = q < 1.
    actual = gate(q, lit)
    result = dict(q=q, fixed=fixed, recalibrated=actual)
    for name, n_h in (("fixed", fixed), ("recalibrated", actual)):
        f = root(lambda x: loss(n_h, x, q, lit), 2**-40, 1.)
        result[name+"_cold"] = 1-f
        result[name+"_u"] = (cold+f*(hot-cold))/u4
        result[name+"_ordinary"] = state(n_h, radiation(q, lit), temperature=1e4)[0]/u4
    return result


if __name__ == "__main__":
    print(json.dumps(integrate(sys.argv[1], int(sys.argv[2])), sort_keys=True, allow_nan=False))
