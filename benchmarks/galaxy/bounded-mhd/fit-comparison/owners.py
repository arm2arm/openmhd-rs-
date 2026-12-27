"""B-FIT reduction using the pinned chart, observations and admissible bases."""

from fractions import Fraction

import mpmath as mp

from algebra import AXES, evaluate, load
from common import LIMITS, TRACE, exact, exact_matrix, fraction, mat, matrix_shape, require, vector
import enclosures

BASIS = load('basis.json')
MESHES = load('meshes.json')


def zero_map(data, key, height, width, label):
    require(key in data, label + '.missing')
    matrix_shape(data[key], height, width, label + '.shape')
    require(all(fraction(x) == 0 for row in data[key] for x in row), label + '.nonzero')


def chart(entry, expected, label):
    values = entry.get('d')
    require(type(values) is list and len(values) == 3, label + '.shape')
    require(list(map(fraction, values)) == expected, label)


def trace(review, label, maps, walls, field):
    for wall in walls:
        axis = AXES.index(wall[0])
        key = label + '.' + wall
        if field == 'phi':
            review.zero(key + '.phi', maps['value'])
        else:
            for i in range(3):
                if i != axis:
                    review.zero(key + '.A' + AXES[i], maps['value'][i, :])
            review.zero(key + '.Bn', maps['curl'][axis, :])
            review.zero(key + '.div', maps['div'])


def evaluations(review, case, data, ref, peer, k, limit):
    field = case['field']
    cells = MESHES[case['mesh']]['cells']
    cell = next(x for x in cells if x['id'] == case['target'])
    h = Fraction(cell['h'])
    powers = BASIS[str(case['degree'])]
    components = AXES if field == 'A' else ['phi']
    faces = {wall: face for wall, _, face in cell['planes']}
    q = mat(ref['basis_samples'])
    review.array('basis.coefficients', k * q, mat(ref['constraints']['shifted']), limit)
    if ref['raw_L']:
        review.zero('trace.raw_L', mat(ref['raw_L']) * k)
    exact(sorted(data['evaluations']), sorted(ref['evaluations']), 'sites')
    for site, expected in ref['evaluations'].items():
        walls = [] if site == 'cell' else site.split('/')
        d = [Fraction(0)] * 3
        for wall in walls:
            axis = AXES.index(wall[0])
            d[axis] = (Fraction(faces[wall][axis]) - Fraction(cell['centre'][axis])) / h
        entry = data['evaluations'][site]
        chart(expected, d, site + '.reference-chart')
        chart(entry, d, site + '.chart')
        if peer is not None:
            chart(peer['evaluations'][site], d, site + '.peer-chart')
        ops = evaluate(powers, components, d, h)
        exact(sorted(entry['maps']), sorted(ops), site + '.maps')
        submitted = {key: mat(entry['maps'][key]) for key in ops}
        derived = {key: op * k for key, op in ops.items()}
        for name, maps in (('submitted', submitted), ('derived', derived)):
            trace(review, site + '.' + name, maps, walls, field)
            trace(review, site + '.' + name + '.basis',
                  {key: a * q for key, a in maps.items()}, walls, field)
        tolerance = TRACE if walls else limit
        for kind, a in submitted.items():
            label = site + '.' + kind
            b = mat(expected['maps'][kind])
            target = mat(expected['basis'][kind])
            review.array(label + '.same-K', a, derived[kind], tolerance)
            review.array(label, a, b, tolerance)
            review.array(label + '.basis', a * q, target, tolerance)
            review.array(label + '.derived', derived[kind], b, tolerance)
            review.array(label + '.derived-basis', derived[kind] * q, target, tolerance)
            if peer is not None:
                other = peer['evaluations'][site]
                review.array(label + '.parity', a, mat(other['maps'][kind]))
        if not walls:
            cell_op = ops['curl' if field == 'A' else 'grad']
    return cell_op


