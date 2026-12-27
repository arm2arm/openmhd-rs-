"""REANA-only numerical reducer for one future candidate export against a pinned oracle."""

import argparse
from fractions import Fraction as F
import json
from pathlib import Path

from run import inputs, sha, write


def exact(a, b, label):
    if a != b:
        raise ValueError(f'{label} differs')


def number(v):
    import mpmath as mp
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        raise ValueError('invalid numeric field')
    x = F(v)
    return mp.mpf(x.numerator) / x.denominator


def mat(r):
    import mpmath as mp
    if not isinstance(r, list) or not r:
        raise ValueError('missing matrix')
    if not isinstance(r[0], list):
        return mp.matrix([number(x) for x in r])
    if not all(isinstance(row, list) and len(row) == len(r[0]) for row in r):
        raise ValueError('ragged matrix')
    return mp.matrix([[number(x) for x in row] for row in r])


class Review:
    def __init__(self):
        self.errors = {}

    def gate(self, label, error, scale, limit='1e-12'):
        import mpmath as mp
        if not (scale > 0 and mp.isfinite(scale) and mp.isfinite(error)):
            raise ValueError('undefined comparison ' + label)
        ratio = abs(error) / scale
        self.errors[label] = dict(absolute=str(abs(error)), scaled=str(ratio), limit=str(limit))
        if ratio > mp.mpf(limit):
            raise ValueError('failed ' + label)

    def array(self, label, a, b, limit='1e-12'):
        from algebra import maximum
        exact((a.rows, a.cols), (b.rows, b.cols), label + ' dimensions')
        self.gate(label, maximum(a-b), max(1, maximum(b)), limit)

    def fields(self, data, ref, keys, prefix='', limit='1e-12'):
        for k in keys:
            self.array(prefix+k, mat(data[k]), mat(ref[k]), limit)

    def qr(self, data, ref, label):
        from audit import classify, D
        for key in ('verdict', 'pivots', 'scores', 'beta_signs', 'null_signs'):
            if key in ref:
                exact(data[key], ref[key], label + '.' + key)
        if 'rho' not in ref:
            return
        for key in ('R', 'scales', 'Z'):
            if key in ref:
                self.fields(data, ref, [key], label + '.')
        exact(len(data['rho']), len(ref['rho']), 'rho count')
        for pair, target in zip(data['rho'] + [data['kappa_F']], ref['rho'] + [ref['kappa_F']]):
            lo, hi = map(D, pair)
            if not (lo.is_finite() and hi.is_finite() and lo <= D(target[0]) <= D(target[1]) <= hi):
                raise ValueError('O2b bounds must enclose the independent audit')
        verdicts = [classify(row, data['kappa_F']) for row in data['rho']]
        if ref['verdict'] == 'admissible':
            exact(set(verdicts), {'admissible'}, 'O2b')
        elif ref['verdict'] not in verdicts:
            raise ValueError('missing QR rejection')

    def fit(self, data, ref, peer):
        import mpmath as mp
        if 'reason' in ref:
            exact(data['reason'], ref['reason'], 'support rejection')
            return
        if 'constraints' in ref:
            for k in ('literal', 'raw_hash', 'target'):
                exact(data[k], ref[k], k)
            for k in ('identities', 'retained', 'dependencies', 'dimension'):
                exact(data['constraints'][k], ref['constraints'][k], 'constraints.'+k)
        exact(len(data['attempts']), len(ref['attempts']), 'attempt count')
        condition = mp.mpf(1)
        for i, (trial, r) in enumerate(zip(data['attempts'], ref['attempts'])):
            for k in ('rings', 'radius', 'ids', 'rank', 'reason'):
                exact(trial.get(k), r.get(k), 'support.'+k)
            if 'M' in r:
                self.fields(trial, r, ['M', 'W_squared'], f'{i}.')
            if 'audit' in r:
                for k in ('constraint', 'fit'):
                    a = r['audit'].get(k)
                    if a is not None:
                        self.qr(trial['audit'][k], a, f'{i}.{k}')
                        if r['audit']['verdict'] == 'admissible':
                            condition = max(condition, number(a['kappa_F'][1]))
        if ref['verdict'] != 'map':
            return
        limit = max(mp.mpf('1e-10'), 64 * mp.mpf(2)**-52 * condition)
        self.fields(data, ref, ['K', 'Kt', 'W'], limit=limit)
        k = mat(data['K'])
        self.array('K transpose', mat(data['Kt']), k.T)
        if 'evaluations' not in ref:
            return
        self.fields(data, ref, ['S', 'operator', 'operator_t', 'affine_offset'], limit=limit)
        self.fields(data['baseline'], ref['baseline'],
                    ['KJ', 'centred', 'restored', 'owner_K', 'owner_Kt'], 'baseline.')
        self.array('baseline parity', mat(data['baseline']['restored']), k)
        self.fields(data['diagnostic_lift'], ref['diagnostic_lift'],
                    ['K', 'Kt', 'offset', 'field', 'field_offset'], 'lift.')
        q = mat(ref['basis_samples'])
        self.array('basis coefficients', k * q, mat(ref['constraints']['shifted']), limit)
        for location, reference in ref['evaluations'].items():
            for kind, expected in reference['maps'].items():
                actual = mat(data['evaluations'][location]['maps'][kind])
                name = location + '.' + kind
                self.array(name, actual, mat(expected), '1e-10' if location != 'cell' else limit)
                self.array(name+'.basis', actual * q, mat(reference['basis'][kind]),
                           '1e-10' if location != 'cell' else limit)
                if peer:
                    self.array(name+'.parity', actual, mat(peer['evaluations'][location]['maps'][kind]))
        if peer:
            self.fields(data, peer, ['K', 'Kt', 'W', 'operator', 'operator_t'], 'order.')

    def adjoint(self, data, ref):
        import mpmath as mp
        from algebra import spectrum
        exact(data['ids'], ref['ids'], 'owner order')
        self.fields(data, ref, ['Ms','Ma','C','Ct','G','Gt','D_clean','D_LS','Kc','CG'])
        for key in ('K_A', 'K_phi'):
            exact(data[key]['offsets'], ref[key]['offsets'], key + ' row ordering')
            self.fields(data[key], ref[key], ['K','Kt','lift','lift_t','lift_offset'], key+'.')
            self.array(key+' transpose', mat(data[key]['K']).T, mat(data[key]['Kt']))
        self.fields(data['K_A'], ref['K_A'], ['lift_diagonal'], 'K_A.')
        self.fields(data['extension'], ref['extension'], ['transpose', 'diagonal'], 'extension.')
        self.projection(data['projection'], ref['projection'])
        c, g, ms, ma = (mat(data[key]) for key in ('C', 'G', 'Ms', 'Ma'))
        self.array('coalesced H', c.T * ma * c, mat(data['projection']['H']))
        self.array('D weighted', ms * mat(data['D_clean']), -g.T * ma)
        for key in ('C','G','Kc'):
            op = mat(data[key])
            measured = spectrum(op)
            self.array('spectrum.'+key, measured['singular'], mat(ref['spectra'][key]['singular']))
            if key != 'Kc':
                transpose = mat(data[key+'t'])
                self.array(key+' transpose', transpose, op.T)
                p = ref[key+'_pair']
                x, y = mat(p['x']), mat(p['y'])
                self.gate(key+' pairing', mp.fdot(op*x, y)-mp.fdot(x, transpose*y), number(p['scale']))
        b = ref['B9']
        self.fields(data['B9'], b, ['adot','phidot'], 'B9.')
        a, phi = mat(b['a']), mat(b['phi'])
        energy = ms * mp.diag([1 / number(x)**2 for x in b['ch']])
        actual = (mp.fdot(a, ma * mat(data['B9']['adot'])) +
                  mp.fdot(phi, energy * mat(data['B9']['phidot'])))
        self.gate('B9 derivative', actual - number(b['predicted']), number(b['scale']))

    def projection(self, data, ref):
        for key in ('verdict', 'active', 'fixed', 'near', 'screening'):
            exact(data[key], ref[key], key)
        self.fields(data, ref, ['diagonal', 'H', 'rhs'], 'projection.')
        diagonal = [number(x) for x in data['diagonal']]
        for j in ref['active'] + ref['near']:
            expected = number(ref['diagonal'][j])
            self.gate('D['+str(j)+']', diagonal[j] - expected, expected)
            exact(diagonal[j] < number('1e-14') * max(diagonal), j in ref['near'], 'D threshold')
        for j in ref['fixed']:
            exact(number(data['diagonal'][j]), 0, 'structural zero')
            if ref['verdict'] != 'zero-column-rhs':
                exact(number(data['rhs'][j][0]), 0, 'structural zero RHS')


