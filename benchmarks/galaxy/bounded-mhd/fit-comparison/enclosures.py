"""Verify O2a/b interval witnesses for a fixed decision branch, never solve for K."""

from decimal import Decimal
from fractions import Fraction
import math

import audit as q
from common import exact, fraction, number, require, vector

D = Decimal


def bounds(pair, name):
    require(type(pair) is list and len(pair) == 2 and all(type(x) is str for x in pair),
            name + '.pair')
    lo, hi = map(D, pair)
    require(lo.is_finite() and hi.is_finite() and lo <= hi, name + '.finite')
    return lo, hi


def encloses(pair, target, name):
    lo, hi = bounds(pair, name)
    a, b = bounds(target, name)
    require(lo <= a <= b <= hi, name + '.enclosure')
    return lo, hi


def binary(x):
    f = float(fraction(x))
    require(math.isfinite(f) and (f != 0 or fraction(x) == 0), 'unrepresentable binary64')
    return f


class Proof:
    """Propagate the submitted endpoints, including their full width, at every cut."""

    def __init__(self, data, name, fixture):
        self.name = name + '.proof.'
        self.fixture = fixture
        if fixture:
            data['proof'] = {}
        require(type(data.get('proof')) is dict, name + '.proof')
        self.rows = data['proof']
        self.seen = set()

    def point(self, key, x, *, positive=False, observed=None):
        label = self.name + key
        require(key not in self.seen, label + '.duplicate')
        self.seen.add(key)
        if self.fixture:
            self.rows[key] = [str(x.lo), str(x.hi)]
        require(key in self.rows, label + '.missing')
        lo, hi = bounds(self.rows[key], label)
        require(lo <= x.lo <= x.hi <= hi, label + '.enclosure')
        if positive:
            require(lo > 0 and x.f > 0, label + '.positive')
        if observed is not None:
            v = binary(observed)
            require(v == x.f or lo <= D.from_float(v) <= hi, label + '.observed')
        return q.Bound(x.f, lo, hi)

    def finish(self):
        require(self.rows.keys() == self.seen, self.name + 'inventory')


def check_decision(data, ref, name):
    exact(data['verdict'], ref['verdict'], name + '.verdict')
    if 'rho' not in ref:
        return
    require(len(data['rho']) == len(ref['rho']), name + '.rho.count')
    verdicts = []
    encloses(data['kappa_F'], ref['kappa_F'], name + '.kappa_F')
    for i, (pair, target) in enumerate(zip(data['rho'], ref['rho'])):
        encloses(pair, target, f'{name}.rho.{i}')
        verdicts.append(q.classify(pair, data['kappa_F']))
    decision = next((x for x in (q.UNKNOWN, 'rank-ratio', 'condition') if x in verdicts),
                    'admissible')
    exact(decision, data['verdict'], name + '.precedence')
    exact(decision, ref['verdict'], name + '.decision')


def metrics(r, proof=None):
    """Solve in the specified order. Every inverse and norm cut feeds later bounds."""
    def cut(key, x):
        return proof.point(key, x) if proof else x

    n = len(r)
    inv = [[q.ZERO] * n for _ in range(n)]
    for j in range(n):
        for i in reversed(range(n)):
            total = sum((r[i][k] * inv[k][j] for k in range(i + 1, n)), q.ZERO)
            val = ((q.ONE if i == j else q.ZERO) - total) / r[i][i]
            inv[i][j] = cut(f'inv.{i}.{j}', val)

    def norm(a):
        return q.norm(a[i][j] for j in range(n) for i in range(n))

    kappa = cut('norm.R', norm(r)) * cut('norm.inv', norm(inv))
    return dict(kappa_F=kappa, **{f'rho.{i}': r[i][i] / r[0][0] for i in range(n)})


