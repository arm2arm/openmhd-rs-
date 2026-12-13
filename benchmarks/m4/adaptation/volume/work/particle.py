"""Path derivative of the particle CIC potential on the stored trajectory."""
import numpy as np
from frozen import check
from sample import cic, peak, require


def mean_gradient(phi, a, b, n):
    # Work in grid units. Within a voxel a trilinear basis function has
    # a quadratic derivative on a straight path. Two Gauss points suffice.
    start, delta = n*a, n*(b-a)
    cuts = {0., 1.}
    for x, v in zip(start, delta, strict=True):
        if v:
            lo, hi = sorted((x, x+v))
            for j in range(int(np.floor(lo))+1, int(np.ceil(hi))):
                t = (j-x)/v
                if 0 < t < 1:
                    cuts.add(t)
    knots = np.array(sorted(cuts))
    width = np.diff(knots)
    t = (knots[1:]+knots[:-1])/2
    z = np.concatenate((t-width/np.sqrt(12), t+width/np.sqrt(12)))
    x = start+z[:, None]*delta
    left = np.floor(x).astype(int)
    frac = x-left
    grad = np.zeros_like(x)
    for bits in np.ndindex(2, 2, 2):
        ix, iy, iz = ((left+bits) % n).T
        value = phi[ix+n*(iy+n*iz)]
        w = np.where(bits, frac, 1-frac)
        for k in range(3):
            grad[:, k] += (2*bits[k]-1)*value*w[:, (k+1)%3]*w[:, (k+2)%3]
    return (0.5*n*np.tile(width, 2)) @ grad, len(width)-1


def check_rule():
    n = 8
    # Vary all coordinates, cross multiple planes in both directions
    # and cross the periodic seam. Include a stationary point.
    phi = np.sin(np.arange(n**3)*0.327) + 2.5
    a = np.array([0.94, 0.1, 0.5])
    b = np.array([1.23, -0.5, 0.7])
    grad, count = mean_gradient(phi, a, b, n)
    reverse, _ = mean_gradient(phi+3., b, a, n)
    require(count >= 5, "no periodic segments")
    check(grad-reverse, "reverse and constant mode", 1e-12)
    values = cic(n, np.stack((a, b))) @ phi
    check((b-a) @ grad-(values[1]-values[0]), "manufactured integral", 1e-12)
    stationary, _ = mean_gradient(np.ones(n**3), a, a, n)
    check(stationary, "stationary uniform potential")


def measure(mesh, a, b, p, q, h, expected):
    m = p[:, 0]
    require(np.array_equal(m, q[:, 0]), "particle mass")
    n = mesh.n
    x, y = p[:, 1:4], q[:, 1:4]
    first, last = cic(n, x), cic(n, y)
    g0, g1 = first @ a["force"].T, last @ b["force"].T
    v = p[:, 4:7]+h*g0/2
    check(q[:, 4:7]-v-h*g1/2, "particle closing impulse")
    dx = h*v
    check(y-x-dx-np.rint(y-x-dx), "unwrapped particle drift")
    # Remove this particle at both times, before differencing the
    # potential. Retain every other source, including the gas.
    rows = (m[:, None]/2*(first+last)).reshape(len(m), n, n, n)
    axes = (1, 2, 3)
    self_phi = np.fft.ifftn(np.fft.fftn(rows, axes=axes)*mesh.kernel,
                            axes=axes).real.reshape(len(m), -1)*n**3
    d = last-first
    diagonal = m*np.sum(d*self_phi, axis=1)
    check(diagonal.sum()-(b["diagonal"]-a["diagonal"]), "particle diagonal")
    other = (a["phi"]+b["phi"])/2-self_phi
    drop = m*np.sum(d*other, axis=1)
    values = [mean_gradient(z, u, u+w, n) for z, u, w in zip(other, x, dx, strict=True)]
    secant = -np.stack([item[0] for item in values])
    error = check(drop+m*np.sum(dx*secant, axis=1), "particle path work")
    kinetic = m/2*np.sum((q[:, 4:7]-p[:, 4:7])*(q[:, 4:7]+p[:, 4:7]), axis=1)
    mean = (g0+g1)/2
    drift = m*np.sum(dx*mean, axis=1)
    moment = kinetic-drift
    force = m*np.sum(dx*(mean-secant), axis=1)
    check(kinetic+drop-moment-force, "particle decomposition")
    check((kinetic+drop).sum()-expected, "particle budget")
    # Change in joint impulse if only particles used the secant gradient.
    impulse = h*(m @ (secant-mean))
    return dict(moment=float(moment.sum()), force=float(force.sum()),
                residual=float((kinetic+drop).sum()), error=error,
                planes=sum(t for _, t in values), impulse=impulse.tolist(),
                peak_impulse=peak(impulse),
                rms=float(np.sqrt(np.mean(np.sum((mean-secant)**2, axis=1)))))
