"""O1--O3 reference maps, including every admissible polynomial (REANA only)."""

from fractions import Fraction as F
import hashlib
import json
from itertools import combinations
from math import prod

import mpmath as mp

from algebra import (AXES, block, check, eliminate, evaluate, load, matrix, real,
                     require, solve, svd_solve, term, unpack)
import audit

BASIS = load('basis.json')
MESHES = load('meshes.json')
LITERALS = load('constraints.json')
DESIGN = load('design.json')
FREEZE = load('freeze.json')
REJECT = 'BoundaryResolutionUnresolved'


def digest(rows):
    return hashlib.sha256(json.dumps(rows, separators=(',', ':'), sort_keys=True).encode()).hexdigest()


def distance2(d):
    return sum(x * x for x in d)


def displacements(x, centre, h):
    return [(F(a) - F(b)) / h for a, b in zip(x, centre)]


def reach(graph, start, rings):
    visited = {start}
    for _ in range(rings):
        visited = visited.union(*(graph[j] for j in visited))
    return visited


def patch_key(planes, field, degree):
    return field + str(degree) + ':' + ','.join(key + '=' + o for key, o, _ in planes)


def observations(points, components, powers):
    rows = [[term(p, x) for p in powers] for x in points]
    w2 = [1 / (1 + distance2(x)) for x in points]
    return block(rows, len(components)), w2 * len(components)


def prepare(graph, target, points, field, powers, raw, info, do_audit):
    attempts = []
    copies = 3 if field == 'A' else 1
    d = info['dimension']
    for rings, radius in FREEZE['support']:
        ids = sorted(j for j in reach(graph, target, rings) if distance2(points[j]) <= radius**2)
        trial = dict(rings=rings, radius=radius, ids=ids)
        attempts.append(trial)
        if len(ids) > FREEZE['capacity']:
            trial['reason'] = 'capacity'
            return dict(verdict='BoundaryStencilCapacity', attempts=attempts)
        m, w2 = observations([points[j] for j in ids], range(copies), powers)
        trial.update(M=m, W_squared=w2)
        if d == 0:
            trial['reason'] = 'zero-space'
            break
        if len(m) < d + FREEZE['surplus'][field]:
            trial['reason'] = 'surplus'
            continue
        reduced = [[sum(x * a for x, a in zip(row, col)) for col in zip(*info['null'])]
                   for row in m]
        trial['rank'] = len(eliminate(reduced, d)[0])
        if trial['rank'] < d:
            trial['reason'] = 'rank'
            continue
        if do_audit:
            report = audit.decision(raw, info['retained'], m, w2)
            trial['audit'] = report
            if report['verdict'] != 'admissible':
                trial['reason'] = 'condition'
                if report['constraint'] and report['constraint']['verdict'] != 'admissible':
                    break
                continue
        k, w, sigma = solve(m, w2, info)
        return dict(verdict='map', attempts=attempts, K=k, Kt=k.T, W=w,
                    singular_unscaled_exact_basis=sigma)
    return dict(verdict=REJECT, attempts=attempts)


def gather(ids, all_ids, components):
    # Rows of S are (component, CellId), columns are (CellId, component).
    out = mp.zeros(len(ids) * components, len(all_ids) * components)
    for k in range(components):
        for j, owner in enumerate(ids):
            out[k * len(ids) + j, all_ids.index(owner) * components + k] = 1
    return out


def restore(k, s, ids, target, components):
    j = mp.zeros(k.cols, components)
    b = mp.zeros(components, k.cols)
    for c in range(components):
        for i in range(len(ids)):
            j[c * len(ids) + i, c] = 1
        b[c, c * len(ids) + ids.index(target)] = 1
    constant = k * j
    centred = k * (mp.eye(k.cols) - j * b)
    restored = centred + constant * b
    check(restored, k, 'real-owner baseline restoration')
    return dict(J=j, central=b, KJ=constant, centred=centred, restored=restored,
                owner_K=k * s, owner_Kt=s.T * k.T)