def factor(review, data, ref, name, columns, identities, complete, fixture):
    """Verify a constraint (complete Q) or scaled fit (thin) factor and return Z."""
    check_decision(data, ref, name)
    require(data.keys() <= ref.keys() | {'proof'}, name + '.inventory')
    ids = list(identities)
    m, n = len(columns[0]), len(columns)
    sizes = [q.norm(col) for col in columns]
    if any(x.f == 0 for x in sizes):
        require(not complete, name + '.constraint-scale')
        exact(data, {'verdict': 'zero-scale'}, name + '.zero-scale')
        return []
    proof = Proof(data, name, fixture)
    if not complete:
        review.array(name + '.scales', vector(data['scales']), vector(ref['scales']))
        require(len(data['scale_bounds']) == n, name + '.scale-count')
    for j, col in enumerate(columns):
        size = proof.point(f'size.{j}', sizes[j], positive=True,
                           observed=None if complete else data['scales'][j])
        if not complete:
            key = f'{name}.scale.{j}'
            pair = data['scale_bounds'][j]
            lo, hi = encloses(pair, ref['scale_bounds'][j], key)
            encloses(pair, size.interval(), key + '.derived')
            measured = D.from_float(binary(data['scales'][j]))
            require(0 < lo <= measured <= hi, key + '.positive')
        columns[j] = [proof.point(f'unit.{j}.{i}', x / size) for i, x in enumerate(col)]

    # All uncut expressions use the frozen directed elementary arithmetic, including
    # row-ordered tail scores, reflector products, fixed pivot swaps and Q updates.
    rows = [[q.ONE if i == j else q.ZERO for j in range(m)] for i in range(m)] if complete else []
    signs, scores = [], []
    for i in range(n):
        tails = {j: q.norm(columns[j][i:]) for j in range(i, n)}
        winner = min(tails, key=lambda j: (-tails[j].f, ids[j]))
        scores.append([[ids[j], tails[j].f.hex()] for j in range(i, n)])
        if tails[winner].f == 0:
            exact(data['verdict'], 'rank', name + '.zero-tail')
            proof.finish()
            return []
        length = proof.point(f'tail.{i}', tails[winner], positive=True)
        beta = -length if columns[winner][i].f >= 0 else length
        signs.append(1 if beta.f > 0 else -1)
        columns[i], columns[winner] = columns[winner], columns[i]
        ids[i], ids[winner] = ids[winner], ids[i]
        v = columns[i][i:]
        v[0] = v[0] - beta
        vv = proof.point(f'vv.{i}', q.dot(v, v), positive=True)
        tau = proof.point(f'tau.{i}', q.TWO / vv, positive=True)
        for col in columns[i + 1:]:
            q.reflect(col, v, tau, i)
        for row in rows:
            q.reflect(row, v, tau, i)
        columns[i][i:] = [beta] + [q.ZERO] * (m - i - 1)
    for key, actual in (('pivots', ids), ('beta_signs', signs), ('scores', scores)):
        exact(data[key], ref[key], name + '.' + key)
        exact(data[key], actual, name + '.replay.' + key)
    require(len(data['R']) == n and all(len(row) == n for row in data['R']), name + '.R.shape')
    for i in range(n):
        require(binary(data['R'][i][i]) > 0, f'{name}.R.{i}.positive')
    review.fields(data, ref, ['R'], name + '.')
    r = [[q.ZERO] * n for _ in range(n)]
    for i, sign in enumerate(signs):
        for j in range(n):
            x = data['R'][i][j]
            if j < i:
                require(fraction(x) == 0, name + '.triangular')
            else:
                value = columns[j][i] if sign > 0 else -columns[j][i]
                r[i][j] = proof.point(f'R.{i}.{j}', value, positive=i == j, observed=x)
    z = []
    if complete:
        review.fields(data, ref, ['Z'], name + '.')
        null_signs = []
        for j in range(n, m):
            peak = max(range(m), key=lambda i: abs(rows[i][j].f))
            null_signs.append(1 if rows[peak][j].f >= 0 else -1)
        exact(data['null_signs'], ref['null_signs'], name + '.null_signs')
        exact(data['null_signs'], null_signs, name + '.replay.null_signs')
        for i, row in enumerate(rows):
            z.append([proof.point(f'Z.{i}.{j}', row[n+j] if sign > 0 else -row[n+j],
                                  observed=data['Z'][i][j])
                      for j, sign in enumerate(null_signs)])

    # Also require the rounded metrics from the actually submitted triangular matrix.
    rounded = metrics([[q.Bound(binary(x)) for x in row] for row in data['R']])
    for key, value in metrics(r, proof).items():
        pair = data[key] if key == 'kappa_F' else data['rho'][int(key.split('.')[1])]
        lo, hi = encloses(pair, value.interval(), name + '.derived.' + key)
        require(lo <= D.from_float(rounded[key].f) <= hi, name + '.rounded.' + key)
    proof.finish()
    summary = dict(verdict=data['verdict'], rho=data['rho'], kappa_F=data['kappa_F'])
    if not complete:
        scales = list(map(binary, data['scales']))
        summary.update(scale_range=[min(scales), max(scales)], scale_bounds=data['scale_bounds'])
    review.record(name, summary)
    return z


def trial(review, data, ref, owner, attempt, name, fixture):
    exact(data['verdict'], ref['verdict'], name + '.verdict')
    if ref['constraint'] is not None:
        keep = owner['constraints']['retained']
        cols = [[q.Bound(Fraction(x)) for x in owner['raw_L'][i]] for i in keep]
        z = factor(review, data['constraint'], ref['constraint'], name + '.constraint',
                   cols, keep, True, fixture)
        if ref['constraint']['verdict'] != 'admissible':
            require('fit' not in data, name + '.failed-constraint')
            exact(data['verdict'], data['constraint']['verdict'], name + '.constraint-failure')
            return None
    else:
        exact(data['constraint'], None, name + '.empty')
        p = len(attempt['M'][0])
        z = [[q.ONE if i == j else q.ZERO for j in range(p)] for i in range(p)]
    design = [[q.Bound(Fraction(x)) for x in row] for row in attempt['M']]
    weights = [(q.ONE / q.Bound(1 / Fraction(x)).root()).root() for x in attempt['W_squared']]
    columns = [[w * q.dot(row, col) for row, w in zip(design, weights)] for col in zip(*z)]
    factor(review, data['fit'], ref['fit'], name + '.fit', columns, range(len(columns)),
           False, fixture)
    exact(data['verdict'], data['fit']['verdict'], name + '.fit-verdict')
    if ref['verdict'] == 'admissible':
        return max(number(a['kappa_F'][1]) for a in (ref['constraint'], ref['fit']) if a)
    return None


def control(review, data, ref, rec, fixture):
    kind = rec['type']
    if kind == 'decision':
        verdict = q.classify(rec['rho'], rec['kappa'], rec.get('divisor', [1, 1]))
        exact(data, {'verdict': verdict}, 'control.injected')
        return
    complete = kind == 'L'
    if complete:
        for key in ('retained', 'dependencies'):
            exact(data[key], rec[key], 'control.' + key)
        ids = rec['retained']
        cols = [rec['rows'][i] for i in ids]
    else:
        exact(kind, 'reduced', 'control.kind')
        cols = list(zip(*rec['rows']))
        ids = range(len(cols))
    columns = [[q.Bound(Fraction(x)) for x in col] for col in cols]
    factor(review, data['audit'], ref['audit'], 'control', columns, ids, complete, fixture)
    exact(data['verdict'], data['audit']['verdict'], 'control.outer')
    if 'inverse' in ref:
        review.fields(data, ref, ['inverse'])
