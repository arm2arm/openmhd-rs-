"""B-ADJOINT reduction. Compute all derived observables from submitted operators."""

from fractions import Fraction

import mpmath as mp

from algebra import AXES, evaluate, spectrum
from common import (ADJOINT, LIMITS, exact, exact_matrix, fraction, mat, matrix_shape,
                    number, require, vector)
from owners import BASIS, MESHES


def column_norms(c, mass):
    return [mp.fsum(mass[i, i] * c[i, j]**2 for i in range(c.rows)) for j in range(c.cols)]


def diagonal(review, label, actual, expected):
    require(len(actual) == len(expected), label + '.size')
    for j, (v, target) in enumerate(zip(actual, expected)):
        name = f'{label}.{j}'
        if target == 0:
            require(v == 0, name + '.zero')
        else:
            review.gate(name, v - target, target, ADJOINT)


def projection_literals(data, ref, columns, prescribed=None):
    """Identify fixed columns and check their literal data before any mpf conversion."""
    n = len(ref['diagonal'])
    matrix_shape(columns, n, n, 'projection.C.shape')
    fixed = [j for j in range(n) if all(fraction(row[j]) == 0 for row in columns)]
    exact(fixed, ref['fixed'], 'projection.fixed-columns')
    h, d, b = data['H'], data['diagonal'], data['rhs']
    matrix_shape(h, n, n, 'projection.H.shape')
    matrix_shape(b, n, 1, 'projection.rhs.shape')
    require(type(d) is list and len(d) == n, 'projection.diagonal.shape')
    for j in fixed:
        require(fraction(h[j][j]) == 0, f'projection.H-to-norm.{j}.zero')
        require(fraction(d[j]) == 0, f'projection.D-to-norm.{j}.zero')
        require(all(fraction(h[i][j]) == fraction(h[j][i]) == 0 for i in range(n)),
                'projection.fixed-H')
        literal = fraction(prescribed[j]) if prescribed is not None else 0
        require(fraction(b[j][0]) == literal, 'projection.fixed-rhs')
    return fixed


def projection(review, data, ref, c, mass, rhs, fixed):
    exact(data['screening'], LIMITS['screening'], 'projection.screening')
    h, d, b = mat(data['H']), list(vector(data['diagonal'])), mat(data['rhs'])
    full = c.T * mass * c
    review.array('projection.H', h, mat(ref['H']), ADJOINT)
    review.array('projection.coalesced-H', h, full, ADJOINT)
    review.array('projection.rhs', b, mat(ref['rhs']), ADJOINT)
    review.array('projection.coalesced-rhs', b, rhs, ADJOINT)
    expected = list(vector(ref['diagonal']))
    direct = column_norms(c, mass)
    hd = [h[j, j] for j in range(c.cols)]
    diagonal(review, 'projection.H-to-norm', hd, direct)
    diagonal(review, 'projection.D-to-norm', d, direct)
    diagonal(review, 'projection.H-to-D', hd, d)
    diagonal(review, 'projection.H-to-reference', hd, expected)
    diagonal(review, 'projection.D-to-reference', d, expected)
    diagonal(review, 'projection.norm-to-reference', direct, expected)
    # Retain the original absolute block gate in addition to the per-column checks.
    review.array('projection.diagonal', mp.matrix(d), mp.matrix(expected), ADJOINT)
    bad_rhs = any(fraction(data['rhs'][j][0]) != 0 for j in fixed)
    for label, entries in (('norm', direct), ('H', hd), ('D', d)):
        threshold = number(LIMITS['min_active_diagonal_ratio']) * max(entries)
        active, near = [], []
        for j, value in enumerate(entries):
            if j not in fixed:
                require(mp.isfinite(value) and value > 0, 'projection.positive.' + label)
                (near if value < threshold else active).append(j)
        verdict = ('zero-column-rhs' if bad_rhs else
                   'UnresolvedProjectionObservable' if near else 'admissible')
        for key, v in (('fixed', fixed), ('near', near), ('active', active), ('verdict', verdict)):
            exact(data[key], v, 'projection.' + label + '.' + key)
            exact(v, ref[key], 'projection.reference.' + key)
    review.record('projection', dict(column_norm_squared=direct, H_diagonal=hd, D=d,
                                     active=active, near=near, fixed=fixed, verdict=verdict))


