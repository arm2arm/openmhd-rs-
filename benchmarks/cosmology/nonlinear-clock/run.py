"""One pre-registered short window, six independent eight-thread Slurm steps."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import numpy as np
from replay_gravity_time_bins import (PLAN, pin, read_particles, compare,
                                      run_selection, require, save)

ROOT = Path.cwd()
LABELS = {'shared': None, 'block': None, 'block_half': None,
          'coarse': (0.01, 2), 'half': (0.005, 4), 'quarter': (0.0025, 8)}
plan = json.loads(PLAN.read_bytes())
window = plan['windows']['box64']
source = ROOT/'clock64.csv'
out = ROOT/('clock-'+os.environ['SLURM_JOB_ID'])
binary = out/'cosmology-box'


def case(label):
    require(label in LABELS, 'unknown clock')
    require(pin(source) == window['input'], 'changed input')
    dest = out/label
    dest.mkdir()
    selection = label
    if LABELS[label]:
        selection = 'shared'
        cap, steps = LABELS[label]
        window['selections']['shared'] = dict(cap=cap, steps=steps)
    cpus = sorted(os.sched_getaffinity(0))
    print(label, cpus, flush=True)
    require(len(cpus) == window['threads'], 'unexpected binding')
    endpoint, record = run_selection(plan, window, selection, binary, source, dest)
    record.update(cpus=cpus, path=str(endpoint.relative_to(out)), binary=pin(binary))
    save(dest/'receipt.json', record)


def launch(label):
    subprocess.run(['srun', '--exact', '--nodes=1', '--ntasks=1', '--cpus-per-task=8', '--mem=18G',
                    '--cpu-bind=cores', '--kill-on-bad-exit=1', 'python3', '-B', __file__, label],
                   check=True)


def momentum(points):
    return np.array([points['mass'] @ points['q'+axis] for axis in 'xyz'])


def review():
    initial = read_particles(source, window, window['start'])
    scale = np.sum(initial['mass'] * np.sqrt(sum(initial['q'+i]**2 for i in 'xyz')))
    require(scale > 0, 'zero momentum scale')
    records = {}
    seen = set()
    reference = None
    for name in LABELS:
        record = json.loads((out/name/'receipt.json').read_bytes())
        require(seen.isdisjoint(record['cpus']), 'overlapping teams')
        seen.update(record['cpus'])
        path = out/record['path']
        require(pin(path) == record['endpoint'] and pin(binary) == record['binary'], 'identity')
        points = read_particles(path, window, window['end'])
        require(all(np.array_equal(initial[k], points[k]) for k in ('id', 'mass')), 'IDs and mass')
        if name == 'shared':
            reference = points
        record['metrics'] = compare(points, reference, window['length_mpc_over_h'],
                                    plan['force']['softening_comoving_mpc_over_h'])
        record['momentum_error'] = float(np.linalg.norm(momentum(points)-momentum(initial))/scale)
        if record['history']:
            record['mixed'] = all(sum(v > 0 for v in row['particles']) > 1 for row in record['history'])
        records[name] = record
    coarse, fine = records['block'], records['block_half']
    passed = (len(seen) == 48 and coarse['mixed'] and fine['mixed'] and
              all(r['momentum_error'] < 1e-10 for r in records.values()) and
              all(fine['metrics'][k] <= limit and fine['metrics'][k] < coarse['metrics'][k]
                  for k, limit in plan['limits'].items()))
    if len(sys.argv) == 3:
        prior = json.loads(Path(sys.argv[2]).read_bytes())
        require(prior['passed'] and prior['plan'] == pin(PLAN) and prior['input'] == pin(source)
                and prior['source'].startswith('7cb8b2f6f0'), 'unverified reference')
        for label, record in records.items():
            record['reproduced'] = all(record[k] == prior['cases'][label][k]
                                       for k in ('endpoint', 'block_clock', 'snapshots', 'configuration'))
            passed &= record['reproduced']
    result = dict(source=(out/'revision').read_text().strip(), input=pin(source), plan=pin(PLAN),
                  binary=pin(binary), driver=pin(Path(__file__)), protocol=pin(ROOT/'PROTOCOL.md'),
                  replay=pin(ROOT/'replay_gravity_time_bins.py'), job=os.environ['SLURM_JOB_ID'],
                  passed=passed, cases=records, limits=plan['limits'])
    save(out/'result.json', result)
    print('passed', passed, flush=True)
    require(passed, 'clock comparison failed')


if __name__ == '__main__':
    if sys.argv[1] == 'all':
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(launch, LABELS))
        review()
    else:
        case(sys.argv[1])
