"""Small dense O3/O4 and B9 references (REANA only). No timestepping."""

from fractions import Fraction as F
from math import prod

import mpmath as mp

from algebra import check, load, real, require, spectrum
from fit import BASIS, MESHES, owner


def projection(c, mass, rhs):
    h = c.T * mass * c
    diagonal = [h[j, j] for j in range(c.cols)]
    fixed, active, near = [], [], []
    for j, v in enumerate(diagonal):
        direct = mp.fsum(mass[i, i] * c[i, j]**2 for i in range(c.rows))
        require(mp.isfinite(v) and v >= 0 and abs(v - direct) < mp.mpf('1e-45'), 'D')
        if all(c[i, j] == 0 for i in range(c.rows)):
            fixed.append(j)
        elif v < mp.mpf('1e-14') * max(diagonal):
            near.append(j)
        else:
            require(v > 0, 'nonpositive active D')
            active.append(j)
    verdict = 'admissible'
    if any(rhs[j] != 0 for j in fixed):
        verdict = 'zero-column-rhs'
    elif near:
        verdict = 'UnresolvedProjectionObservable'
    return dict(H=h, diagonal=diagonal, fixed=fixed, active=active, near=near,
                rhs=rhs, screening=1, verdict=verdict)


def unit8_closed(cells, field, full_k, operator, mass):
    """Expand the factored literal directly, independent of O1 search and O2 LS."""
    data = load('unit8.json')
    spec = data[field]
    a, b, c = spec['denominator_in_1_invroot2_invroot3']
    norm = a + b / mp.sqrt(2) + c / mp.sqrt(3)
    components = len(spec['sample'])
    powers = BASIS['2' if field == 'A' else '3']
    literal = mp.zeros(full_k.rows, full_k.cols)
    physical = mp.zeros(operator.rows, operator.cols)
    for i, target in enumerate(cells):
        sign = [1 if F(x) < F(1, 2) else -1 for x in target['centre']]
        for j, other in enumerate(cells):
            bits = ''.join(str(int(x != y)) for x, y in zip(target['centre'], other['centre']))
            mask = data['masks'].index(bits)
            w = mp.sqrt(real(F(data['W_squared'][mask])))
            for k, row in enumerate(spec['sample']):
                q = row[mask] * w / norm
                col = components * j + k
                for l, power in enumerate(powers):
                    s = prod(v**int(e) for v, e in zip(sign, power))
                    value = spec['positive_corner_coefficients'][k][l] * s
                    literal[(i * components + k) * len(powers) + l, col] = value * q
                for u in range(3):
                    derivative = data['centre_derivative_magnitude'] * sign[u] * q
                    if field == 'phi':
                        physical[3*i + u, col] = derivative
                    elif u != k:
                        out = 3 - u - k
                        physical[3*i + out, col] = derivative if (u+1) % 3 == k else -derivative
    check(full_k, literal, 'unit8 exact K')
    check(operator, physical, 'unit8 signed field')
    gram = physical.T * mass * physical
    expected = spec['diagonal_numerator'] / norm**2
    check(mp.matrix([gram[i, i] for i in range(gram.rows)]),
          mp.matrix([expected] * gram.rows), 'unit8 diagonal')


def assemble(mesh, cells, field, ma):
    """Scatter component blocks into owner columns without multiplying by S."""
    nc = 3 if field == 'A' else 1
    n = len(cells)
    indices = {cell['id']: i for i, cell in enumerate(cells)}
    degree = [3 if nc == 1 and len(c['planes']) == 3 else 2 for c in cells]
    p = sum(nc * len(BASIS[str(d)]) for d in degree)
    coeff, op = mp.zeros(p, nc*n), mp.zeros(3*n, nc*n)
    lifted, offset = mp.zeros(3*n, nc*n), mp.zeros(3*n, 1)
    d_ls = mp.zeros(n, 3*n)
    starts = [0]
    for i, (cell, deg) in enumerate(zip(cells, degree)):
        rec = owner(dict(mesh=mesh, target=cell['id'], field=field, degree=deg),
                    do_audit=False)
        require(rec['verdict'] == 'map' and len(rec['attempts']) == 1, 'missing B-FIT map')
        ids = rec['attempts'][0]['ids']
        out = rec['evaluations']['cell']['maps']
        local = out['curl' if nc == 3 else 'grad']
        lifted[3*i:3*i+3, :] = rec['diagnostic_lift']['field']
        offset[3*i:3*i+3, :] = rec['diagnostic_lift']['field_offset']
        for k in range(nc):
            for j, owner_id in enumerate(ids):
                col = nc * indices[owner_id] + k
                src = k * len(ids) + j
                for r in range(rec['K'].rows):
                    coeff[starts[-1]+r, col] += rec['K'][r, src]
                for r in range(3):
                    op[3*i+r, col] += local[r, src]
                if nc == 3:
                    d_ls[i, col] += out['div'][0, src]
        starts.append(starts[-1] + rec['K'].rows)
        check(op[3*i:3*i+3, :], rec['operator'], 'scatter vs gather')
        check(coeff[starts[-2]:starts[-1], :], rec['baseline']['owner_K'], 'scattered K')
    if mesh == 'unit8':
        unit8_closed(cells, field, coeff, op, ma)
    return dict(K=coeff, Kt=coeff.T, offsets=starts, lift=lifted, lift_t=lifted.T,
                lift_offset=offset), op, d_ls


def dot(x, y):
    return mp.fdot(x, y)


def probe(n, seed):
    return mp.matrix([mp.mpf(((j + 1) * seed) % 31 - 15) / 16 for j in range(n)])


