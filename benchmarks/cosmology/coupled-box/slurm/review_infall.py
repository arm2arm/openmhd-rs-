"""Reconcile stopped and continued layer evolutions from an immutable Slurm packet."""
import gzip
import json
import math
from pathlib import Path
from typing import NamedTuple
import sys
import tarfile

import numpy as np

from infall import CASES, OLD, join, require, rows_of, sha, validate

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from crossing import profile

BASE = HERE.parents[3]/'tests/reference/c2_coupled_box'


class Study(NamedTuple):
    name: str
    source: str
    files: tuple
    tests: list


DRIFT = Study('infall','7718215439d62a7ee25849dfefcfcec568106b02',
              ('INFALL.md','infall.sh','infall.py'),[12,16,16,18])
LINEAR = Study('linear','a211a392c739f567c58012a912a3280388ab5a8d',
               ('LINEAR.md','linear.sh','linear.py','infall.py'),[13,16,16,19])


def unpack(path,job,study,cases=CASES):
    folder = study.name+'-'+job
    with tarfile.open(path) as a:
        def get(name):
            return a.extractfile(name).read()
        log = get(folder+'.log').decode().splitlines()
        source = get(folder+'/revision').decode().strip()
        require(source in log and source==study.source,'revision')
        sums = {v:k for k,v in (s.split() for s in get(study.name+'.sha256').decode().splitlines())}
        require(all(f+': OK' in log for f in sums),'input hashes')
        tests = [int(s.split()[3]) for s in log if s.startswith('test result: ok.') and '0 failed' in s]
        require(sorted(tests)==study.tests, 'preflight')
        binary, = [s.split()[0] for s in log if s.endswith('  '+folder+'/sheet-force')]
        packet = dict(job=job,source=source,files=sums,binary=binary,tests=tests,
                      log_sha256=sha(get(folder+'.log')),stop='PASSED stop' in log,
                      finish='PASSED finish' in log and 'COMPLETE '+job in log,cases={})
        if study==LINEAR:
            require('PASSED drift' in log and sha(get('linear-prefixes.json'))==sums['linear-prefixes.json'],
                    'default controls or previous references failed')
        for n,steps,_ in cases:
            name = f'{n}-{steps}'
            base = folder+'/'+name+'/'
            result = dict(phases={},csv={},errors={})
            for phase in ('drift','stop','finish'):
                if base+phase+'.json' not in a.getnames():
                    continue
                meta = json.loads(get(base+phase+'.json'))
                result['phases'][phase]=meta
                for part in ('drift','stop','finish','midpoint'):
                    if part+'_csv' not in meta:
                        continue
                    d=base+part+'/'
                    raw=get(d+'steps.csv')
                    require(sha(raw)==meta[part+'_csv'],'CSV changed')
                    result['csv'][part]=raw.decode()
                    if meta[part+'_exit']:
                        msg = get(d+'stderr').decode().strip()
                        require(len(msg)<500 and '/' not in msg, 'check raw failure before archiving')
                        result['errors'][part]=msg
                    for key,digest in meta[part+'_files'].items():
                        b=get(d+key)
                        require(b[:16]==b'OPENMHD-RESTART\0' and b[104:136].hex()==binary and
                                sha(b[:-32])==b[-32:].hex() and sha(b)==digest,'checkpoint changed')
            packet['cases'][name]=result
    return packet


def stage(data,phase,rank,binary,cases=CASES):
    record = data['phases'][phase]
    require(tuple(record['case'])==cases[rank] and record['rank']==rank
            and record['phase']==phase and record['binary']==binary,'run identity')
    for part in ('drift','stop','finish','midpoint'):
        if part+'_csv' in record:
            require(sha(data['csv'][part].encode())==record[part+'_csv'] and
                    (record[part+'_exit']==0)==(part not in data['errors']), 'driver receipt')
    return record