def reduce(args, review):
    from algebra import load
    directory = args.reference
    receipt, _ = inputs()
    case = load('cases.json')[args.case]
    meta = json.loads((directory / 'input.json').read_text())
    result = json.loads((directory / 'result.json').read_text())
    exact(sha(directory / 'input.json'), result['input_sha256'], 'input digest')
    exact(sha(directory / 'reference.json'), args.sha256, 'reviewed reference digest')
    exact(result['reference_sha256'], args.sha256, 'workflow reference digest')
    exact(meta['preflight'], receipt, 'preflight')
    exact(meta['record'], case, 'case definition')
    exact(result['status'], 'reference-only', 'workflow status')
    exact(result['verdict'], case['expect'], 'result verdict')
    exact([meta['case'], result['case']], [args.case]*2, 'case')
    ref = json.loads((directory / 'reference.json').read_text())
    exact(ref['verdict'], case['expect'], 'reference verdict')

    def candidate(file, name):
        obj = json.loads(file.read_text())
        exact(obj['case'], name, 'candidate case')
        exact(obj['manifest'], receipt['manifest'], 'candidate packet')
        exact(obj['data']['verdict'], case['expect'], 'candidate verdict')
        return obj['data']

    data = candidate(args.candidate, args.case)
    if case['kind'] in ('fit', 'support'):
        peer = None
        if case.get('order') == 'reverse':
            if not args.peer:
                raise ValueError('reverse cases need the given-order export')
            peer = candidate(args.peer, args.case.removesuffix('reverse') + 'given')
        review.fit(data, ref, peer)
    elif case['kind'] == 'adjoint':
        review.adjoint(data, ref)
    elif 'audit' in ref:
        review.qr(data['audit'], ref['audit'], 'control')
        for name in ('retained', 'dependencies'):
            if name in ref:
                exact(data[name], ref[name], name)
        if 'inverse' in ref:
            review.fields(data, ref, ['inverse'])
    elif 'H' in ref:
        review.projection(data, ref)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case')
    parser.add_argument('reference', type=Path)
    parser.add_argument('sha256', help='externally frozen digest of reference.json')
    parser.add_argument('candidate', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--peer', type=Path, help='given-order export required for reverse')
    args = parser.parse_args()
    review = Review()
    report = dict(case=args.case, reference=args.sha256, candidate=sha(args.candidate),
                  peer=sha(args.peer) if args.peer else None, errors=review.errors)
    try:
        reduce(args, review)
    except Exception as exc:
        write(args.output, dict(report, status='failed', reason=str(exc)))
        raise
    write(args.output, dict(report, status='case-comparison-only'))