def owner(case, do_audit=True):
    mesh, field, degree = case['mesh'], case['field'], case['degree']
    cells = MESHES[mesh]['cells'][:]
    target = case['target']
    reverse = case.get('order') == 'reverse'
    if reverse:
        cells.reverse()
    cell = next(x for x in cells if x['id'] == target)
    centre, h = cell['centre'], F(cell['h'])
    require(h**3 == F(cell['volume']) == prod(F(b)-F(a) for a, b in cell['bounds']), 'volume')
    require(sum((F(b)-F(a))**2 for a, b in cell['bounds']) <= (8*h)**2, 'diameter')
    input_planes = cell['planes'][::-1] if reverse else cell['planes']
    planes = sorted(input_planes, key=lambda x: (x[0][0], x[0][1:] == 'hi'))
    key = patch_key(planes, field, degree)
    require(key == case.get('literal', key), 'patch order drift')
    powers = BASIS[str(degree)]
    components = AXES if field == 'A' else ['phi']
    raw, info = unpack(LITERALS[key], powers, components, planes)
    points = {x['id']: displacements(x['centre'], centre, h) for x in cells}
    graph = {x['id']: x['neighbours'][::-1] if reverse else x['neighbours'] for x in cells}
    result = prepare(graph, target, points, field, powers, raw, info, do_audit)
    result.update(target=target, literal=key, raw_L=raw, constraints=info,
                  raw_hash=digest([row[:4] for row in LITERALS[key]['raw']]))
    rows = DESIGN[mesh + ':' + target]
    factors = DESIGN['factors']
    first = result['attempts'][0]
    require(first['ids'] == [row[0] for row in rows], 'independent Cartesian support')
    expected_m = [[prod(F(factors[x][int(e)]) for x, e in zip(d, p)) for p in powers]
                  for _, d, _ in rows]
    require(first['M'] == block(expected_m, len(components)), 'literal O1 design')
    require(first['W_squared'] == [F(t) for _, _, t in rows] * len(components), 'literal O1 weights')
    if result['verdict'] != 'map':
        if not info['dimension']:
            result['diagnostic_zero_K'] = mp.zeros(len(powers)*len(components), len(first['M']))
        return result
    trial = result['attempts'][-1]
    ids = trial['ids']
    s = gather(ids, sorted(graph), len(components))
    k = result['K']
    m = matrix(trial['M'])
    b = matrix(info['shifted'])
    q_basis = m * b
    result.update(S=s, basis_samples=q_basis, baseline=restore(k, s, ids, target, len(components)))
    # Physical c_g=0. Keep the full linear response to a prescribed lift for the
    # diagnostic controls. No data-dependent lift is silently held constant.
    result['lift_response'] = mp.eye(k.rows) - k * m
    result['affine_offset'] = mp.zeros(k.rows, 1)
    # Separate diagnostic inhomogeneous data. In each component, prescribe an
    # intercept equal to (component+1)/8 plus a quarter of its central observation.
    t, g0 = mp.zeros(k.rows, k.cols), mp.zeros(k.rows, 1)
    for channel in range(len(components)):
        r = channel * len(powers)
        t[r, channel * len(ids) + ids.index(target)] = mp.mpf(1) / 4
        g0[r] = mp.mpf(channel + 1) / 8
    lifted = (k + result['lift_response'] * t) * s
    offset = result['lift_response'] * g0
    check(lifted, k * (s - m * t * s) + t * s, 'lift data dependencies')
    e = evaluate(powers, components, [F(0)]*3, h)['curl' if field == 'A' else 'grad']
    result['diagnostic_lift'] = dict(T=t, g0=g0, K=lifted, Kt=lifted.T,
                                     offset=offset, field=e * lifted, field_offset=e * offset)
    if raw:
        check(matrix(raw) * k, mp.zeros(len(raw), k.cols), 'polynomial wall coefficients')
    sites = [('cell', [F(0)]*3, [])]
    for count in range(1, len(planes) + 1):
        for subset in combinations(planes, count):
            x = list(centre)
            labels = []
            for wall, offset, face in subset:
                a = AXES.index(wall[0])
                require(displacements(face, centre, h)[a] == F(offset), 'wall chart mismatch')
                x[a] = face[a]
                labels.append(wall)
            sites.append(('/'.join(labels), displacements(x, centre, h), labels))
    values = {}
    for location, d, walls in sites:
        evals = evaluate(powers, components, d, h)
        maps = {name: v * k for name, v in evals.items()}
        basis_values = {name: v * b for name, v in evals.items()}
        for name, v in maps.items():
            check(v * q_basis, basis_values[name], 'basis ' + name)
        for wall in walls:
            a = AXES.index(wall[0])
            if field == 'A':
                for i in range(3):
                    if i != a:
                        check(maps['value'][i, :], mp.zeros(1, k.cols), 'A_t trace')
                check(maps['curl'][a, :], mp.zeros(1, k.cols), 'raw Bn')
                check(maps['div'], mp.zeros(1, k.cols), 'divA trace')
            else:
                check(maps['value'], mp.zeros(1, k.cols), 'phi trace')
        values[location] = dict(d=d, maps=maps, basis=basis_values)
    result['evaluations'] = values
    result['operator'] = values['cell']['maps']['curl' if field == 'A' else 'grad'] * s
    result['operator_t'] = result['operator'].T
    return result


