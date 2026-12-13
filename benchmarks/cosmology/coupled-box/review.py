"""Reconcile immutable REANA inputs, joint energy, growth and restart checks."""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path
import sys

import numpy as np
from scipy.integrate import solve_ivp

from run_case import STATIC, CASES, RESTART, sha

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'm2/c03/recovery'))
from reduce import digest, outputs, read, require


def build(root, first_case="uniform"):
    folder = root / 'coupled-build'
    out, uid = outputs(folder)
    out = out / 'outputs'
    m = read(out / 'build.json')
    require(m['passed'] and m['source'] == read(folder/'stage/snapshot.json')['source_revision']
            and m['snapshot'] == digest(folder/'stage/snapshot.json')
            and m['runtime'] == digest(out/'runtime.json')
            and len(m['commands']) == 4 and all(
                v['status'] == 0 and v['sha'] == digest(out/f'log{i}.txt')
                for i, v in enumerate(m['commands'])), 'build integrity')
    exe = out / 'coupled.gz'
    require(digest(exe) == m['compressed'] and
            sha(gzip.decompress(exe.read_bytes())) == m['binary_sha256'], 'binary')
    return dict(parent=uid, source=m['source'], binary=m['binary_sha256'],
                script=digest(HERE/'run_case.py'), protocol=digest(HERE/'README.md'),
                scriptref=read(root/f'c2-{first_case}/stage/case.json')['scriptref'])


def linear(sound):
    """Adiabatic γ=5/3 on an EdS background, differentiation in ln(a).

    q_s is the constant unperturbed supercomoving sound speed.
    c_phys = q_s/a, so (k c_phys / (a H))² = (k q_s)² / a.
    Unit growing-mode density and log derivative for each species initially.
    """
    def rhs(log_a, y):
        g, u, d, v = y
        gravity = 1.5 * (0.16*g + 0.84*d)
        pressure = (math.tau * sound)**2 * g / math.exp(log_a)
        return u, gravity - 0.5*u - pressure, v, gravity - 0.5*v

    ref = solve_ivp(rhs, (math.log(0.25), math.log(0.3125)), [1.]*4,
                    method='DOP853', atol=1e-14, rtol=2e-13)
    require(ref.success, 'independent two-fluid integration')
    return ref.y[[0, 2], -1]