def projection_control(review, data, ref, rec):
    # Coalesce repeated entries exactly before taking squares. All literals are dyadic.
    rows = [[Fraction(0)] * 3 for _ in range(3)]
    for i, j, x in rec['entries']:
        rows[i][j] += Fraction(x)
    literal = [[str(x) for x in row] for row in rows]
    fixed = projection_literals(data, ref, literal, rec['rhs'])
    projection(review, data, ref, mat(literal), mp.eye(3), vector(rec['rhs']), fixed)


def coefficients(review, cells, field, data, ref, op, ma, d_ls):
    name = 'K_' + field
    record, target = data[name], ref[name]
    exact(record['offsets'], target['offsets'], name + '.offsets')
    review.fields(record, target, ['K', 'Kt', 'lift', 'lift_t', 'lift_offset'], name + '.')
    k, lift = mat(record['K']), mat(record['lift'])
    review.array(name + '.transpose', mat(record['Kt']), k.T)
    review.array(name + '.lift-transpose', mat(record['lift_t']), lift.T)
    if field == 'A':
        values = list(vector(record['lift_diagonal']))
        diagonal(review, name + '.lift-D', values, column_norms(lift, ma))
        diagonal(review, name + '.lift-ref', values, list(vector(target['lift_diagonal'])))
        review.array(name + '.lift_diagonal', mp.matrix(values), vector(target['lift_diagonal']))
    curl = field == 'A'
    for i, cell in enumerate(cells):
        start, end = record['offsets'][i:i+2]
        degree = '3' if not curl and len(cell['planes']) == 3 else '2'
        e = evaluate(BASIS[degree], AXES if curl else ['phi'], [0] * 3, Fraction(cell['h']))
        block = k[start:end, :]
        action = e['curl' if curl else 'grad'] * block
        review.array(f'{name}.field.{i}', op[3*i:3*i+3, :], action)
        if curl:
            review.array(f'{name}.div.{i}', d_ls[i:i+1, :], e['div'] * block)


def extension(review, data, ref, c, ma):
    measured, target = data['extension'], ref['extension']
    review.fields(measured, target, ['transpose'], 'extension.')
    # C_ext reads q0/2+q1/4+q_ext/4 in each first-cell channel.
    n = c.cols
    read = mp.zeros(n, n+3)
    read[:, :n] = mp.eye(n)
    for i in range(3):
        read[i, i] = mp.mpf('0.5')
        read[i, i+3] = read[i, i+n] = mp.mpf('0.25')
    ext = c * read
    e = mat(target['E'])
    coalesced = ext * e
    review.array('extension.coalesced', coalesced, c)
    review.array('extension.reverse', mat(measured['transpose']), e.T * ext.T)
    actual = list(vector(measured['diagonal']))
    diagonal(review, 'extension.D', actual, column_norms(coalesced, ma))
    diagonal(review, 'extension.ref', actual, list(vector(target['diagonal'])))
    review.array('extension.diagonal', mp.matrix(actual), vector(target['diagonal']))


def pairing(review, name, op, transpose, p):
    x, y = mat(p['x']), mat(p['y'])
    forward, reverse = op * x, transpose * y
    lhs, rhs = mp.fdot(forward, y), mp.fdot(x, reverse)
    scale = mp.norm(forward) * mp.norm(y) + mp.norm(x) * mp.norm(reverse)
    review.gate(name + '.pair', lhs - rhs, scale, ADJOINT)
    review.gate(name + '.pair-frozen', lhs - rhs, number(p['scale']), ADJOINT)
    review.record(name + '_pair', dict(lhs=lhs, rhs=rhs, scale=scale))


