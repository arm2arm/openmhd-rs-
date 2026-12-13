"""Nonlinear open-tree and quadrupole trajectory checks on the same release."""
import csv
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from replay_gravity_time_bins import read_bins
from run import ROOT, compare, momentum, pin, plan, read_particles, require, run_selection, save, source, window
import numpy as np

base = ROOT/'clock-1711'
exe = base/'cosmology-box'
prior = json.loads((base/'result.json').read_bytes())
control = ROOT/'cycle-1713'
cycle = json.loads((control/'result.json').read_bytes())
bucket = cycle['cases']['quarter-normal']
out = ROOT/('treeclock-'+os.environ['SLURM_JOB_ID'])
variants = dict(opened=0., tight=0.15, quad=0.3, refined=None)
threads = dict(opened=8, tight=8, quad=8, refined=16)
selection = dict(cap=.0025, steps=8)


def prepare():
    require(prior['passed'] and prior['source'].startswith('bfa848c466')
            and prior['input'] == window['input'] == pin(source)
            and prior['plan'] == pin(ROOT/'gravity_time_bins_validation.json')
            and cycle['baseline'] == pin(base/'result.json')
            and prior['binary'] == cycle['binary'] == pin(exe)
            and bucket['eligible'] and bucket['eta'] == .0025 and bucket['cap'] == selection['cap']
            and bucket['endpoint'] == pin(control/bucket['path']), 'prerequisites')


def one(name):
    cpus = sorted(os.sched_getaffinity(0))
    require(len(cpus) == threads[name], 'team')
    dest = out/name
    dest.mkdir()
    if name == 'refined':
        window['threads'] = threads[name]
        cap = .00015625
        count = math.ceil(math.log(window['end']/window['start'])/cap)
        window['selections']['shared'] = dict(cap=cap, steps=count)
        path, rec = run_selection(plan, window, 'shared', exe, source, dest)
    else:
        epoch = dest/'epoch.txt'
        epoch.write_text(f"{window['end']!r}\n")
        native = dest/'native'
        args = [exe, '--threads', 8, '--treepm-quadrupole', .01, variants[name],
                '--block-step', .0025, 12, source, 100, 512, .308, 100, 43.0187083681447,
                window['start'], selection['cap'], epoch, native]
        start = time.monotonic()
        subprocess.run(list(map(str, args)), check=True)
        elapsed = time.monotonic()-start
        path = native/'particles-0001.csv'
        log = native/'block_timesteps.csv'
        history = read_bins(log, window, selection, 12)
        with (native/'snapshots.csv').open() as stream:
            first, last = csv.DictReader(stream)
        require(int(first['step']) == 0 and int(last['step']) == 8
                and float(first['scale_factor']) == window['start']
                and float(last['scale_factor']) == window['end']
                and pin(native/'particles-0000.csv') == window['input'], 'endpoints')
        rec = dict(history=history, steps=8, endpoint=pin(path), block_clock=pin(log),
                   wall_seconds=elapsed, configuration=pin(native/'configuration.txt'),
                   snapshots=pin(native/'snapshots.csv'))
    rec.update(cpus=cpus, theta=variants[name], path=str(path.relative_to(out)))
    save(dest/'receipt.json', rec)
    print(name, rec['wall_seconds'], flush=True)


def launch(name):
    subprocess.run(['srun', '--exact', '--nodes=1', '--ntasks=1',
                    '--cpus-per-task='+str(threads[name]), '--mem=20G', '--cpu-bind=cores',
                    '--kill-on-bad-exit=1', sys.executable, '-B', __file__, name], check=True)


def review():
    def endpoint(root, r):
        path = root/r['path']
        require(pin(path) == r['endpoint'], 'output hash')
        p = read_particles(path, window, window['end'])
        require(all(np.array_equal(initial[k], p[k]) for k in ('id', 'mass')), 'particle catalogue')
        return p

    initial = read_particles(source, window, window['start'])
    scale = np.sum(initial['mass'] * np.sqrt(sum(initial['q'+i]**2 for i in 'xyz')))
    cases, data, seen = {}, {}, set()
    for name in variants:
        r = json.loads((out/name/'receipt.json').read_bytes())
        require(seen.isdisjoint(r['cpus']), 'team overlap')
        seen.update(r['cpus'])
        data[name] = endpoint(out, r)
        r['momentum_error'] = float(np.linalg.norm(momentum(data[name])-momentum(initial))/scale)
        cases[name] = r
    data['bucket'] = endpoint(control, bucket)
    data['reference'] = endpoint(base, prior['cases']['shared'])
    checks = dict(teams=len(seen) == 40, inventory=cases['opened']['history'] == bucket['history'])
    comparisons = {}
    for name, points in data.items():
        comparisons[name] = {k: compare(points, data[k], 100., .01)
                             for k in ('opened', 'bucket', 'reference', 'refined')}
    opened = comparisons['opened']['bucket']
    checks.update(opened_position=opened['position_rms_over_softening'] < 1e-6,
                  opened_velocity=opened['relative_velocity_rms'] < 1e-10)
    for name, r in cases.items():
        checks[name+'_momentum'] = r['momentum_error'] < 1e-10
        if name != 'refined':
            checks[name+'_mixed'] = all(sum(v>0 for v in h['particles'])>1 for h in r['history'])
            for k, limit in plan['limits'].items():
                checks[name+'_'+k] = comparisons[name]['reference'][k] <= limit
    save(out/'result.json', dict(source=prior['source'], job=os.environ['SLURM_JOB_ID'],
         binary=pin(exe), baseline=pin(base/'result.json'), cycle=pin(control/'result.json'),
         driver=pin(Path(__file__)), protocol=pin(ROOT/'TREE.md'), cases=cases, checks=checks,
         passed=all(checks.values()), comparisons=comparisons))
    print(checks, flush=True)
    require(all(checks.values()), 'trajectory check')


if __name__ == '__main__':
    prepare()
    if sys.argv[1] == 'all':
        out.mkdir()
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(launch, variants))
        review()
    else:
        one(sys.argv[1])