def expansion(review, data, ref, k, e, limit):
    exact_matrix(data['S'], len(ref['S']), len(ref['S'][0]),
                 lambda i, j: fraction(ref['S'][i][j]), 'real-owner gather')
    review.fields(data, ref, ['S', 'operator', 'operator_t', 'affine_offset'], limit=limit)
    s = mat(data['S'])
    op = mat(data['operator'])
    review.array('operator.same-K', op, e * k * s, limit)
    review.array('operator.transpose', mat(data['operator_t']), op.T)
    baseline = data['baseline']
    b = ref['baseline']
    review.fields(baseline, b, ['KJ', 'centred', 'restored', 'owner_K', 'owner_Kt'], 'baseline.')
    j, central = mat(b['J']), mat(b['central'])
    kj, centred, restored = (mat(baseline[key]) for key in ('KJ', 'centred', 'restored'))
    review.array('baseline.constant', kj, k * j)
    review.array('baseline.subtract', centred, k - k * j * central)
    review.array('baseline.restore', restored, centred + kj * central)
    review.array('baseline.parity', restored, k)
    review.array('baseline.gather', mat(baseline['owner_K']), k * s)
    review.array('baseline.transpose', mat(baseline['owner_Kt']), (k * s).T)
    lift, target = data['diagnostic_lift'], ref['diagnostic_lift']
    review.fields(lift, target, ['K', 'Kt', 'offset', 'field', 'field_offset'], 'lift.')
    response = mp.eye(k.rows) - k * mat(ref['attempts'][-1]['M'])
    lifted = (k + response * mat(target['T'])) * s
    offset = response * mat(target['g0'])
    for key, v in (('K', lifted), ('Kt', lifted.T), ('offset', offset),
                   ('field', e * lifted), ('field_offset', e * offset)):
        review.array('lift.same-K.' + key, mat(lift[key]), v)


def fit(review, case, data, ref, peer, fixture=False):
    if ref['verdict'] != 'map':
        require(data.keys() <= ref.keys(), 'rejection.unexpected-output')
    if 'reason' in ref:
        exact(data['reason'], ref['reason'], 'support.rejection')
        return
    if 'constraints' in ref:
        for key in ('literal', 'raw_hash', 'target'):
            exact(data[key], ref[key], key)
        for key in ('identities', 'retained', 'dependencies', 'dimension'):
            exact(data['constraints'][key], ref['constraints'][key], 'constraints.' + key)
    exact(len(data['attempts']), len(ref['attempts']), 'attempt-count')
    condition = None
    for i, (trial, r) in enumerate(zip(data['attempts'], ref['attempts'])):
        name = f'attempt.{i}'
        for key in ('rings', 'radius', 'ids', 'rank', 'reason', 'M', 'W_squared', 'audit'):
            exact(key in trial, key in r, name + '.presence.' + key)
            if key in r and key not in ('M', 'W_squared', 'audit'):
                exact(trial[key], r[key], name + '.' + key)
        if 'M' in r:
            review.fields(trial, r, ['M'], name + '.')
            review.array(name + '.W_squared', vector(trial['W_squared']), vector(r['W_squared']))
        if 'audit' in r:
            condition = enclosures.trial(review, trial['audit'], r['audit'], ref, r, name, fixture)
    if 'diagnostic_zero_K' in ref:
        exact(data['verdict'], 'BoundaryResolutionUnresolved', 'zero-space.rejection')
        expected = ref['diagnostic_zero_K']
        zero_map(data, 'diagnostic_zero_K', len(expected), len(expected[0]), 'zero-space')
    if ref['verdict'] != 'map':
        return
    require(condition is not None, 'map.without-accepted-audit')
    limit = max(mp.mpf(LIMITS['algebra_floor']),
                LIMITS['algebra_eps_multiplier'] * mp.mpf(2)**-52 * condition)
    review.fields(data, ref, ['K', 'Kt', 'W'], limit=limit)
    k = mat(data['K'])
    review.array('K.transpose', mat(data['Kt']), k.T)
    if 'evaluations' in ref or 'affine_offset' in data:
        # Homogeneous O3 has no physical lift. Establish this before checking E K
        # alone, independently of the nonzero diagnostic lift and algebra tolerance.
        zero_map(data, 'affine_offset', k.rows, 1, 'affine')
        if peer is not None:
            zero_map(peer, 'affine_offset', k.rows, 1, 'peer-affine')
    if 'evaluations' in ref:
        e = evaluations(review, case, data, ref, peer, k, limit)
        expansion(review, data, ref, k, e, limit)
    if peer is not None:
        review.fields(data, peer, ['K', 'Kt', 'W', 'operator', 'operator_t', 'affine_offset'],
                      'order.')