def support(case):
    rec = load('support.json')[case['input']]
    if 'planes' in rec:
        axes = [w[0] for w in rec['planes']]
        require(len(set(axes)) < len(axes), 'expected opposite walls')
        return dict(verdict=REJECT, reason='opposite')
    if F(rec.get('diameter', 2)) > 8:
        return dict(verdict=REJECT, reason='diameter')
    points = {i: list(map(F, d)) for i, d in enumerate(rec['points'])}
    graph = {i: [] for i in points}
    for i, j in rec['edges']:
        graph[i].append(j)
        graph[j].append(i)
    field = case['field']
    raw, info = unpack(LITERALS[field + '2:'], BASIS['2'], AXES if field == 'A' else ['phi'], [])
    out = prepare(graph, 0, points, field, BASIS['2'], raw, info, True)
    last = out['attempts'][-1]
    if rec['expect'] == 'map':
        require(last['ids'] == rec['ids'] and last['rings'] == rec['last_ring'], 'O1 inclusion')
    else:
        require(last['reason'] == rec['reason'], 'wrong support rejection')
    return out


def control(case):
    rec = load('controls.json')[case['input']]
    kind = rec['type']
    if kind == 'decision':
        return dict(verdict=audit.classify(rec['rho'], rec['kappa'], rec.get('divisor', [1, 1])))
    if kind == 'projection':
        from adjoint import projection
        c = mp.zeros(3, 3)
        for i, j, v in rec['entries']:
            c[i, j] += real(F(v))
        result = projection(c, mp.eye(3), matrix([[F(x)] for x in rec['rhs']]))
        for name in ('fixed', 'active'):
            if name in rec:
                require(result[name] == rec[name], 'column classification')
        return result
    rows = [list(map(F, r)) for r in rec['rows']]
    if kind == 'L':
        keep, deps, z = eliminate(rows, len(rows[0]))
        require((keep, deps) == (rec['retained'], rec['dependencies']), 'exact dependency')
        a, _ = audit.constraint(rows, keep)
        return dict(verdict=a['verdict'], audit=a, retained=keep, dependencies=deps, null=z)
    require(kind == 'reduced', 'unknown control')
    a = audit.reduced([[audit.Bound(x) for x in col] for col in zip(*rows)])
    result = dict(verdict=a['verdict'], audit=a)
    if 'inverse' in rec:
        for name in ('scales', 'pivots', 'beta_signs'):
            require(a[name] == rec[name], name + ' mismatch')
        if 'kappa_F' in rec:
            lo, hi = map(audit.D, a['kappa_F'])
            require(lo <= rec['kappa_F'] <= hi, 'identity kappa_F')
        pinv, sigma = svd_solve(matrix(rows))
        check(pinv, matrix([list(map(F, r)) for r in rec['inverse']]), 'unscaled inverse')
        result.update(inverse=pinv, singular=sigma)
    return result
