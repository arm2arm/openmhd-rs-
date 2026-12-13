"""One fixed-PM comparison on the previously checked optimized executable."""
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import numpy as np
from run import LABELS, ROOT, compare, momentum, pin, plan, read_particles, require, run_selection, save, source, window

base = ROOT/'clock-1711'
prior = json.loads((base/'result.json').read_bytes())
original = json.loads((ROOT/'clock-1710/result.json').read_bytes())
exe = base/'cosmology-box'
out = ROOT/('cycle-'+os.environ['SLURM_JOB_ID'])
variants = {key+'-'+mode: (key, eta) for key in ('coarse', 'half', 'quarter')
            for mode, eta in (('normal', 0.0025), ('tight', 0.000625))}


def preflight():
    require(prior['passed'] and original['passed'] and prior['source'].startswith('bfa848c466')
            and original['source'].startswith('7cb8b2f6f0') and prior['binary'] == pin(exe)
            and original['input'] == prior['input'] == pin(source) == window['input']
            and original['plan'] == prior['plan'] == pin(ROOT/'gravity_time_bins_validation.json'),
            'paired prerequisite')
    for key in LABELS:
        left, right = (job['cases'][key] for job in [prior, original])
        require(all(left[k] == right[k] for k in ('endpoint', 'block_clock', 'snapshots',
                                                  'configuration', 'history')), 'regression')


def one(name):
    key, eta = variants[name]
    cpus = sorted(os.sched_getaffinity(0))
    require(len(cpus) == 8, 'team')
    print(name, cpus, flush=True)
    cap, count = LABELS[key]
    plan['adaptive']['eta'] = eta
    window['selections']['block'] = dict(cap=cap, steps=count)
    directory = out/name
    directory.mkdir()
    path, record = run_selection(plan, window, 'block', exe, source, directory)
    record.update(control=key, cap=cap, eta=eta, cpus=cpus, path=str(path.relative_to(out)))
    save(directory/'receipt.json', record)


def launch(name):
    subprocess.run(['srun', '--exact', '--nodes=1', '--ntasks=1', '--cpus-per-task=8',
                    '--mem=18G', '--cpu-bind=cores', '--kill-on-bad-exit=1',
                    sys.executable, '-B', __file__, name], check=True)


def review():
    ref = prior['cases']['shared']
    require(ref['endpoint'] == pin(base/ref['path']), 'reference endpoint')
    data = read_particles(base/ref['path'], window, window['end'])
    initial = read_particles(source, window, window['start'])
    scale = np.sum(initial['mass'] * np.sqrt(sum(initial['q'+i]**2 for i in 'xyz')))
    records, epochs, seen = {}, {}, set()
    for name, (key, eta) in variants.items():
        rec = json.loads((out/name/'receipt.json').read_bytes())
        cap, count = LABELS[key]
        require(rec['eta'] == eta and rec['control'] == key and rec['cap'] == cap
                and rec['steps'] == count == prior['cases'][key]['steps']
                and rec['endpoint'] == pin(out/rec['path']) and seen.isdisjoint(rec['cpus']), 'identity')
        seen.update(rec['cpus'])
        points = read_particles(out/rec['path'], window, window['end'])
        require(all(np.array_equal(points[k], initial[k]) for k in ('id', 'mass')), 'particle inventory')
        ends = [r['end'] for r in rec['history']]
        require(ends == epochs.setdefault(key, ends), 'mesh epochs changed')
        for row in rec['history']:
            target = min(math.exp(math.log(row['start'])+cap), window['end'])
            require(abs(row['end']-target) < 1e-14, 'shared ceiling')
        rec['momentum_error'] = float(np.linalg.norm(momentum(points)-momentum(initial))/scale)
        require(rec['momentum_error'] < 1e-10, 'momentum')
        rec['metrics'] = compare(points, data, window['length_mpc_over_h'],
                                 plan['force']['softening_comoving_mpc_over_h'])
        rec['checks'] = dict(mixed=all(sum(x>0 for x in row['particles'])>1 for row in rec['history']))
        for k, limit in plan['limits'].items():
            rec['checks'][k] = (rec['metrics'][k] <= limit and
                                rec['metrics'][k] < prior['cases'][key]['metrics'][k])
        rec['eligible'] = all(rec['checks'].values())
        records[name] = rec
    require(len(seen) == 48, 'core allocation')
    save(out/'result.json', dict(job=os.environ['SLURM_JOB_ID'], source=prior['source'],
         binary=pin(exe), baseline=pin(base/'result.json'), driver=pin(Path(__file__)),
         protocol=pin(ROOT/'SUBCYCLING.md'), cases=records))
    for k, v in records.items():
        print(k, v['eligible'], v['metrics'], flush=True)


if __name__ == '__main__':
    preflight()
    if sys.argv[1] == 'all':
        out.mkdir()
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(launch, variants))
        review()
    else:
        one(sys.argv[1])
