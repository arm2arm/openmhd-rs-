"""Separate nodal potential changes from measured gas and particle work."""
import numpy as np
from frozen import check, cic, normalized, require


def source(mesh, f, offset, factors, energy, diagonal):
    """Use the archived weights and lab coordinates, independently of the kicks."""
    m = f["gas"][:, 8]
    dm = f["dm"]
    w = normalized(f["rows"], factors)
    d = cic(mesh.n, dm[:, 1:4]-offset)
    dark = dm[:, 0] @ d
    gas = m @ w
    check(gas.sum()-m.sum(), "gas deposit")
    check(dark.sum()-dm[:, 0].sum(), "particle deposit")
    nodes = gas+dark
    rho = nodes.reshape((mesh.n,)*3)
    phi = np.fft.ifftn(np.fft.fftn(rho)*mesh.kernel).real.ravel()*mesh.n**3
    check(0.5*(phi @ nodes)-energy, "total deposited energy")
    own = 0.5*dm[:, 0] @ mesh.particle_self(d, dm[:, 0])
    check(own-diagonal, "particle self energy")
    return dict(ids=f["ids"], mass=m, w=w, bare=f["rows"], dark=dark, phi=phi,
                energy=energy, diagonal=diagonal)


def partition(a, b, work):
    """Symmetric product rule on corresponding nodes of the translated grid."""
    require(a["ids"] == b["ids"], "owner change during gravity interval")
    phi = 0.5*(a["phi"]+b["phi"])
    mean_mass = 0.5*(a["mass"]+b["mass"])
    mean_w = 0.5*(a["w"]+b["w"])
    flux = (b["mass"]-a["mass"]) @ mean_w
    shape = mean_mass @ (b["bare"]-a["bare"])
    correction = mean_mass @ ((b["w"]-b["bare"])-(a["w"]-a["bare"]))
    check(flux+shape+correction-(b["mass"] @ b["w"]-a["mass"] @ a["w"]),
          "gas change by node")
    dark = b["dark"]-a["dark"]
    changes = [float(v @ phi) for v in (flux, shape, correction, dark)]
    check(sum(changes)-(b["energy"]-a["energy"]), "quadratic energy change")
    self_change = float(b["diagonal"]-a["diagonal"])
    residual_gas = float(work[0]+sum(changes[:3]))
    residual_dm = float(work[1]+changes[3]-self_change)
    return dict(mass=changes[0], shape=changes[1], correction=changes[2],
                particles=changes[3], diagonal=self_change,
                gas_work=float(work[0]), particle_work=float(work[1]),
                gas_residual=residual_gas, particle_residual=residual_dm)


def total(first, last, edits, parts):
    delta = last-first
    change = float(delta[4]+delta[9]+delta[10]-delta[11])
    result = {k:sum(v[k] for v in parts) for k in parts[0]}
    error = check(result["gas_residual"]+result["particle_residual"]+edits-change,
                  "two-species work partition")
    return dict(**result, edits=edits, change=change, reconstruction=error)
