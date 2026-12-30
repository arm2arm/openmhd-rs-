"""Plane averages of the 30^3 long PM operator in the periodic unit box."""

from dataclasses import dataclass
from math import ceil, cos, exp, floor, fsum, pi, sin, tau

N = 30
ORDER = {
    4: ((.3399810435848563, .6521451548625461), (.8611363115940526, .3478548451374538)),
    8: ((.1834346424956498, .362683783378362), (.525532409916329, .3137066458778873),
        (.7966664774136267, .2223810344533745), (.9602898564975363, .1012285362903763)),
}


def dot(a, b):
    return fsum(x*y for x, y in zip(a, b))


def kernel(r):
    """Real circulant potential and acceleration, target minus source node."""
    phi, force = [], []
    for j in range(1, N//2+1):
        k = tau*j
        x = k/(2*N)
        length = -4*pi*exp(-(.05*k)**2)/(k*k*(sin(x)/x)**4)
        weight = length if j == N//2 else 2*length
        phi.append(weight*cos(k*r/N))
        if j != N//2:
            force.append(k*weight*sin(k*r/N))
    return fsum(phi), fsum(force)


TABLE = [kernel(i if i <= N//2 else i-N) for i in range(N)]


def cic(x):
    u = N*x
    i = floor(u)
    t = u-i
    w = [0.]*N
    w[i % N], w[(i+1) % N] = 1-t, t
    return w


def row(x, width):
    """CIC averages, derivatives in translation and width."""
    if width == 0:
        i = floor(N*x)
        if N*x == i:
            raise ValueError("point on a CIC knot")
        dx = [0.]*N
        dx[i % N], dx[(i+1) % N] = -N, N
        return cic(x), dx, [0.]*N
    if not 0 < width <= 1:
        raise ValueError("slab width")
    lo, hi = x-width/2, x+width/2
    knots = [lo, *(i/N for i in range(floor(N*lo)+1, ceil(N*hi))), hi]
    ends = list(map(cic, knots))
    avg = [fsum(.5*(b-a)*(l+r) for a,b,l,r in zip(knots, knots[1:], col, col[1:]))/width
           for col in zip(*ends)]
    dx = [(h-l)/width for l,h in zip(ends[0], ends[-1])]
    dw = [(.5*(h+l)-v)/width for l,h,v in zip(ends[0], ends[-1], avg)]
    return avg, dx, dw


@dataclass(frozen=True)
class Body:
    x: float
    mass: float
    width: float = 0.


def displacement(a, b):
    delta = b.x-a.x
    return Body(delta-round(delta), b.mass-a.mass, b.width-a.width)


def offset(a, v, t):
    return Body(a.x+t*v.x, a.mass+t*v.mass, a.width+t*v.width)


def move(bodies, velocities, t):
    return [offset(a, v, t) for a, v in zip(bodies, velocities)]


def field(bodies, rows):
    rho = [dot([b.mass for b in bodies], column) for column in zip(*(r[0] for r in rows))]
    return [[fsum(m*TABLE[(j-i) % N][k] for i,m in enumerate(rho))
             for j in range(N)] for k in (0,1)]


@dataclass(frozen=True)
class Sample:
    phi: float
    spectral: float
    binding: float
    width: float


def gather(rows, source):
    phi, g = source
    return [Sample(dot(r, phi), dot(r, g), -dot(dx, phi), dot(dw, phi))
            for r,dx,dw in rows]


class Operator:
    def __init__(self, gas_count):
        self.n = gas_count
        self.calls = 0

    def solve(self, bodies):
        self.calls += 1
        if self.calls > 256 or not (0 < self.n < len(bodies) <= 21):
            raise ValueError("projection budget or inventory")
        n = self.n
        rows = [row(b.x, b.width) for b in bodies]
        gas = field(bodies[:n], rows[:n])
        points = field(bodies[n:], rows[n:])
        return {"lg": gather(rows[:n], gas),
                "lx": gather(rows[:n], points)+gather(rows[n:], gas)}


def energy(bodies, samples):
    # The self term appears twice in the derivative. Each cross pair
    # likewise occurs once on each of its two targets.
    return .5*fsum(b.mass*s.phi for b,s in zip(bodies, samples))


def slope(n, bodies, samples, velocity):
    triples = list(zip(bodies, samples, velocity))
    return dict(mass=fsum(v.mass*s.phi for _,s,v in triples),
                width=fsum(b.mass*v.width*s.width for b,s,v in triples),
                gas=fsum(-b.mass*v.x*s.binding for b,s,v in triples[:n]),
                dm=fsum(-b.mass*v.x*s.binding for b,s,v in triples[n:]))


def cuts(bodies, delta):
    knots = {0., 1.}
    for b,v in zip(bodies, delta):
        for side in (-.5, .5):
            x = b.x + side*b.width
            dx = v.x + side*v.width
            lo, hi = sorted((x, x+dx))
            for i in range(floor(N*lo)+1, ceil(N*hi)):
                if dx:
                    t = (i/N-x)/dx
                    if 0 < t < 1:
                        knots.add(t)
    return sorted(knots)


def integrate(op, bodies, delta, knots, order):
    terms = {"lg": [], "lx": []}
    for a,b in zip(knots, knots[1:]):
        h = (b-a)/2
        for x,w in ORDER[order]:
            for t in (a+h*(1-x), a+h*(1+x)):
                state = move(bodies, delta, t)
                for key, f in op.solve(state).items():
                    terms[key].append((h*w, slope(op.n, state, f, delta)))
    return {key: {k:fsum(w*z[k] for w,z in group) for k in group[0][1]}
            for key,group in terms.items()}