def thermal_bound(text,n):
    """Minimum total pressure for a uniform initial K and no entropy loss."""
    rows = rows_of(text)
    k0 = min(rows[0][f'entropy_{i}'] for i in range(n))
    low = []
    ratios = []
    for r in rows:
        gas = math.fsum(r[f'pressure_{i}'] for i in range(n))
        bound = k0*math.fsum(r[f'rho_{i}']**(5/3) for i in range(n))
        ratios.append(gas/bound)
        if gas/bound < 1.-1e-10:
            low.append(r['a'])
    last = rows[-1]
    plane = min(range(n),key=lambda i:last[f'entropy_{i}'])
    return dict(last_step=int(last['step']),last_a=last['a'],last_plane=plane,
                last_min_k=last[f'entropy_{plane}']/k0,minimum=min(ratios),
                last_ratio=ratios[-1],first_deficit=low[0] if low else None,
                deficit_count=len(low))


def entropy_warnings(text,n):
    # The heating and time refinement checks apply at the endpoint.
    # Inspect the entire history separately, including partial runs.
    rows = rows_of(text)
    keys = [f'entropy_{i}' for i in range(n)]
    minimum,step,plane = min((r[key]/rows[0][key],int(r['step']),i)
                             for r in rows for i,key in enumerate(keys))
    deficit = thermal_bound(text,n)['first_deficit']
    return dict(minimum_k=minimum,step=step,plane=plane,
                local_loss=minimum<1.-1e-10,thermal_deficit=deficit is not None)


def reference_controls(packet):
    old = json.loads(gzip.decompress((BASE/DRIFT.source[:10]/'infall.json.gz').read_bytes()))
    require(old['source']==DRIFT.source and old['stop'] and not old['finish'],'baseline')
    pins = {k:v['phases']['stop']['stop_csv'] for k,v in old['cases'].items()}
    require(sha((json.dumps(pins,sort_keys=True)+'\n').encode())==packet['files']['linear-prefixes.json'],
            'baseline digest list')
    cpus = {}
    for rank,(n,steps,_) in enumerate(CASES):
        name = f'{n}-{steps}'
        case = packet['cases'][name]
        m = stage(case,'drift',rank,packet['binary'])
        used = cpus.setdefault(m['node'],set())
        require(len(set(m['cpus']))==24 and used.isdisjoint(m['cpus']),'default team')
        used.update(m['cpus'])
        require(m['drift_exit']==0 and m['drift_csv']==pins[name]
                and case['csv']['drift']==old['cases'][name]['csv']['stop']
                and m['checks']['passed'] and 'wrong coupled clock or reconstruction' in m['wrong_profile'],
                'default history or policy rejection')
    require(len(cpus)==2 and all(len(v)==48 for v in cpus.values()),'default layout')


