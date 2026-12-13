"""Pack or verify the scalar evidence. Native states remain on their run hosts."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2] / 'tests/reference/c2_coupled_box'
FIRST = '017de8dcdf'
SECOND = '7cb8b2f6f0'
MPI_BINARY = 'eef5ffbd833d402094b7faf50ada255d3ee9d2fee4ac214fccb23c0977529cef'
# These are step integrals/diagnostics. Restart samples precede the next interval.
INTERVAL = {'energy_defect', 'face_work', 'gas_work', 'mass_transport', 'cfl',
            'kick_residual', 'face_error', 'expansion_work'}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def pack(path, data):
    raw = json.dumps(data, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    path.write_bytes(gzip.compress(raw, mtime=0))


def trajectories(results):
    reports = [(FIRST, name) for name in ('amended', 'spacing', 'refinement')]
    reports.append((SECOND, 'report'))
    path = ROOT/'trajectories.json.gz'
    data = {} if results else json.loads(gzip.decompress(path.read_bytes()))
    uids = set()
    histories = {}
    for key, name in reports:
        report = read(ROOT/key/(name+'.json'))
        checks = read(ROOT/key/'checks.json')
        require(checks[key+'-coupled-build']['source'] == report['build']['source'], key)
        for label, run in report['runs'].items():
            require(run['workflow'] not in uids, 'duplicate workflow')
            uids.add(run['workflow'])
            if results:
                raw = (results/key/('c2-'+label)/'state/outputs/steps.csv').read_bytes()
                require(sha(raw) == run['steps_sha256'], label)
                data.setdefault(label, raw.decode())
            require(sha(data[label].encode()) == run['steps_sha256'], label+' history')
            rows = [{k: float(v) for k, v in r.items()}
                    for r in csv.DictReader(io.StringIO(data[label]))]
            require(len(rows) == int(run['config'][3])+1, label+' length')
            for i, row in enumerate(rows):
                require(row['step'] == i and all(map(math.isfinite, row.values())), label)
            require(max(r['groups'] for r in rows) == run['peak_groups'], label+' groups')
            require(math.fsum(r['gas_work'] for r in rows) -
                    math.fsum(r['face_work'] for r in rows) == run['face_mismatch'], label+' work')
            if 'growth' in run:
                for i, species in enumerate(('gas', 'dm')):
                    def magnitude(row):
                        return math.hypot(row[species+'_cos'], row[species+'_sin'])
                    ratio = magnitude(rows[-1])/magnitude(rows[0])
                    require(abs(ratio-run['growth'][i]) < 2e-14, label+' amplitude')
            histories[label] = rows
    require(len(uids) == 46 and len(histories) == 29 and set(histories) == set(data), 'inventory')
    if results:
        pack(path, data)
    print(len(uids), 'REANA workflows,', len(data), 'distinct histories, 17 identical repeats')
    return histories


def mpi(data, case, ref):
    source = read(ROOT/SECOND/'report.json')['build']['source']
    require(data['source'] == source and data['binary'] == MPI_BINARY, 'MPI build')
    require(data['driver'] == sha((HERE/'slurm/check-coupled.py').read_bytes()) and
            data['launcher'] == sha((HERE.parent/'planar-gas/slurm/affinity.py').read_bytes()),
            'MPI driver')
    require(data['case'] == [case, '8', '32', '8', '0'], 'MPI case')
    layouts = [('serial',1,1,0), ('two',2,1,0), ('four',4,1,0), ('resume-four',4,1,4),
               ('full',96,1,0), ('hybrid',8,12,0), ('resume-hybrid',8,12,4)]
    require(len(data['runs']) == len(layouts), 'MPI layout count')
    peak = [0., 0.]
    worst = 0.
    for run, layout in zip(data['runs'], layouts):
        label, ranks, threads, start = layout
        require(layout == tuple(run[k] for k in ('name','ranks','threads','start')), label)
        rows = run['rows']
        require(len(rows) == len(ref)-start, label+' rows')
        for index, row in enumerate(rows):
            reference = ref[start+index]
            require(row.keys() == reference.keys() and all(map(math.isfinite, row.values())), label)
            for k, value in row.items():
                target = 0 if start and not index and k in INTERVAL else reference[k]
                worst = max(worst, abs(value-target))
                require(abs(value-target) < 1e-10, f'{case} {label} {index} {k}')
        if label == 'serial':
            continue
        records = run['records']
        require([r['rank'] for r in records] == list(range(ranks)), label+' ranks')
        require(all(r['work'] > 0 and r['received'] > 0 for r in records), label+' work')
        require(sum(r['work'] for r in records) == 6*512*(8-start), label+' faces')
        require(sum(r['pairs'] for r in records) == sum(r['covered'] for r in rows), label+' pairs')
        names = {'end.chk'} if start else {'middle.chk','end.chk'}
        require(set(run['differences']) == names, label+' comparisons')
        for errors in run['differences'].values():
            require(len(errors) == 2 and all(0 <= v < 1e-10 for v in errors), label+' states')
            peak = list(map(max, peak, errors))
    print(case, 'Slurm', data['job'], 'max state differences', peak, 'max CSV difference', worst)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pack', type=Path, help='local REANA result directory')
    parser.add_argument('--import-mpi', type=Path, nargs='+', help='Slurm measurements.json files')
    args = parser.parse_args()
    histories = trajectories(args.pack)
    for case in ('offset', 'mode'):
        path = ROOT/SECOND/f'mpi-{case}.json.gz'
        if args.import_mpi:
            (data,) = [d for d in map(read, args.import_mpi) if d['case'][0] == case]
            mpi(data, case, histories[case])
            pack(path, data)
        else:
            mpi(json.loads(gzip.decompress(path.read_bytes())), case, histories[case])
