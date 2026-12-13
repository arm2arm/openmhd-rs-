"""Audit synchronized comparators and measure cost at matched endpoint accuracy."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
from review import build_info, digest, HERE, measure, outputs, read, require, ROOT


def load(root, key, build, motion, mode, count):
    folder = root/key
    out, uid = outputs(folder)
    job = read(folder/'stage/case.json')
    report = read(out/'run.json')
    require(job == report['case'] and all(job[k] == v for k,v in build.items())
            and job['mode'] == mode and job['motion'] == motion and job['count'] == count
            and job['n'] == 16 and job['threads'] == 4 and job['end'] == 1/8
            and job['fixture'] == 'periodic-orszag-tang-v1', 'case configuration')
    require(digest(folder/'stage/case.py') == digest(HERE/'run_case.py')
            and digest(out/'trace.gz') == report['compressed'], 'executable wrapper or trace')
    for f,field in [('vortex.gz','binary_sha256'),('runtime.gz','math_sha256')]:
        require(hashlib.sha256(gzip.decompress((folder/'stage'/f).read_bytes())).hexdigest()
                == job[field], 'driver or runtime version')
    raw = gzip.decompress((out/'trace.gz').read_bytes())
    command, = report['commands']
    require(command['status'] == 0 and command['stdout'] == report['trace']
            == hashlib.sha256(raw).hexdigest(), 'operation failed or trace changed')
    tag, elapsed = command['stderr'].split()
    require(tag == 'M4_TIMING' and 0 < float(elapsed) <= command['seconds'], 'solver timing')
    diag, fields = measure(job, raw)
    return dict(workflow=uid, inputs=digest(folder/'state/inputs.json'),
                result=digest(folder/'state/result.json'), report=report, diagnostics=diag), fields


def check(root):
    build = build_info(root/'compatible')
    archive = ROOT/'tests/reference/m4_drift/0de1662a25/cfl-8.json'
    prior = read(archive)
    require(prior['build'] == build and prior['phase'] == 'cfl-8' and prior['passed'],
            'precondition')
    cases, groups = {}, {}
    for motion in ('fixed', 'rigid-rest'):
        label = 'vortex-'+motion

        def get(prefix, mode, count):
            key = f'{prefix}-{label}-{mode}-{count}'
            case, fields = load(root, key, build, motion, mode, count)
            if prefix == 'cfl-8':
                require(prior['cases'][key] == case, 'changed baseline')
            cases[key] = case
            return case['diagnostics'], fields

        ref, target = get('cfl-8', 'ref', 8192)
        def errors(fields):
            return {k:float(np.linalg.norm(fields[k]-v,axis=1).sum()/np.linalg.norm(v,axis=1).sum())
                    for k,v in target.items()}

        local, state = get('cfl-8', 'cfl', 16)
        mixed_errors = errors(state)
        require(mixed_errors == prior['groups'][label]['errors'], 'changed errors')
        pairs = {}
        for n in (128,256,512):
            shared, state = get('cost', 'global', n)
            single, same = get('cost', 'equal', n)
            e = errors(state)
            checks = dict(identity=shared['endpoint'] == single['endpoint'] and errors(same) == e,
                          accuracy=max(e.values()) < .005,
                          divergence=max(d['divergence']['face_limited'] for d in (shared,single)) <= .1,
                          budgets=all(abs(a-b)/s <= 1e-10 for d in (shared,single)
                                      for a,b,s in zip(d['totals'],ref['totals'],ref['scales'])))
            pairs[n] = dict(errors=e, checks=checks, passed=all(checks.values()),
                            matched=all(e[k] <= v for k,v in mixed_errors.items()),
                            calls=single['riemann_calls'], closes=single['cell_closes'],
                            projections=single['projections'])
        matched = [n for n,p in pairs.items() if p['passed'] and p['matched']]
        best = min(matched,key=lambda n:pairs[n]['calls']) if matched else None
        savings = (best is not None and local['riemann_calls'] < pairs[best]['calls']
                   and local['projections'] <= pairs[best]['projections'])
        groups[label] = dict(paired=pairs, mixed_errors=mixed_errors, best=best,
                             saves_work=savings, passed=all(p['passed'] for p in pairs.values()))
    require(len({v['workflow'] for v in cases.values()}) == len(cases) == 16, 'workflow inventory')
    passed = all(g['passed'] for g in groups.values())
    return dict(build=build, prior=digest(archive), protocol=digest(HERE/'COST.md'),
                groups=groups, cases=cases, passed=passed,
                saves_work=passed and all(g['saves_work'] for g in groups.values()))


if __name__ == '__main__':
    report = check(Path(sys.argv[1]))
    print(json.dumps(report,indent=2,allow_nan=False))
    sys.exit(0 if report['passed'] else 1)
