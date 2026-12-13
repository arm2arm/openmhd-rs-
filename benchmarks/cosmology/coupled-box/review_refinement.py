"""Reconcile the registered C2 split, sampling and timestep follow-up."""
import json
from pathlib import Path
import sys

from refinement import EXTRA
from review import build, CASES, digest, HERE, read, reduction, require

ARCHIVE = HERE.parents[2] / 'tests/reference/c2_coupled_box'


def review(root):
    pins = build(root)
    prior = ARCHIVE / pins['source'][:10]
    previous = {}
    for filename in ['amended.json', 'spacing.json']:
        data = read(prior / filename)
        require(data['passed'] and all(data['build'][k] == pins[k]
                                       for k in ('binary', 'parent', 'source', 'script')),
                'unverified parent campaign')
        previous.update(data['runs'])
    pins.update(scriptref=read(root/'c2-cold16-half/stage/case.json')['scriptref'],
                refinement=digest(HERE/'refinement.py'), protocol=digest(HERE/'REFINEMENT.md'))
    CASES.update(EXTRA)
    runs = {}
    for name in EXTRA:
        require(digest(root/('c2-'+name)/'stage/refinement.py') == pins['refinement'], 'driver')
        runs[name] = reduction(root, name, pins, 8)
    all_runs = {**previous, **runs}
    require(len({r['workflow'] for r in all_runs.values()}) == len(all_runs), 'reused case')
    comparisons = {}

    def compare(x, y, field, gated=True):
        a, b = all_runs[x], all_runs[y]
        change = [u/v-1 for u, v in zip(a[field], b[field])]
        require(len(change) == 2, 'missing component')
        comparisons[x+' vs '+y] = dict(relative_change=change, field=field,
                                       passed=max(map(abs, change)) < 0.001 if gated else None)

    for n in (16, 32):
        name = f'cold{n}'
        compare(name, name+'-half', 'growth')
        compare(name, name+'-pm96', 'growth', gated=False)
        compare(name+'-pm96', name+'-pm128', 'growth')
    for key in ('offset16-tree03', 'offset16-tree05'):
        compare(key, 'offset-spatial', 'final_cos')

    signed = {k: [u/v-1 for u, v in zip(r['growth'], r['target'])]
              for k, r in all_runs.items() if k.startswith('cold')}
    passed = all(all(v['checks'].values()) for v in runs.values()) and all(
        c['passed'] is not False for c in comparisons.values())
    return dict(passed=passed, build=pins, runs=runs, signed_growth_errors=signed,
                comparisons=comparisons)


if __name__ == '__main__':
    root, path = map(Path, sys.argv[1:])
    report = review(root)
    path.write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')
    print('signed errors', report['signed_growth_errors'])
    for name, run in report['runs'].items():
        print(name, run['peak_groups'], run['seconds'], [k for k, v in run['checks'].items() if not v])
    for key, c in report['comparisons'].items():
        print(key, c['relative_change'], c['passed'])
    if not report['passed']:
        raise SystemExit(1)
