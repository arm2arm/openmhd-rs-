"""Run and reduce the frozen paired Brio–Wu controls on the Mac.

Set PYTHONPATH to the repository's scripts directory.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import math
from pathlib import Path
import subprocess
import time

from run_m1_physics import (
    ROOT, boost_comparison, bx_gate, configurations, load_json, polygons,
    read_cells, reference, shock_errors, validate_run,
)
from run_m1_wave_loop import dump, limiter_matches, projection_matches, sha, step_matches
from run_shock_repro import configurations as short_configurations


FREEZE = Path(__file__).with_name('freeze_v1.json')


def run(case, binary, folder, on, flags):
    n, jitter, end = (case[k] for k in ('n', 'jitter', 'time'))
    vx, vy, vz = case['boost']
    folder.mkdir(parents=True)
    argv = [str(binary), '--case', 'brio-wu', '--nx', str(n), '--ny', str(case['ny']),
            '--jitter', str(jitter), '--jitter-mode', case.get('jitter_mode', 'planar'),
            '--time', str(end), '--motion', 'rigid', '--mesh-x', str(vx), '--mesh-y', str(vy),
            '--boost-x', str(vx), '--boost-y', str(vy), '--boost-z', str(vz),
            '--threads', '1', '--trace-diagnostics', '--output', str(folder), *flags]
    if on:
        argv.append('--dual-energy-v1')
    start = time.monotonic()
    with (folder / 'run.log').open('w') as log:
        result = subprocess.run(argv, stdout=log, stderr=subprocess.STDOUT)
    record = dict(argv=argv, returncode=result.returncode, seconds=time.monotonic() - start)
    dump(folder / 'run.json', record)
    return record


def rows(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def reference_shocks(ref):
    # The compound-wave shock and right-going slow shock are the strongest
    # compressive pressure jumps on each side of the initial interface.
    candidates = [(0.5 * (left['x'] + right['x']),
                   abs(math.log(right['p'] / left['p'])) * max(left['vx'] - right['vx'], 0.))
                  for left, right in zip(ref, ref[1:])]
    return [max((pair for pair in candidates if (pair[0] < 1.) == low), key=lambda p: p[1])[0]
            for low in (True, False)]


def reduce_case(case, folder, on, packet, ref, fronts):
    record = load_json(folder / 'run.json')
    summary = load_json(folder / 'summary.json')
    history = load_json(folder / 'history.json')
    physics = load_json(folder / 'physics.json')
    geo = load_json(folder / 'geometry.json')
    initial = read_cells(folder / 'initial.csv')
    final = read_cells(folder / 'final.csv')
    if record['returncode'] or not summary['completed']:
        raise ValueError(f'{folder}: evolution did not complete')
    validate_run(case, summary, history, physics, geo, initial, final)
    if (summary.get('projection_screening') != 1 or not limiter_matches(summary, 'smooth-extrema')
            or not projection_matches(summary, False) or not step_matches(summary, None)):
        raise ValueError(f'{folder}: candidate configuration mismatch')
    trace = rows(folder / 'accepted_diagnostics.csv')
    if len(trace) != 1 + summary['steps'] or float(trace[-1]['time']) != case['time']:
        raise ValueError(f'{folder}: incomplete accepted-state trace')
    diag = dict(min_density=min(float(r['rho_min']) for r in trace),
                min_pressure=min(float(r['p_min']) for r in trace),
                max_raw_accepted_budget=max(float(r['budget_max']) for r in trace))
    injection = {0.: 0.}
    if on:
        stages = rows(folder / 'dual_energy.csv')
        expected = [(step, stage) for step in range(1, summary['steps'] + 1) for stage in (0, 1)]
        if [(int(r['step']), int(r['stage'])) for r in stages] != expected:
            raise ValueError(f'{folder}: incomplete dual-energy stage trace')
        injection.update({float(r['time']): float(r['injected_total']) for r in stages if r['stage'] == '1'})
        selected = rows(folder / 'dual_energy_cells.csv')
        if len(selected) != sum(int(r['entropy_cells']) for r in stages):
            raise ValueError(f'{folder}: incomplete entropy-branch inventory')
        counts = dict(entropy=len(selected), cold=sum(int(r['cold_cells']) for r in stages),
                      shocked=sum(int(r['shocked_cells']) for r in stages),
                      entropy_shocked_max=max(int(r['entropy_shocked_cells']) for r in stages),
                      entropy_pre_shock=sum(int(r['entropy_pre_shock_cells']) for r in stages),
                      injected=injection[case['time']])
        nearby = [0 for _ in fronts]
        for cell in selected:
            t = float(cell['time'])
            x = (float(cell['x']) - case['boost'][0] * t) % 2.
            for i, front in enumerate(fronts):
                # Self-similar propagation from the interface at x=1.
                reference_x = 1. + (front - 1.) * t / 0.1
                nearby[i] += abs(x - reference_x) <= 2 * (2. / case['n'])
        counts['entropy_near_reference_shocks'] = nearby
        diag['closure_counts'] = counts
    elif 'dual_energy' in summary:
        raise ValueError(f'{folder}: unexpected dual-energy state')
    budget = []
    for row in history:
        d = row['diagnostics']
        corrected = d['normalized_budget'].copy()
        corrected[4] -= (injection[row['time']] if on else 0.) / d['budget_scales'][4]
        budget.append(max(map(abs, corrected)))
    diag['max_corrected_sampled_budget'] = max(budget)
    positive = min(diag['min_density'], diag['min_pressure']) > 0.
    bx = bx_gate(case, initial, final)
    checks = dict(positive=positive, corrected_budget=max(budget) <= packet['solver']['budget_tolerance'],
                  seam=physics['signal_tracking'] and
                  0 <= physics['signal_travel_x'] < packet['cases']['brio-wu']['gate']['seam_max_signal_travel'])
    if bx['gate_applies']:
        checks['bx'] = bx['passed']
    if on:
        checks['entropy_excluded_from_post_shock'] = diag['closure_counts']['entropy_shocked_max'] == 0
    details = dict(config=case, checks=checks, diagnostics=diag, bx=bx,
                   signal_travel_x=physics['signal_travel_x'], seconds=record['seconds'],
                   sha256={p.name: sha(p) for p in folder.iterdir() if p.is_file()})
    if case['time'] == 0.1:
        polygons_rest = polygons(geo, final, [b * case['time'] for b in case['boost'][:2]])
        rest = [dict(x, vx=x['vx'] - case['boost'][0]) for x in final]
        details['reference_errors'] = shock_errors(rest, polygons_rest, ref)
    return details, final, summary


def reduce_all(output, modes, frozen, groups):
    packet = load_json(ROOT / 'benchmarks/m0/packet.json')
    ref, reference_pin = reference('brio_8192.csv.gz')
    fronts = reference_shocks(ref)
    report = dict(reference_sha256=reference_pin, reference_shock_x_at_t_0p1=fronts, groups={})
    pair_limits = frozen['m1_brio_wu']['requirements']['on_off_scaled_l1_max']
    for group, configs in groups.items():
        section = dict(runs={}, boost_pairs={}, profile_families={}, on_off={})
        report['groups'][group] = section
        data = {}
        for mode in modes:
            for name, case in configs.items():
                folder = output / group / mode / name
                try:
                    detail, final, summary = reduce_case(case, folder, mode == 'on', packet, ref, fronts)
                    data[mode, name] = (final, summary)
                except (KeyError, OSError, ValueError) as error:
                    detail = dict(checks={'completed': False}, error=str(error))
                section['runs'][f'{mode}/{name}'] = detail
            for name, case in configs.items():
                boost = name.removesuffix('_base') + '_boost'
                if name.endswith('_base'):
                    pair = dict(passed=False)
                    if (mode, name) in data and (mode, boost) in data:
                        a, summary = data[mode, name]
                        pair = boost_comparison(a, data[mode, boost][0], case, summary)
                    section['boost_pairs'][f'{mode}/{name}'] = pair
            if group == 'full':
                limits = packet['cases']['brio-wu']['gate']['finest_scaled_L1_max']
                for family in ('j0.0', 'j0.15', 'j0.15c'):
                    keys = [f'{mode}/brio-wu_n{n}_{family}_base' for n in (256, 512, 1024)]
                    ladder = [section['runs'][k].get('reference_errors') for k in keys]
                    comparison = dict(required=family != 'j0.15', passed=False)
                    if all(ladder):
                        comparison['fields'] = {field: ladder[-1][field]['L1'] <= limit
                                                and ladder[-1][field]['L1'] < ladder[0][field]['L1']
                                                for field, limit in limits.items()}
                        comparison['passed'] = all(comparison['fields'].values())
                    section['profile_families'][f'{mode}/{family}'] = comparison
        for name in configs:
            comparison = dict(passed=False)
            if ('off', name) in data and ('on', name) in data:
                before, after = (data[mode, name][0] for mode in ('off', 'on'))
                volume = math.fsum(c['volume'] for c in before)
                error = {k: math.fsum(a['volume'] * abs(a[k] - b[k]) for a, b in zip(before, after)) / volume
                         for k in pair_limits}
                comparison.update(scaled_l1=error, passed=all(value <= pair_limits[k] for k, value in error.items()))
            section['on_off'][name] = comparison
        section['passed'] = (all(all(x['checks'].values()) for x in section['runs'].values())
                             and all(x['passed'] for x in section['boost_pairs'].values())
                             and all(x['passed'] for x in section['on_off'].values())
                             and all(x['passed'] for x in section['profile_families'].values() if x['required']))
    report['passed'] = all(section['passed'] for section in report['groups'].values())
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--jobs', type=int, default=8)
    parser.add_argument('--reduce-only', action='store_true')
    args = parser.parse_args()
    frozen = load_json(FREEZE)
    flags = frozen['m1_brio_wu']['candidate_argv']
    profile = flags[1]
    groups = {'short': short_configurations(profile, 'hlld-pressure'),
              'full': {k: v for k, v in configurations(False, profile, 'hlld-pressure').items()
                       if v['case'] == 'brio-wu'}}
    modes = ('off', 'on')
    output, binary = args.output.resolve(), args.binary.resolve(strict=True)
    if not args.reduce_only:
        output.mkdir()
        dump(output / 'inputs.json', dict(binary_sha256=sha(binary), freeze_sha256=sha(FREEZE),
                                          configurations=groups, candidate_flags=flags))
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            work = {pool.submit(run, case, binary, output / group / mode / name, mode == 'on', flags): (group, mode, name)
                    for group, configs in groups.items() for name, case in configs.items() for mode in modes}
            for job in as_completed(work):
                result = job.result()
                print('/'.join(work[job]), result['returncode'], f"{result['seconds']:.2f}s", flush=True)
    report = reduce_all(output, modes, frozen, groups)
    dump(output / 'review.json', report)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