def reduction(root, name, pins, threads=4):
    case, n, pm, steps, theta = CASES[name][:5]
    folder = root / ('c2-' + name)
    out, uid = outputs(folder)
    r = read(out/'run.json')
    spec = r['spec']
    require(spec == read(folder/'stage/case.json') == dict(pins, case=name, threads=threads)
            and r['args'] == list(map(str, CASES[name]))
            and digest(folder/'stage/case.py') == pins['script']
            and sha(gzip.decompress((folder/'stage/coupled.gz').read_bytes())) == pins['binary']
            and digest(out/'steps.csv') == r['steps'], 'case provenance')
    with (out/'steps.csv').open() as stream:
        rows = list(csv.DictReader(stream))
    require(len(rows) == steps+1 and all(set(x) == set(rows[0]) for x in rows), 'time series')
    y = {k: np.array([float(x[k]) for x in rows]) for k in rows[0]}
    require(all(np.isfinite(v).all() for v in y.values()), 'nonfinite CSV')
    expanding = case in ("expansion", "mode", "warm", "crossing")
    ratio = 2.5 if case == "crossing" else 1.25
    a = 0.25*ratio**(np.arange(steps+1)/steps) if expanding else np.ones(steps+1)
    tau = 2*(2-1/np.sqrt(a)) if expanding else 0.04*np.arange(steps+1)/steps
    require(np.array_equal(y['step'], np.arange(steps+1)) and
            np.max(abs(a-y['a'])) < 1e-14 and np.max(abs(tau-y['tau'])) < 1e-13, 'clock')
    peak = lambda key: float(np.max(np.abs(y[key])))
    total = lambda key: float(math.fsum(y[key]))
    mass = 3/(8*math.pi) if expanding else 1.
    err = max(float(np.max(abs(y[k]/(mass*f)-1))) for k, f in
              [('gas_mass', 0.16), ('dm_mass', 0.84)])
    potential = y['mesh_pair'] + y['tree']
    E = y['gas_energy'] + y['dm_kinetic'] + a*potential
    expansion = np.diff(a)*(potential[1:]+potential[:-1])/2
    raw = E[1:]-E[0]-np.cumsum(expansion)
    book = np.max(abs(np.cumsum(y['energy_defect'][1:])-raw))
    energy = float(np.max(abs(raw))/y['gas_energy'][0])
    checks = dict(positive=min(min(y['min_rho']), min(y['min_p'])) > 0,
                  cfl=peak('cfl') <= 1 and np.all(y['cfl'][1:] > 0),
                  mass=err < 1e-10, impulse=peak('net_force') < 1e-10,
                  momentum=peak('momentum') < 1e-10, potential=peak('pair_identity') < 1e-10,
                  face_mass=np.sum(abs(y['face_error'])) < 1e-10,
                  work=np.sum(abs(y['kick_residual'])) < 1e-10,
                  energy_accounting=book < 1e-11 and np.max(abs(
                      expansion-y['expansion_work'][1:])) < 1e-11)
    if name in RESTART:
        checks['restart'] = r['restart'] == dict(threads=1, end=r['end'], equal_rows=True,
                                                  count=steps-steps//2)
    result = dict(workflow=uid, config=r['args'], seconds=r['elapsed_s'],
                  steps_sha256=r['steps'], midpoint_sha256=r['middle'],
                  final_sha256=r['end'], restart=r['restart'],
                  max_mass_error=err, max_force=peak('net_force'), max_momentum=peak('momentum'),
                  max_cfl=peak('cfl'), peak_groups=int(peak('groups')), peak_pairs=int(peak('covered')),
                  max_potential_identity_error=peak('pair_identity'), face_error=total('face_error'),
                  kick_error=total('kick_residual'), raw_energy_fraction=energy,
                  raw_energy_end=float(raw[-1]), expansion_work=total('expansion_work'),
                  energy_sum_error=float(book), gas_work=total('gas_work'), face_work=total('face_work'),
                  face_mismatch=total('gas_work')-total('face_work'),
                  gas_force_start=float(y['gas_force'][0]), transported=total('mass_transport'))
    amp = np.stack([y['gas_cos']+1j*y['gas_sin'], y['dm_cos']+1j*y['dm_sin']])
    if case in ('uniform', 'expansion'):
        drift = max(float(np.max(abs(y[k]/y[k][0]-1))) for k in ('min_p','min_rho'))
        result.update(drift=drift, max_speed=peak('max_speed'), max_acc=peak('max_acc'),
                      physical_pressure_ratio=float(y['min_p'][-1]/y['min_p'][0]*(a[0]/a[-1])**5))
        checks['uniform'] = max(drift, peak('max_speed'), peak('max_acc')) < 1e-10
    else:
        result['amplitude'] = abs(amp[:, -1]).tolist()
        result['final_cos'] = amp[:, -1].real.tolist()
        if case == 'offset':
            checks.update(cross_component=result['gas_force_start'] > 1e-7,
                          active=result['transported'] > 0, static_energy=energy < 1e-3)
        elif case == "crossing":
            from crossing import profile
            result['sheet'], sheet_checks = profile(y, n)
            checks.update(sheet_checks)
        else:
            ratio = amp[:, -1]/amp[:, 0]
            target = linear(0.002 if case == 'mode' else 0.12)
            errors = abs(abs(ratio)/target-1)
            phase = np.angle(ratio)
            result.update(growth=abs(ratio).tolist(), target=target.tolist(),
                          relative_errors=errors.tolist(), phases=phase.tolist())
            checks.update(growth=np.max(errors) < 0.02, phase=np.max(abs(phase)) < 0.02)
    result['checks'] = {k: bool(v) for k, v in checks.items()}
    return result


def review(root, expanded, amendment=False):
    pins = build(root)
    cases = CASES if expanded else STATIC
    # The first twelve successful workflows predate the change of schedule.
    # Reconcile them against their own frozen script and protocol.
    earlier = {}
    if amendment:
        archive = HERE.parents[2] / 'tests/reference/c2_coupled_box/017de8dcdf/original.json'
        original = read(archive)
        keys = original['build']
        require(all(pins[k] == keys[k] for k in ('binary','source','parent')) and
                original['static_passed'] and not original['passed'], 'unexpected original run')
        earlier = original['runs']
        pins['scriptref'] = read(root/'c2-offset-spatial/stage/case.json')['scriptref']
    runs = {}
    for name in cases:
        runs[name] = reduction(root, name, keys if name in earlier else pins)
        if name in earlier:
            require(runs[name] == earlier[name], 'original result changed')
    if amendment:
        pins['original'] = keys
        pins['retained_cases'] = sorted(earlier)
    require(len({v['workflow'] for v in runs.values()}) == len(runs), 'reused case')
    comparisons = {}
    def compare(key, coarse, fine, item):
        x, y = [np.array(runs[c][item]) for c in (coarse, fine)]
        delta = abs(x/y-1.)
        comparisons[key] = dict(cases=[coarse, fine], relative_change=delta.tolist(),
                                passed=bool(max(delta) < 0.001))
    for label, other in [('step', 'offset-fine'), ('pm', 'offset-pm'), ('opening', 'offset-tree')]:
        compare(label, 'offset', other, 'final_cos')
    compare('spatial-step', 'offset-spatial', 'offset-spatial-half', 'final_cos')
    compare('spatial-pm', 'offset-spatial', 'offset-spatial-pm', 'final_cos')
    x, y, z = [np.array(runs[v]['final_cos']) for v in ('offset-coarse','offset','offset-fine')]
    order = [math.log2(abs(s/t)) if s and t else None for s, t in zip(x-y, y-z)]
    if expanded:
        for case in ('mode', 'warm'):
            compare(case+'-step', case, case+'-half', 'amplitude')
        compare('warm-fine-step', 'warm-spatial-safe', 'warm-spatial-half', 'amplitude')
    passed = all(all(v['checks'].values()) for v in runs.values()) and all(
        v['passed'] for v in comparisons.values())
    return dict(passed=passed, build=pins, runs=runs, offset_order=order,
                coarse_change=abs(x/y-1.).tolist(), comparisons=comparisons)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--expanded', action='store_true')
    parser.add_argument('--amendment', action='store_true',
                        help='combine the original twelve runs with their five follow-ups')
    args = parser.parse_args()
    result = review(args.root, args.expanded, args.amendment)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
    for k, r in result['runs'].items():
        print(k, 'failed:', [c for c, good in r['checks'].items() if not good],
              'max energy defect / initial gas energy', r['raw_energy_fraction'],
              'growth errors', r.get('relative_errors', ''))
    print('order', result['offset_order'], result['comparisons'])
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
