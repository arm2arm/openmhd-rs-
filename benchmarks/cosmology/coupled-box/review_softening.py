"""Reconcile the comoving softening experiment without changing the prior target."""
import argparse
import gzip
import json
from pathlib import Path

from review import build, CASES, RESTART, digest, HERE, read, reduction, require
from softening import BASE, EXTRA, RESTARTS, predicted


def review(root, completed):
    pins = build(root)
    pins.update(scriptref=read(root/'c2-eps-default/stage/case.json')['scriptref'],
                softening=digest(HERE/'softening.py'), protocol=digest(HERE/'SOFTENING.md'))
    archive = HERE.parents[2]/'tests/reference/c2_coupled_box/017de8dcdf'
    old = {k: v for key in ('amended', 'refinement')
           for k, v in read(archive/(key+'.json'))['runs'].items()}
    reference = {'eps-default':'offset', 'eps16-n16':'cold16-pm128', 'eps16-n32':'cold32-pm128'}
    cases = {**BASE, **EXTRA} if completed else BASE
    CASES.update(cases)
    RESTART.update(RESTARTS)
    runs, series = {}, {}
    for name, cfg in cases.items():
        folder = root/('c2-'+name)
        require(digest(folder/'stage/softening.py') == pins['softening'], 'driver')
        runs[name] = r = reduction(root, name, pins, 8)
        series[name] = (folder/'state/outputs/steps.csv').read_bytes().decode()
        if name in reference:
            r['checks']['legacy_csv'] = old[reference[name]]['steps_sha256'] == r['steps_sha256']
        if cfg[0] == 'mode':
            w, value = predicted(cfg[-1])
            r.update(spline_window=w, pressureless_growth=value,
                     pressureless_residual=[u/value-1 for u in r['growth']],
                     signed_error=[u/v-1 for u, v in zip(r['growth'], r['target'])])
    require(len({v['workflow'] for v in runs.values()}) == len(runs), 'reused case')
    checks = {'cases': all(all(r['checks'].values()) for r in runs.values())}
    result = dict(build=pins, runs=runs, checks=checks)
    if completed:
        first = read(root/'eps-base.json')
        require(first['passed'] and first['build'] == pins and
                first['runs'] == {n: runs[n] for n in BASE}, 'baseline changed')
        before, after = runs['eps16-n32'], runs['eps32-n32']
        checks['improved_both'] = all(x < y for x, y in zip(after['relative_errors'],
                                                             before['relative_errors']))
        fine = runs['eps32-n32-half']
        change = [u/v-1 for u, v in zip(after['growth'], fine['growth'])]
        result['step_change'] = change
        checks['step'] = max(map(abs, change)) < 0.001
    result.update(passed=all(checks.values()))
    return result, series


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--complete', action='store_true')
    args = parser.parse_args()
    result, samples = review(args.root, args.complete)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
    if args.complete:
        args.out.with_suffix('.csv.json.gz').write_bytes(
            gzip.compress(json.dumps(samples, sort_keys=True).encode(), mtime=0))
    for k, r in result['runs'].items():
        print(k, r.get('signed_error'), [c for c, v in r['checks'].items() if not v])
    print(result['checks'])
    if not result['passed']:
        raise SystemExit(1)