def cleaning(review, data, ref, g, d, ms, ma):
    b = ref['B9']
    a, phi = mat(b['a']), mat(b['phi'])
    ch, damping = vector(b['ch']), mp.diag(list(vector(b['kappa'])))
    left = mp.diag([mp.sqrt(ma[i, i]) for i in range(ma.rows)])
    right = mp.diag([ch[i] / mp.sqrt(ms[i, i]) for i in range(ms.rows)])
    kc = left * g * right
    review.array('Kc.derived', mat(data['Kc']), kc, ADJOINT)
    speed2 = mp.diag([v*v for v in ch])
    energy = ms * mp.diag([1 / (v*v) for v in ch])
    adot, pdot = g * phi, speed2 * d * a - damping * phi
    ra, rp = mat(data['B9']['adot']), mat(data['B9']['phidot'])
    review.array('B9.adot-derived', ra, adot, ADJOINT)
    review.array('B9.phidot-derived', rp, pdot, ADJOINT)
    review.fields(data['B9'], b, ['adot', 'phidot'], 'B9.', ADJOINT)
    predicted = -mp.fdot(phi, energy * damping * phi)
    for label, va, vp in (('submitted', ra, rp), ('derived', adot, pdot)):
        ea, ep = mp.fdot(a, ma * va), mp.fdot(phi, energy * vp)
        scale = abs(ea) + abs(ep) + abs(predicted)
        review.gate('B9.' + label, ea + ep - predicted, scale, ADJOINT)
        review.gate('B9.' + label + '.frozen', ea + ep - number(b['predicted']),
                    number(b['scale']), ADJOINT)
        review.record('B9.' + label, dict(A_term=ea, phi_term=ep, derivative=ea + ep,
                                          predicted=predicted, scale=scale, adot=va, phidot=vp))


def diagnostics(review, ref, c, g, kc, d, d_ls):
    s = ref['sample']
    phi, a, grad, div, curl = (mat(s[key]) for key in ('phi', 'A', 'grad', 'div', 'curl'))
    review.record('sample', dict(G_error=g * phi - grad, D_clean_error=d * a - div,
                                 D_LS_error=d_ls * a - div, C_error=c * a - curl,
                                 C_G_phi=c * (g * phi), C_analytic_grad=c * grad))
    counts = {}
    for key, op in (('C', c), ('G', g), ('Kc', kc)):
        target = ref['spectra'][key]
        counts[key] = dict(measured=spectrum(op), reference_near_count=target['near_count'])
    review.record('spectra', counts)
    for key, entry in counts.items():
        review.array('spectrum.' + key, entry['measured']['singular'],
                     mat(ref['spectra'][key]['singular']), ADJOINT)


def adjoint(review, case, data, ref):
    cells = sorted(MESHES[case['mesh']]['cells'], key=lambda x: x['id'])
    exact(data['ids'], ref['ids'], 'owner-order')
    volumes_exact = [fraction(cell['volume']) for cell in cells]
    n = len(cells)
    for name, copies in (('Ms', 1), ('Ma', 3)):
        exact_matrix(data[name], n * copies, n * copies,
                     lambda i, j: volumes_exact[i // copies] if i == j else 0, 'mass.literal')
    fixed = projection_literals(data['projection'], ref['projection'], data['C'])
    volumes = [number(cell['volume']) for cell in cells]
    ms, ma = mat(data['Ms']), mat(data['Ma'])
    c, g, d, d_ls = (mat(data[key]) for key in ('C', 'G', 'D_clean', 'D_LS'))
    review.array('CG.derived', mat(data['CG']), c * g, ADJOINT)
    review.record('CG', c * g)
    review.array('D.weighted', ms * d, -g.T * ma, ADJOINT)
    review.array('D.derived', d, -mp.diag([1 / v for v in volumes]) * g.T * ma, ADJOINT)
    cleaning(review, data, ref, g, d, ms, ma)
    review.fields(data, ref, ['Ms', 'Ma', 'C', 'Ct', 'G', 'Gt', 'D_clean', 'D_LS', 'Kc', 'CG'],
                  limit=ADJOINT)
    for field, op in (('A', c), ('phi', g)):
        coefficients(review, cells, field, data, ref, op, ma, d_ls)
    extension(review, data, ref, c, ma)
    rhs = c.T * ma * mat(ref['C_pair']['y'])
    projection(review, data['projection'], ref['projection'], c, ma, rhs, fixed)
    for name, op in (('C', c), ('G', g)):
        transpose = mat(data[name + 't'])
        review.array(name + '.transpose', transpose, op.T, ADJOINT)
        pairing(review, name, op, transpose, ref[name + '_pair'])
    diagnostics(review, ref, c, g, mat(data['Kc']), d, d_ls)
