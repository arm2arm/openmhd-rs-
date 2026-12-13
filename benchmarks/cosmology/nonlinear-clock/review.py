"""Reconcile reduced C1 clock receipts without rerunning the large FFT."""
import gzip
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
from matched_box_metrics import compare_power_statistics, independent_mode_groups, pin

STORE = HERE.parents[2]/'tests/reference/c1_nonlinear_clock/bfa848c466'
LABELS = {'coarse': 2, 'half': 4, 'quarter': 8, 'block': 16, 'block_half': 31, 'shared': 61}
PLAN = HERE.parent/'gravity_time_bins_validation.json'
POLICY = json.loads(PLAN.read_bytes())
WINDOW = POLICY['windows']['box64']


def require(ok, message):
    if not ok:
        raise ValueError(message)


def receipt(key):
    return json.loads(gzip.decompress((STORE/(key+'.json.gz')).read_bytes()))


def digest(key):
    return pin(gzip.decompress((STORE/(key+'.json.gz')).read_bytes()))


def team(job):
    ids = [i for r in job['cases'].values() for i in r['cpus']]
    require(len(ids) == len(set(ids)) == 48 and
            all(len(c['cpus']) == 8 for c in job['cases'].values()), 'disjoint cores')


def audit_intervals(item, cap):
    previous = WINDOW['start']
    rows = item['history']
    require(len(rows) == item['steps'], 'schedule length')
    for i, row in enumerate(rows):
        counts, kicks = row['particles'], row['pair_kicks']
        require(sum(counts) == WINDOW['particles'] and len(kicks) == len(counts)
                and counts[-1] > 0 and min(counts+kicks) >= 0
                and len(counts) <= POLICY['adaptive']['maximum_bin']+1
                and row['mesh'] == 1+int(i == 0), 'bin data')
        require(row['start'] == previous < row['end']
                and math.log(row['end']/previous) <= cap+1e-14, 'PM time')
        previous = row['end']
    require(previous == WINDOW['end'], 'endpoint')
    return all(sum(v > 0 for v in r['particles']) > 1 for r in rows)


def paired():
    first, second = receipt('clock-1710'), receipt('clock-1711')
    for job, source in ((first, '7cb8b2f6f0'), (second, 'bfa848c466')):
        require(job['source'].startswith(source) and job['input'] == WINDOW['input']
                and job['plan'] == pin(PLAN.read_bytes()) and job['limits'] == POLICY['limits']
                and job['driver'] == pin((HERE/'run.py').read_bytes())
                and job['protocol'] == pin((HERE/'PROTOCOL.md').read_bytes())
                and job['replay'] == pin((HERE.parent/'replay_gravity_time_bins.py').read_bytes()),
                'clock identity')
        team(job)
        cases = job['cases']
        require(set(cases) == set(LABELS), 'six schedules')
        for label, n in LABELS.items():
            r = cases[label]
            require(r['steps'] == n and r['wall_seconds'] > 0 and r['binary'] == job['binary']
                    and r['momentum_error'] < 1e-10
                    and all(math.isfinite(x) and x >= 0 for x in r['metrics'].values()), label)
            if label.startswith('block'):
                require(r['mixed'] and audit_intervals(r, WINDOW['selections'][label]['cap']), label)
            else:
                require(r['history'] is None and r['block_clock'] is None, label)
        for key, limit in POLICY['limits'].items():
            fine = cases['block_half']['metrics'][key]
            require(cases['shared']['metrics'][key] == 0 and fine <= limit
                    and fine < cases['block']['metrics'][key], 'adaptive error')
        require(job['passed'], 'reference check')
    results = {}
    for label in LABELS:
        left, right = (job['cases'][label] for job in (first, second))
        require(all(left[k] == right[k] for k in ('endpoint', 'block_clock', 'snapshots',
                    'configuration', 'history', 'metrics', 'momentum_error')), 'paired output')
        results[label] = dict(old_seconds=left['wall_seconds'], new_seconds=right['wall_seconds'],
                              speed_ratio=left['wall_seconds']/right['wall_seconds'],
                              **right['metrics'])
    return results


def structure():
    report, first = receipt('structure-1712'), receipt('clock-1710')
    require(report['receipt'] == digest('clock-1710') and report['source'] == first['source']
            and report['driver'] == pin((HERE/'structure.py').read_bytes())
            and report['protocol'] == 'de6e2b07dc986cfd54acf0fc10ed5eed48f456705a2d2dec93c67f40b5ddf681',
            'structure identity')
    power = dict(min_independent_modes=12, min_reference_to_poisson_ratio=4.)
    limits = dict(relative_power_limit=.01, coherence_min=.999)
    shells = independent_mode_groups([2,4,8,12,16])
    ref = report['cases']['shared']
    for label in LABELS:
        r = report['cases'][label]
        require(r['endpoint'] == first['cases'][label]['endpoint']['sha256']
                and len(r['power']) == len(shells), 'particle catalogue')
        for b, baseline, modes in zip(r['power'], ref['power'], shells):
            derived = compare_power_statistics(len(modes), b['candidate_power'], baseline['candidate_power'],
                                               b['cross_power'], 100**3/64**3, power, limits)
            require(all(b[k] == v for k, v in derived.items())
                    and b['signed'] == b['candidate_power']/b['reference_power']-1, 'mode metrics')
        g, ref_g = r['groups'], ref['groups']
        require(g['same_group_pairs'] == g['common_pairs']+g['added_pairs']
                and g['reference_pairs'] == g['common_pairs']+g['lost_pairs'] == ref_g['same_group_pairs']
                and g['particles'] == ref_g['particles'] + g['entered'] - g['left'], 'group balance')
    return report['cases']