def audit(packet,study):
    prior = json.loads((BASE/'7e65652123/crossing.json').read_bytes())['runs']
    require(json.loads((BASE/'787eb7e4e3/volumes-summary.json').read_bytes())['decision']['face']['eligible'],
            'volume comparison missing')
    require(packet['source']==study.source and packet['files'][study.name+'-revision']==sha((study.source+'\n').encode())
            and all(sha((HERE/name).read_bytes())==packet['files'][name] for name in study.files)
            and sorted(packet['tests'])==study.tests, 'experiment or source changed')
    report = dict(source=study.source,binary=packet['binary'],job=packet['job'],preflight=packet['tests'],
                  runs={},time_refinement={})
    require(len(packet['cases'])==4 and (packet['stop'] or not packet['finish']), 'inventory')
    if study==LINEAR:
        reference_controls(packet)
        report['repeated_histories']=4
        report['wrong_profile_rejections']=4
    for phase in ['stop','finish'] if packet['stop'] else ['stop']:
        cpus = {}
        for rank,(n,steps,stop) in enumerate(CASES):
            name = f'{n}-{steps}'
            require(OLD[rank]==prior['sheet-'+name]['raw_energy_fraction'],'comparator changed')
            case = packet['cases'][name]
            m = stage(case,phase,rank,packet['binary'])
            used = cpus.setdefault(m['node'],set())
            require(len(set(m['cpus']))==24 and used.isdisjoint(m['cpus']), 'affinity')
            used.update(m['cpus'])
            entry = report['runs'].setdefault(name,{})
            text = case['csv']['stop']
            if phase=='finish' and rows_of(case['csv']['finish']):
                text=join(text,case['csv']['finish'])
            if rows_of(text):
                entry['thermal_bound']=thermal_bound(text,n)
                if study==LINEAR:
                    entry['entropy_warnings']=entropy_warnings(text,n)
            if m[phase+'_exit'] or (phase=='finish' and 'midpoint' in case['errors']):
                raw = rows_of(case['csv'][phase])
                entry[phase]=dict(passed=False,errors=case['errors'],
                                  last=int(raw[-1]['step']) if raw else None,
                                  last_a=raw[-1]['a'] if raw else None)
                continue
            check = validate(text,rank,phase=='finish')
            # The two libm implementations can round the cold sine map
            # differently. Both reductions must pass the same gates.
            require(check.keys()==m['checks'].keys() and check['passed']==m['checks']['passed']
                    and all(math.isclose(v,m['checks'][k],rel_tol=1e-13,abs_tol=1e-14)
                            for k,v in check.items()), 'measured balance differs')
            rows = rows_of(text)
            y = {k:np.array([r[k] for r in rows]) for k in rows[0]}
            sheet,gates=profile(y,n)
            require(abs(check['early_dm']-sheet['early_position_rms_cells'])<1e-10 and
                    abs(check['early_gas']-sheet['early_density_l1'])<1e-10,'independent cold map')
            if phase=='stop':
                require(set(m['stop_files'])=={'middle.chk','restart.chk'} and len(rows)==stop+1,
                        'segment boundaries')
            else:
                require('end.chk' in m['finish_files'],'missing final state')
                if steps==192:
                    gates['resume']=(m['midpoint_files']['end.chk']==m['finish_files']['end.chk']
                         and case['csv']['midpoint'].splitlines()[2:]==text.splitlines()[steps//2+2:])
                check.update(sheet=sheet,tests={k:bool(v) for k,v in gates.items()},
                             relative_to_old=check['peak']/OLD[rank])
                check['passed']=bool(check['passed'] and all(gates.values()))
            check['seconds']=m[phase+'_seconds']
            entry[phase]=check
        require(len(cpus)==2 and all(len(v)==48 for v in cpus.values()),'Newton layout')
    if packet['stop']:
        require(all(r['stop']['passed'] for r in report['runs'].values()),'failed stop gate')
    for n in (8,16):
        lo,hi = [report['runs'][f'{n}-{steps}'].get('finish',{}).get('sheet') for steps in (192,384)]
        if lo and hi and lo['first_reversal'] and hi['first_reversal']:
            change=lo['final_peak']/hi['final_peak']-1
            shift=lo['first_reversal']-hi['first_reversal']
            report['time_refinement'][str(n)] = dict(peak_change=change,shift=shift,
                                                     passed=abs(change)<.03 and abs(shift)<.02)
    report['passed']=bool(packet['finish'] and all(v['finish']['passed'] for v in report['runs'].values())
                     and len(report['time_refinement'])==2
                     and all(v['passed'] for v in report['time_refinement'].values()))
    return report


if __name__ == '__main__':
    args = sys.argv[1:]
    study = DRIFT
    if args[:1]==['--linear']:
        study,args = LINEAR,args[1:]
    STORE = BASE/study.source[:10]
    dest = STORE/(study.name+'.json.gz')
    saved = STORE/(study.name+'-summary.json')
    creating = bool(args)
    packet = (unpack(Path(args[0]),args[1],study) if creating else
              json.loads(gzip.decompress(dest.read_bytes())))
    summary=audit(packet,study)
    if creating:
        STORE.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(gzip.compress(json.dumps(packet,sort_keys=True,allow_nan=False).encode(),mtime=0))
        saved.write_text(json.dumps(summary,indent=2,allow_nan=False)+'\n')
    else:
        require(json.loads(saved.read_bytes())==summary,'changed summary')
    print('Passed',summary['passed'],summary['time_refinement'])
    for k,row in summary['runs'].items():
        for phase in ('stop','finish'):
            if phase in row:
                v=row[phase]
                print(k,phase,*(v.get(label) for label in ('passed','early_k','minimum_k','peak','errors')))
        if 'thermal_bound' in row:
            bound=row['thermal_bound']
            print(k,'last step',bound['last_step'],'thermal ratio',bound['last_ratio'])
    if not summary['passed']:
        raise SystemExit(1)
