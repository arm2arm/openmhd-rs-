"""One-edit diagnostic at fixed time, with the original donor densities."""
import numpy as np
from sample import require, peak, cic


def compare_edit(mesh, old, new, jump):
    old_ids, a, dm, wa = old
    new_ids, b, _, wb = new
    split = len(a) < len(b)
    shared = sorted(set(old_ids) & set(new_ids))
    ia, ib = ([ids.index(k) for k in shared] for ids in (old_ids, new_ids))
    special, = set(old_ids) ^ set(new_ids)
    site = (new_ids if split else old_ids).index(special)
    require(np.array_equal(a[ia, :3], b[ib, :3]), "moved survivor")
    before, after = wa*a[:, 6:7], wb*b[:, 6:7]
    s = (1 if split else -1)*(before[ia]-after[ib])
    require(np.min(s) >= -1e-12, "negative overlap weights")
    target = (after if split else before)[site]
    dv = s.sum(axis=1)
    terms = [peak(s.sum(axis=0)-target)]
    current = wb*b[:, 8:9]
    retain = current.copy()
    if split:
        density = a[ia, 8:13]/a[ia, 6:7]
        transfer = dv[:, None]*density
        terms.append(peak(b[site, 8:13]-transfer.sum(axis=0)))
        retain[ib] = after[ib]*density[:, :1]
        retain[site] = density[:, 0] @ s
    else:
        density = a[site, 8:13]/a[site, 6]
        transfer = dv[:, None]*density
        terms.append(peak(a[site, 8:13]-transfer.sum(axis=0)))
        retain = wa[ia]*a[ia, 8:9]+s*density[0]
    terms.append(peak((1 if split else -1)*(a[ia, 8:13]-b[ib, 8:13])-transfer))
    terms.append(peak(retain.sum(axis=1)-b[:, 8]))
    terms.append(peak(retain.sum(axis=0)-a[:, 8] @ wa))
    dark = cic(mesh.n, dm[:, 1:4])
    points = dm[:, 0] @ dark
    old_grid = a[:, 8] @ wa+points
    kept_grid = retain.sum(axis=0)+points
    new_grid = b[:, 8] @ wb+points

    def potential(grid):
        mass = grid.reshape((mesh.n,)*3)
        return np.fft.ifftn(np.fft.fftn(mass)*mesh.kernel).real.ravel()*mesh.n**3

    initial = potential(old_grid)
    final = potential(new_grid)
    predicted = 0.5*((current-retain).sum(axis=0) @ (initial+final))
    keep_error = abs(0.5*(kept_grid @ potential(kept_grid)-old_grid @ initial))
    terms += [abs(predicted-jump), keep_error]

    def particle_force(gas_nodes):
        return mesh.solve(np.concatenate((gas_nodes[None, :], dark)),
                          np.r_[1., dm[:, 0]])[0][1:]

    f = particle_force(a[:, 8] @ wa)
    force_error = peak(particle_force(retain.sum(axis=0))-f)
    terms.append(force_error)
    require(all(np.isfinite(t) and t <= 1e-10 for t in terms), "overlap audit")
    return dict(transfers=int(np.sum(dv > 1e-14)), prediction=float(predicted),
                mass_l1=float(np.abs(new_grid-old_grid).sum()),
                force_change=peak(particle_force(b[:, 8] @ wb)-f),
                retained_force_error=force_error, retained_jump=float(keep_error),
                prediction_error=float(abs(predicted-jump)), max_residual=float(max(terms)))
