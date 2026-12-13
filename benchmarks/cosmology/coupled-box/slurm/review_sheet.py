"""Reconcile the archived Newton trajectories and rank work against serial."""
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
STORE = HERE.parents[3]/'tests/reference/c2_coupled_box/7e65652123'
LAYOUTS = {'serial':1, 'two':2, 'four':4, 'resume-four':4, 'full':96, 'resume-full':96}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def review():
    report = json.loads(gzip.decompress((STORE/'mpi-sheet.json.gz').read_bytes()))
    histories = json.loads(gzip.decompress((STORE/'mpi-sheet.csv.json.gz').read_bytes()))
    serial = json.loads((STORE/'crossing.json').read_bytes())
    require(report['source'] == serial['build']['source'] and serial['passed']
            and str(report['job']) == '1716' and report['binary'] != serial['build']['binary']
            and report['case'] == serial['runs']['sheet-8-192']['config']
            and report['driver'] == sha((HERE/'check-sheet.py').read_bytes())
            and report['launcher'] == sha((HERE.parents[1]/'planar-gas/slurm/affinity.py').read_bytes()),
            'release identity')
    require([r['name'] for r in report['runs']] == list(LAYOUTS)
            and set(histories) == set(LAYOUTS), 'run inventory')
    summary = {}
    for run in report['runs']:
        key = run['name']
        start = 96 if key.startswith('resume') else 0
        ranks = LAYOUTS[key]
        require(run['ranks'] == ranks and run['threads'] == 1 and run['start'] == start
                and run['history_sha256'] == sha(histories[key].encode()), 'run identity')
        rows = [{k: float(v) for k,v in r.items()} for r in csv.DictReader(histories[key].splitlines())]
        require(len(rows) == run['samples'] == 193-start, 'incomplete trajectory')
        if key == 'serial':
            baseline = rows
        for j,r in enumerate(rows,start):
            b = baseline[j]
            require(set(r) == set(b) and all(math.isfinite(x) for x in r.values())
                    and r['step'] == j and all(r[k] == b[k] for k in ('a','tau','covered','groups'))
                    and abs(r['a']-.25*2.5**(j/192)) < 1e-14, 'time or coverage')
            require(min(r['min_p'],r['min_rho']) > 0 and 0 <= r['cfl'] <= 1
                    and max(abs(r[k]) for k in ('momentum','net_force','face_error',
                                                'kick_residual','pair_identity')) < 1e-10
                    and all(abs(r[k]/(frac*3/(8*math.pi))-1) < 1e-10
                            for k,frac in [('gas_mass',.16), ('dm_mass',.84)]), 'balance')
        gap = [r['dm_x_5']-r['dm_x_3'] for r in rows]
        i = next(i for i in range(len(rows)-1) if gap[i] > 0 >= gap[i+1])
        fold = rows[i]['a'] + (rows[i+1]['a']-rows[i]['a'])*gap[i]/(gap[i]-gap[i+1])
        k = lambda r: r['entropy_3']+r['entropy_4']
        heat = k(rows[-1])/k(baseline[0])
        require(fold == run['reversal'] and heat == run['entropy_ratio'] and heat >= 1.05
                and max(rows[-1][f'rho_{i}'] for i in range(8)) >
                    max(baseline[0][f'rho_{i}'] for i in range(8)), 'collapse')
        records = run['records']
        states = run['differences']
        if ranks > 1:
            require([v['rank'] for v in records] == list(range(ranks))
                    and all(v['work'] > 0 and v['received'] > 0 for v in records)
                    and sum(v['work'] for v in records) == 6*512*(192-start)
                    and sum(v['pairs'] for v in records) == run['covered'] ==
                        sum(r['covered'] for r in rows), 'work or pair inventory')
            require(set(states) == ({'end.chk'} if start else {'middle.chk','end.chk'})
                    and all(len(d) == 2 and min(d) >= 0 and max(d) < 1e-10
                            for d in states.values()), 'native comparison')
        summary[key] = dict(seconds=run['wall'], reversal=fold, entropy=heat, differences=states)
    return summary


if __name__ == '__main__':
    for name, row in review().items():
        print(name, row)