def adjoint_check(op, x, y):
    lhs, rhs = dot(op * x, y), dot(x, op.T * y)
    scale = mp.norm(op * x) * mp.norm(y) + mp.norm(x) * mp.norm(op.T * y)
    require(scale > 0 and abs(lhs-rhs) / scale <= mp.mpf('1e-45'), 'transpose pairing')
    return dict(x=x, y=y, lhs=lhs, rhs=rhs, scale=scale)


def sample(cells, c, g, d, d_ls):
    """Independent smooth O4 fields. Rescale to each declared physical cuboid."""
    phi, grad, a, div, curl = [], [], [], [], []
    bounds = [[min(F(x['bounds'][i][0]) for x in cells),
               max(F(x['bounds'][i][1]) for x in cells)] for i in range(3)]
    freq = [mp.pi / real(hi - lo) for lo, hi in bounds]
    for cell in cells:
        theta = [w * real(F(x) - lo) for w, x, (lo, _) in zip(freq, cell['centre'], bounds)]
        s, t = list(map(mp.sin, theta)), list(map(mp.cos, theta))
        phi.append(prod(s))
        grad.extend(freq[i] * t[i] * s[(i+1) % 3] * s[(i+2) % 3] for i in range(3))
        a.extend([t[0] * s[1] * s[2], 0, 0])
        div.append(-freq[0] * prod(s))
        curl.extend([0, freq[2] * t[0] * s[1] * t[2], -freq[1] * t[0] * t[1] * s[2]])
    phi, grad, a, div, curl = map(mp.matrix, (phi, grad, a, div, curl))
    return dict(phi=phi, A=a, grad=grad, div=div, curl=curl, G_error=g * phi - grad,
                D_clean_error=d * a - div, D_LS_error=d_ls * a - div, C_error=c * a - curl,
                C_G_phi=c * g * phi, C_analytic_grad=c * grad)


def diagnostic(c, ma):
    """Independent affine/extension control with overlapping real-owner dependencies."""
    # S_ext maps n real samples to n real plus one extrapolation on each component.
    n = c.cols
    extension = mp.zeros(n + 3, n)
    read = mp.zeros(n, n + 3)
    for i in range(n):
        extension[i, i] = read[i, i] = 1
    for k in range(3):
        extension[n+k, k] = 2
        extension[n+k, 3+k] = -1
        read[k, k] = mp.mpf(1) / 2
        read[k, n+k] = mp.mpf(1) / 4
        read[k, 3+k] = mp.mpf(1) / 4
    ext_c = c * read
    coalesced = ext_c * extension
    check(coalesced, c, 'coalesced extension')
    check(extension.T * ext_c.T, c.T, 'extension transpose')
    diagonal = projection(coalesced, ma, mp.zeros(n, 1))['diagonal']
    return dict(E=extension, C_ext=ext_c, transpose=extension.T * ext_c.T, diagonal=diagonal)


def global_case(case):
    name = case['mesh']
    cells = sorted(MESHES[name]['cells'], key=lambda x: x['id'])
    n = len(cells)
    volumes = [real(F(cell['volume'])) for cell in cells]
    ms = mp.diag(volumes)
    ma = mp.diag([x for x in volumes for _ in range(3)])
    ka, c, d_ls = assemble(name, cells, 'A', ma)
    kp, g, _ = assemble(name, cells, 'phi', ma)
    d = -mp.diag([1 / v for v in volumes]) * g.T * ma
    check(ms * d + g.T * ma, mp.zeros(n, 3*n), 'negative volume adjoint')
    variable = case['damping'] == 'variable'
    ch = [1 + (mp.mpf(i % 4) / 8 if variable else 0) for i in range(n)]
    damping = [mp.mpf((i % 3) + 1) / 20 if variable else mp.mpf(0) for i in range(n)]
    kc = (mp.diag([mp.sqrt(v) for v in volumes for _ in range(3)]) * g
          * mp.diag([speed / mp.sqrt(v) for speed, v in zip(ch, volumes)]))
    a, phi, test = probe(3*n, 7), probe(n, 11), probe(3*n, 13)
    adot = g * phi
    pdot = mp.diag([s*s for s in ch]) * d * a - mp.diag(damping) * phi
    energy_weight = mp.diag([v / s**2 for v, s in zip(volumes, ch)])
    ea, ep = dot(a, ma * adot), dot(phi, energy_weight * pdot)
    predicted = -dot(phi, energy_weight * mp.diag(damping) * phi)
    scale = abs(ea) + abs(ep) + abs(predicted)
    require(scale > 0 and abs(ea + ep - predicted) / scale <= mp.mpf('1e-45'), 'B9')
    proj = projection(c, ma, c.T * ma * test)
    require(proj['verdict'] == 'admissible', 'O4 near-column failure')
    lift_h = ka['lift_t'] * ma * ka['lift']
    ka['lift_diagonal'] = [lift_h[i, i] for i in range(3*n)]
    spectra = {key: spectrum(op) for key, op in (('C', c), ('G', g), ('Kc', kc))}
    if name == 'unit8':
        require([spectra[x]['near_count'] for x in ('C', 'G', 'Kc')] == [8, 0, 0],
                'unit8 Walsh rank check')
    return dict(verdict='map', ids=[x['id'] for x in cells], Ms=ms, Ma=ma, K_A=ka, K_phi=kp,
                C=c, Ct=c.T, G=g, Gt=g.T, CG=c * g, D_clean=d, D_LS=d_ls, Kc=kc,
                projection=proj, spectra=spectra, sample=sample(cells, c, g, d, d_ls),
                extension=diagnostic(c, ma), C_pair=adjoint_check(c, a, test),
                G_pair=adjoint_check(g, phi, test),
                B9=dict(ch=ch, kappa=damping, a=a, phi=phi, adot=adot, phidot=pdot,
                        derivative=ea + ep, predicted=predicted, scale=scale))
