"""Portable integrity check of scale, first crossing and rejected work experiments."""
import csv
import gzip
import json
import math
from archive import HERE, ROOT, measured_rows, read, require, sha
from crossing import CASES_CROSS, RESTART_CROSS
from face_work import WORK, RESUME
from scale64 import CASES64, REPEATS
from work_spacing import VARIANTS

SCALE = ROOT/'7e65652123'
FORCE = ROOT/'787eb7e4e3'


def series(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def check_run(config, run, text, key, restart, failed):
    require(run['config'] == list(map(str,config)), key+' arguments')
    if failed:
        require(run['status'] == 'failed' and run['checks'] == {'complete':False}
                and 'positive density and pressure' in run['error']
                and sha(text.encode()) == run['steps_sha256'], key+' rejection')
        rows = [{k:float(v) for k,v in row.items()} for row in csv.DictReader(text.splitlines())]
        require(0 < len(rows)-1 == run['last_step'] < config[3]
                and rows[-1]['a'] == run['last_a']
                and rows[-1]['min_p'] == run['min_pressure'], key+' truncation')
    else:
        require(all(run['checks'].values()) and 'status' not in run, key+' registered checks')
        rows = measured_rows(text,key,run)
        if restart:
            require(run['restart'] == dict(threads=1, end=run['final_sha256'], equal_rows=True,
                    count=config[3]-config[3]//2), key+' resume')
    for j,row in enumerate(rows):
        require(row['step'] == j and all(map(math.isfinite,row.values()))
                and min(row['min_rho'],row['min_p']) > 0 and 0 <= row['cfl'] <= 1, key+' state')
    if config[0] == 'crossing':
        require(all(abs(row['a']-.25*2.5**(j/config[3])) < 1e-14 for j,row in enumerate(rows)),
                key+' sheet time')
        n = config[1]
        k0 = min(rows[0][f'entropy_{i}'] for i in range(n))
        last = rows[-1]
        if failed:
            ratio = math.fsum(last[f'pressure_{i}'] for i in range(n)) / (
                k0*math.fsum(last[f'rho_{i}']**(5/3) for i in range(n)))
            require(abs(ratio-run['thermal_over_bound']) < 1e-13, key+' pressure sum')
        else:
            mid = n//2
            gap = [r[f'dm_x_{mid+1}']-r[f'dm_x_{mid-1}'] for r in rows]
            i = next(i for i in range(len(rows)-1) if gap[i] > 0 >= gap[i+1])
            fold = rows[i]['a']+(rows[i+1]['a']-rows[i]['a'])*gap[i]/(gap[i]-gap[i+1])
            entropy = lambda r: r[f'entropy_{mid-1}']+r[f'entropy_{mid}']
            require(abs(fold-run['sheet']['first_reversal']) < 1e-13 and
                    abs(entropy(last)/entropy(rows[0])-run['sheet']['final_entropy_ratio']) < 1e-13,
                    key+' crossing')
    if 'work_l1' in run:
        require(math.fsum(abs(r['gas_work']-r['face_work']) for r in rows) == run['work_l1'],
                key+' work')
    if 'signed_error' in run:
        errors = [g/t-1 for g,t in zip(run['growth'],run['target'])]
        require(errors == run['signed_error'] and max(map(abs,errors)) < .02, key+' growth')


def audit():
    prior = read(ROOT/'b6d8eb52f5/softening.json')
    baseline = read(SCALE/'crossing.json')
    releases = {}
    seen = set()
    for folder,name,configs,restart,protocol,driver in (
        (SCALE,'repeats32',REPEATS,(), 'SCALE64.md','scale64.py'),
        (SCALE,'scale64',CASES64,(), 'SCALE64.md','scale64.py'),
        (SCALE,'crossing',CASES_CROSS,RESTART_CROSS,'CROSSING.md','run_case.py'),
        (FORCE,'work',WORK,RESUME,'FACE_WORK.md','run_case.py'),
        (FORCE,'work-spacing',VARIANTS,(),'WORK_SPACING.md','run_case.py')):
        report = read(folder/(name+'.json'))
        build = report['build']
        release = read(folder/'checks.json')[folder.name+'-coupled-build']
        require(build['source'] == release['source'] and build['source'].startswith(folder.name)
                and build['parent'] == release['workflow'] and build['script'] == sha((HERE/driver).read_bytes())
                and build['protocol'] == sha((HERE/protocol).read_bytes()), name+' release')
        releases.setdefault(folder,build['binary'])
        require(releases[folder] == build['binary'] and set(configs) == set(report['runs']),name+' cases')
        if name == 'repeats32':
            data = series(ROOT/'b6d8eb52f5/softening.csv.json.gz')
            require(report['original_binary'] == prior['build']['binary'] != build['binary']
                    and report['comparison'] == sha((HERE/'CHECKPOINTS.md').read_bytes()), 'checkpoint protocol')
        else:
            data = series(folder/(name+'.csv.json.gz'))
            require(set(configs)==set(data),name+' histories')
        if folder == FORCE:
            script,source = (('face_work.py',SCALE/'crossing.json') if name=='work'
                             else ('work_spacing.py',FORCE/'work.json'))
            require(sha((HERE/script).read_bytes()) == build['experiment']
                    and report['baseline'] == sha(source.read_bytes()),name+' parent')
        if 'crossing' in build:
            require(build['crossing'] == sha((HERE/'crossing.py').read_bytes()),name+' profile')
        failed = 0
        for key,config in configs.items():
            r = report['runs'][key]
            require(r['workflow'] not in seen,'duplicate trajectory')
            seen.add(r['workflow'])
            rejected = key.startswith('face-sheet-')
            failed += int(rejected)
            check_run(config,r,data[key],key,key in restart,rejected)
            if name == 'repeats32':
                for part,field in [('middle','midpoint_sha256'),('end','final_sha256')]:
                    proof = r[part+'_proof']
                    require(proof['original_file'] == prior['runs'][key][field]
                            and proof['original_file'] != r[field] and proof['compared_bytes'] > 0
                            and proof['state_sha256'] == proof['original_state_sha256'],key+' state')
            if name == 'work' and key.startswith('old-'):
                require(r['steps_sha256']==baseline['runs'][key[4:]]['steps_sha256'],key+' default')
        if name == 'scale64':
            a,b = [report['runs'][k]['growth'] for k in ('eps32-n64','eps32-n64-half')]
            changes = [u/v-1 for u,v in zip(a,b)]
            require(changes == report['step_change'] and max(map(abs,changes)) < .001,'time refinement')
        if name == 'work-spacing':
            require(report['completed_both_sizes_and_sources']=={'8':False,'16':False,'32':False},
                    'smoothing verdict')
        else:
            require(report['passed'] == (failed == 0),name+' decision')
        print(name, len(configs)-failed, 'complete,', failed, 'rejected')
    require(len(seen)==29 and len(set(releases.values()))==2,'workflow inventory')


if __name__ == '__main__':
    audit()
