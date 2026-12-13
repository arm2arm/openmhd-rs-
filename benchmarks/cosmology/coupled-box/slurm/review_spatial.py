"""Independent spatial comparison for the short, symmetric layer problem."""
import gzip
import json
import math
import sys

import numpy as np

from review_infall import (BASE, DRIFT, HERE, LINEAR, Study, entropy_warnings, join,
                           profile, require, rows_of, sha, stage, thermal_bound, unpack)
from spatial import CASES, N, measure

STUDY = Study('spatial','27553dae41691cc6c7e764b65883f9a9c3df7f43',
              ('SPATIAL.md','spatial.sh','spatial.py','infall.py'),[13,16,16,19])
ROOT = BASE/STUDY.source[:10]


def compare(coarse,fine):
    return dict(first_reversal_shift=fine['first_reversal']-coarse['first_reversal'],
                peak_ratio=fine['final_peak']/coarse['final_peak'],
                central_k_ratio=fine['final_entropy_ratio']/coarse['final_entropy_ratio'],
                early_k_change=fine['early_entropy_ratio']-coarse['early_entropy_ratio'])


def review_case(case,rank,binary,cpus):
    policy,count,stop = CASES[rank]
    entry = {}
    parts = case['csv']
    text = parts['stop']
    for phase in ('stop','finish'):
        if phase not in case['phases']:
            continue
        meta = stage(case,phase,rank,binary,CASES)
        cores = cpus.setdefault(phase,{}).setdefault(meta['node'],set())
        affinity = meta['cpus']
        require(len(set(affinity))==24 and cores.isdisjoint(affinity),'team layout')
        cores.update(affinity)
        if phase=='finish' and rows_of(parts['finish']):
            text=join(text,parts['finish'])
        rows=rows_of(text)
        if rows:
            entry['thermal_bound']=thermal_bound(text,N)
            entry['entropy_warnings']=entropy_warnings(text,N)
        if meta[phase+'_exit'] or (phase=='finish' and 'midpoint' in case['errors']):
            entry[phase]=dict(passed=False,errors=case['errors'])
            continue
        checks=measure(text,rank,phase=='finish')
        require(checks.keys()==meta['checks'].keys() and checks['passed']==meta['checks']['passed']
                and all(math.isclose(v,meta['checks'][k],rel_tol=1e-13,abs_tol=1e-14)
                        for k,v in checks.items()),'balance discrepancy')
        values,gates=profile({k:np.array([r[k] for r in rows]) for k in rows[0]},N)
        require(abs(checks['early_dm']-values['early_position_rms_cells'])<1e-10
                and abs(checks['early_gas']-values['early_density_l1'])<1e-10,
                'independent cold map')
        checks['seconds']=meta[phase+'_seconds']
        if phase=='stop':
            require(len(rows)==stop+1 and set(meta['stop_files'])=={'middle.chk','restart.chk'},
                    'stop files')
        else:
            require(len(rows)==count+1 and 'end.chk' in meta['finish_files'],'final state')
            if count==192:
                gates['resume']=(meta['midpoint_files']['end.chk']==meta['finish_files']['end.chk']
                    and parts['midpoint'].splitlines()[2:]==text.splitlines()[count//2+2:])
            checks.update(sheet=values,tests={k:bool(v) for k,v in gates.items()})
            checks['passed']=bool(checks['passed'] and all(gates.values()))
            if values['first_reversal'] is not None:
                other = DRIFT if policy=='drift' else LINEAR
                prev = BASE/other.source[:10]/(other.name+'-summary.json')
                data = json.loads(prev.read_bytes())
                require(data['source']==other.source,'16³ comparison')
                ref = data['runs'][f'16-{count}']['finish']['sheet']
                checks['versus_16']=compare(ref,values)
                checks['reference_sha256']=sha(prev.read_bytes())
        entry[phase]=checks
    return entry


def audit(packet):
    files=packet['files']
    require(packet['source']==STUDY.source and files['spatial-revision']==sha((STUDY.source+'\n').encode())
            and all(sha((HERE/name).read_bytes())==files[name] for name in STUDY.files)
            and sorted(packet['tests'])==STUDY.tests,'inputs or preflight')
    require(len(packet['cases'])==len(CASES) and (packet['stop'] or not packet['finish']),'inventory')
    report = dict(source=STUDY.source,binary=packet['binary'],job=packet['job'],
                  preflight=packet['tests'],runs={},time_refinement={})
    runs=report['runs']
    cpus={}
    for rank,(policy,count,_) in enumerate(CASES):
        name=f'{policy}-{count}'
        data=packet['cases'][name]
        require(set(data['phases'])==({'stop','finish'} if packet['stop'] else {'stop'}),
                'incomplete packet')
        runs[name]=review_case(data,rank,packet['binary'],cpus)
    for teams in cpus.values():
        require(len(teams)==2 and all(len(v)==48 for v in teams.values()),'Newton layout')
    if packet['stop']:
        require(all(r['stop']['passed'] for r in runs.values()),'continuation lacked prerequisites')
    for policy in ('drift','linear'):
        lo,hi=[runs[f'{policy}-{count}'].get('finish',{}).get('sheet') for count in (192,384)]
        if lo and hi and lo['first_reversal'] and hi['first_reversal']:
            change=lo['final_peak']/hi['final_peak']-1
            shift=lo['first_reversal']-hi['first_reversal']
            report['time_refinement'][policy]=dict(peak_change=change,shift=shift,
                                                     passed=abs(change)<.03 and abs(shift)<.02)
    report['passed']=bool(packet['finish'] and all(r['finish']['passed'] for r in runs.values())
                     and len(report['time_refinement'])==2
                     and all(v['passed'] for v in report['time_refinement'].values()))
    report['no_entropy_loss']=bool(packet['finish'] and all(
        not r['entropy_warnings']['local_loss'] and not r['entropy_warnings']['thermal_deficit']
        for r in runs.values()))
    return report


if __name__ == '__main__':
    args=sys.argv[1:]
    dest=ROOT/'spatial.json.gz'
    saved=ROOT/'spatial-summary.json'
    packet=(unpack(args[0],args[1],STUDY,CASES) if args else
            json.loads(gzip.decompress(dest.read_bytes())))
    summary=audit(packet)
    if args:
        ROOT.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(gzip.compress(json.dumps(packet,sort_keys=True,allow_nan=False).encode(),mtime=0))
        saved.write_text(json.dumps(summary,indent=2,allow_nan=False)+'\n')
    else:
        require(json.loads(saved.read_bytes())==summary,'changed summary')
    print('Passed',summary['passed'],'no entropy loss',summary['no_entropy_loss'])
    for k,row in summary['runs'].items():
        print(k,row.get('finish',row['stop'])['passed'],row.get('thermal_bound'))
    if not summary['passed'] or not summary['no_entropy_loss']:
        raise SystemExit(1)