def subcycles():
    cycle, prior = receipt('cycle-1713'), receipt('clock-1711')
    require(cycle['source'] == prior['source'] and cycle['binary'] == prior['binary']
            and cycle['baseline'] == digest('clock-1711')
            and cycle['driver'] == pin((HERE/'subcycle.py').read_bytes())
            and cycle['protocol'] == pin((HERE/'SUBCYCLING.md').read_bytes()), 'subcycling identity')
    team(cycle)
    rows = cycle['cases']
    for label, cap in [('coarse', .01), ('half', .005), ('quarter', .0025)]:
        ends = []
        for method, eta in [('normal', .0025), ('tight', .000625)]:
            r = rows[label+'-'+method]
            require(r['control'] == label and r['steps'] == LABELS[label] and r['cap'] == cap
                    and r['eta'] == eta and r['momentum_error'] < 1e-10, 'PM parameters')
            checks = dict(mixed=audit_intervals(r, cap))
            for key, limit in POLICY['limits'].items():
                error = r['metrics'][key]
                checks[key] = 0 <= error <= limit and error < prior['cases'][label]['metrics'][key]
            require(checks == r['checks'] and all(checks.values()) == r['eligible'], 'case decision')
            ends.append([v['end'] for v in r['history']])
        require(ends[0] == ends[1], 'different PM times')
    return rows



def tree():
    report = receipt('treeclock-1714')
    base = receipt('clock-1711')
    bucket = receipt('cycle-1713')['cases']['quarter-normal']
    require(bucket['eligible'] and report['binary'] == base['binary']
            and report['baseline'] == digest('clock-1711') and report['cycle'] == digest('cycle-1713')
            and report['source'] == base['source'] and str(report['job']) == '1714'
            and report['driver'] == pin((HERE/'treeclock.py').read_bytes())
            and report['protocol'] == pin((HERE/'TREE.md').read_bytes()), 'tree identity')
    cases, diff = report['cases'], report['comparisons']
    angles = dict(opened=0., tight=.15, quad=.3, refined=None)
    require(set(cases) == set(angles) and set(diff) == set(angles) | {'bucket','reference'}
            and diff['bucket']['reference'] == bucket['metrics'], 'tree control')
    ids = [i for r in cases.values() for i in r['cpus']]
    match = diff['opened']['bucket']
    checks = dict(teams=len(ids) == len(set(ids)) == 40,
                  inventory=cases['opened']['history'] == bucket['history'],
                  opened_position=match['position_rms_over_softening'] < 1e-6,
                  opened_velocity=match['relative_velocity_rms'] < 1e-10)
    sensitivity = {}
    for label, against in diff.items():
        require(set(against) == {'bucket','opened','reference','refined'}
                and all(math.isfinite(x) and x >= 0 for row in against.values() for x in row.values())
                and (label not in against or all(x == 0 for x in against[label].values())), label)
        sensitivity[label] = all(against['refined'][k] <= cap for k, cap in POLICY['limits'].items())
    for name, angle in angles.items():
        r = cases[name]
        refined = name == 'refined'
        require(r['theta'] == angle and r['steps'] == (122 if refined else 8)
                and len(r['cpus']) == (16 if refined else 8) and r['wall_seconds'] > 0,
                'tree schedule')
        checks[name+'_momentum'] = 0 <= r['momentum_error'] < 1e-10
        if not refined:
            checks[name+'_mixed'] = audit_intervals(r, .0025)
            require([v['end'] for v in r['history']] == [v['end'] for v in bucket['history']],
                    'tree PM times')
            for k, limit in POLICY['limits'].items():
                checks[name+'_'+k] = diff[name]['reference'][k] <= limit
    require(report['checks'] == checks and all(checks.values()) == report['passed'], 'tree decision')
    require(report['passed'], 'trajectory failed')
    return sensitivity


if __name__ == '__main__':
    rows, spatial = paired(), structure()
    for key, data in rows.items():
        g = spatial[key]['groups']
        print(key, f"{data['speed_ratio']:.3f}x", 'RMS', data['position_rms_over_softening'],
              data['relative_velocity_rms'], 'changed pairs', g['lost_pairs'] + g['added_pairs'])
    for key, v in subcycles().items():
        print(key, 'eligible', v['eligible'], v['checks'])
    print('tree passed, also within limits against 122 intervals', tree())
