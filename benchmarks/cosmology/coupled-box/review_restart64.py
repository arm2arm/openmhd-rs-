"""Pack the original files for the owner and check the independent midpoint runs."""
import gzip
import json
from pathlib import Path
import sys
import zipfile

from archive import HERE, ROOT, INTERVAL, read, require, sha
from resume64 import RESET, comparison, verify

STORE = ROOT/'7e65652123'
REPORT = STORE/'restart64.json'
PRIOR = read(STORE/'scale64.json')
HISTORIES = json.loads(gzip.decompress((STORE/'scale64.csv.json.gz').read_bytes()))


def check_spec(key, spec):
    r = PRIOR['runs'][key]
    b = PRIOR['build']
    require(PRIOR['passed'] and RESET == INTERVAL and
            spec == dict(case=key,source=b['source'],binary=b['binary'],threads=8,
                         config=r['config'],history=r['steps_sha256'],parent=r['workflow'],
                         midpoint=r['midpoint_sha256'],final=r['final_sha256'],
                         script=sha((HERE/'resume64.py').read_bytes()),
                         protocol=sha((HERE/'RESTART64.md').read_bytes()),
                         scriptref='e8de893ba558f36cbba3eede522df277da7e2c3d'),
            key+' plan')
    require(sha(HISTORIES[key].encode())==spec['history'],key+' history')


def bundle(root, target):
    """Only distribute fixed inputs. Never store workflow credentials or private logs."""
    body = gzip.decompress((root/'coupled-build/state/outputs/outputs/coupled.gz').read_bytes())
    require(sha(body)==PRIOR['build']['binary'], 'executable')
    files = {'coupled-box':body, 'RESTART64.md':(HERE/'RESTART64.md').read_bytes()}
    for key in PRIOR['runs']:
        folder = root/('c2-'+key)
        spec = read(root/('resume-'+key)/'stage/case.json')
        check_spec(key,spec)
        for part,label in [('middle','midpoint'),('end','final')]:
            data = (folder/(part+'.chk')).read_bytes()
            verify(data,spec['binary'],spec[label])
            files[key+'/'+part+'.chk'] = data
        files[key+'/original.csv'] = HISTORIES[key].encode()
        files[key+'/case.json'] = (root/('resume-'+key)/'stage/case.json').read_bytes()
        files[key+'/arguments.txt'] = ('--threads 8 '+' '.join(spec['config'])+'\n').encode()
    files['README.txt'] = (
        'OpenMHD-RS fixed 64^3 gas and particle controls, Linux x86-64\n'
        'Use the compatible original runtime. Keep these inputs unchanged.\n'
        'From the extracted folder check sha256sum -c SHA256SUMS first.\n'
        'The three subdirectories hold separate cases. See RESTART64.md.\n'
        'For example, in the original runtime use an empty output folder.\n\n'
        'chmod +x coupled-box\n'
        'base="$PWD"\n'
        'mkdir replay && cd replay || exit 1\n'
        '"$base/coupled-box" --threads 8 mode 64 128 8 0 --softening 0.015625 '
        'resume "$base/eps64-n64/middle.chk" > resumed.csv && '
        'cmp end.chk "$base/eps64-n64/end.chk"\n').encode()
    files['SHA256SUMS'] = ''.join(f'{sha(data)}  {name}\n' for name,data in sorted(files.items())).encode()
    prefix = 'openmhd-c2-7e65652123/'
    with zipfile.ZipFile(target,'x') as out:
        for name,data in sorted(files.items()):
            entry = zipfile.ZipInfo(prefix+name)
            entry.create_system = 3
            entry.external_attr = (0o100755 if name=='coupled-box' else 0o100644)<<16
            out.writestr(entry,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=2)
    with zipfile.ZipFile(target) as packed:
        require(packed.namelist()==[prefix+n for n in sorted(files)] and
                all(packed.read(prefix+n)==v for n,v in files.items()), 'archive round trip')
    print(target.name,len(files),'entries',target.stat().st_size,sha(target.read_bytes()))


def collect(root):
    sys.path.insert(0,str(HERE.parents[1]/'m2/c03/recovery'))
    from reduce import outputs
    result = {}
    for key in PRIOR['runs']:
        d = root/('resume-'+key)
        out,uid = outputs(d)
        record = read(out/'run.json')
        spec = record['spec']
        check_spec(key,spec)
        require(spec==read(d/'stage/case.json') and
                (d/'stage/original.csv').read_bytes()==HISTORIES[key].encode() and
                sha(gzip.decompress((d/'stage/coupled.gz').read_bytes()))==spec['binary'] and
                sha((d/'stage/case.py').read_bytes())==spec['script'],key+' stage')
        folder = root/('c2-'+key)
        middle = gzip.decompress((d/'stage/middle.chk.gz').read_bytes())
        verify(middle,spec['binary'],spec['midpoint'])
        require(middle==(folder/'middle.chk').read_bytes(),key+' middle')
        verify((folder/'end.chk').read_bytes(),spec['binary'],spec['final'])
        record.update(workflow=uid,trace=(out/'resumed.csv').read_text(),state_bytes=len(middle))
        result[key] = record
    return result


def audit(result):
    require(set(result)==set(PRIOR['runs']) and len({r['workflow'] for r in result.values()})==3
            and not {r['workflow'] for r in result.values()} & {r['workflow'] for r in PRIOR['runs'].values()},
            'independent resumes')
    for key,r in result.items():
        spec = r['spec']
        check_spec(key,spec)
        raw = r['trace'].encode()
        counts = comparison(HISTORIES[key].encode(),raw,int(spec['config'][3]))
        require(counts['midpoint'] and counts['tail'] and all(r[k]==v for k,v in counts.items())
                and r['end']==spec['final'] and r['resumed']==sha(raw)
                and r['state_bytes']==60817982 and 0<r['seconds']<4800,key+' mismatch')
        print(key,r['rows'],'continued rows, identical endpoint',round(r['seconds'],1),'s')


if __name__ == '__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--bundle':
        bundle(Path(sys.argv[2]),Path(sys.argv[3]))
    elif len(sys.argv)==2:
        rows = collect(Path(sys.argv[1]))
        audit(rows)
        REPORT.write_text(json.dumps(rows,allow_nan=False,indent=2)+'\n')
    elif len(sys.argv)==1:
        audit(read(REPORT))
    else:
        raise SystemExit('review_restart64.py [ROOT | --bundle ROOT OUTPUT.zip]')
