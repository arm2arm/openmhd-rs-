"""Reconcile both work sources at common samples, retaining truncated runs."""
import csv
import gzip
import json
import math
from pathlib import Path
import sys
from review import build, CASES, digest, HERE, outputs, read, reduction, require
from review_face_work import stopped
from work_spacing import VARIANTS


def sample(rows, n, index):
    y = rows[index]
    k = min(rows[0][f'entropy_{i}'] for i in range(n))
    def plane(field):
        return [y[f'{field}_{i}'] for i in range(n)]
    thermal = math.fsum(plane('pressure'))
    bound = k*math.fsum(r**(5/3) for r in plane('rho'))
    residual = worst = 0.
    for r in rows[:index+1]:
        residual += r['energy_defect']
        worst = max(worst, abs(residual))
    return dict(a=y['a'], step=index, entropy_min=min(plane('entropy'))/k,
                thermal_over_bound=thermal/bound, pressure_min=y['min_p'],
                density_peak=max(plane('rho'))/(.16*3/(8*math.pi)),
                peak_defect=worst/rows[0]['gas_energy'],
                work_difference=math.fsum(r['gas_work']-r['face_work'] for r in rows[:index+1]))


def review(root):
    pins = build(root, 'face-sheet-8-eps8')
    pins.update(crossing=digest(HERE/'crossing.py'), experiment=digest(HERE/'work_spacing.py'),
                protocol=digest(HERE/'WORK_SPACING.md'))
    store = HERE.parents[2]/'tests/reference/c2_coupled_box/787eb7e4e3'
    baseline = read(store/'work.json')
    require(not baseline['passed'] and all(pins[k] == baseline['build'][k]
            for k in ('binary','source','parent','script','crossing')), 'release changed')
    CASES.update(VARIANTS)
    runs, histories = {}, {}
    for key in VARIANTS:
        folder = root/('c2-'+key)
        require(digest(folder/'stage/crossing.py') == pins['crossing']
                and digest(folder/'stage/work_spacing.py') == pins['experiment'], 'work driver')
        if read(folder/'state/terminal.json')['status'] == 'failed':
            runs[key], histories[key] = stopped(folder, key, pins, VARIANTS)
        else:
            runs[key] = reduction(root, key, pins, 8)
            out, _ = outputs(folder)
            histories[key] = (out/'steps.csv').read_text()
    require(len({v['workflow'] for v in runs.values()}) == len(runs), 'duplicated case')
    prior = json.loads(gzip.decompress((store/'work.csv.json.gz').read_bytes()))
    summary, positive = {}, {}
    for d in (8,16,32):
        positive[d] = True
        for n in (8,16):
            keys = [f'{m}-sheet-{n}-'+('192' if d == 16 else f'eps{d}') for m in ('old','face')]
            pair = {}
            for key in keys:
                if d == 16:
                    text = prior[key]
                    from run_case import sha
                    require(sha(text.encode()) == baseline['runs'][key]['steps_sha256'], 'prior history')
                else:
                    text = histories[key]
                pair[key] = [{k:float(v) for k,v in row.items()} for row in csv.DictReader(text.splitlines())]
            end = min(map(len,pair.values()))-1
            require(end >= 1 and all(a['a'] == b['a'] for a,b in zip(*pair.values())), 'common clock')
            positive[d] &= end == 192
            for key,rows in pair.items():
                early = max(i for i,row in enumerate(rows[:end+1]) if row['a'] <= .3125)
                summary[key] = dict(early=sample(rows,n,early),common=sample(rows,n,end),
                                    last=sample(rows,n,len(rows)-1))
    return dict(build=pins, baseline=digest(store/'work.json'), runs=runs, samples=summary,
                completed_both_sizes_and_sources=positive), histories


if __name__ == '__main__':
    source,dest = map(Path,sys.argv[1:])
    report,series = review(source)
    dest.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    dest.with_suffix('.csv.json.gz').write_bytes(
        gzip.compress(json.dumps(series,sort_keys=True).encode(),mtime=0))
    for k,row in report['samples'].items():
        print(k, *(round(row['last'][name],6) for name in
                   ('a','entropy_min','thermal_over_bound','peak_defect')))
    print(report['completed_both_sizes_and_sources'])
