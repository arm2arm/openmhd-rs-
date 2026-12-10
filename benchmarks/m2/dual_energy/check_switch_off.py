"""Compare release output from the frozen base and candidate on the same Mac.

Use the C03 phase-0 PYTHONPATH. Build both sets of executables with the same
Rust toolchain and features, and generate the two 8^3 F02 target tables first.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile

from evolution_inputs import DOMAIN, catalog_rows, velocity_words
from fixed_mesh import build_catalog


ROOT = Path(__file__).resolve().parents[3]
FREEZE = Path(__file__).with_name('freeze_v1.json')
PHASE0 = ROOT / 'tests/reference/m2c_c03_initial/c03-campaign-20261208-a02/evidence.tar.gz'


def pin(contents):
    return hashlib.sha256(contents).hexdigest()


def native_run(program, args, folder):
    folder.mkdir()
    result = subprocess.run([program, *args], cwd=folder, capture_output=True)
    (folder / 'stdout').write_bytes(result.stdout)
    (folder / 'stderr').write_bytes(result.stderr)
    return dict(returncode=result.returncode, argv=[str(program), *args],
                stdout=pin(result.stdout), stderr=pin(result.stderr))


def compare_native(programs, args, folder):
    records = {label: native_run(program, args, folder / label) for label, program in programs.items()}
    base, candidate = records['base'], records['candidate']
    return dict(records=records, passed=base['returncode'] == candidate['returncode'] == 0
                and all(base[k] == candidate[k] for k in ('stdout', 'stderr')))


def c02_catalog(case):
    n, motion = case['n'], case['motion']
    fixed = build_catalog(n, 'regular')
    data = DOMAIN + b''.join(prefix + b' ' + velocity_words(motion, point) + b' 0\n'
                             for prefix, point, _ in catalog_rows(fixed, n))
    if pin(data) != case['catalog_sha256']:
        raise ValueError(f'C02 catalog does not match archived pin: {case}')
    return data


def compare_c02(programs, case, folder):
    catalog = folder / 'catalog.txt'
    catalog.write_bytes(c02_catalog(case))
    args = [str(catalog) if a == 'catalog.txt' else a for a in case['args']]
    result = compare_native(programs, args, folder)
    result['catalog_sha256'] = case['catalog_sha256']
    return result


def compare_controls(programs, targets, folder):
    script = ROOT / 'benchmarks/m2/c03/check_projected_controls.py'
    records = {label: native_run(sys.executable, [str(script), str(driver), str(targets)], folder / label)
               for label, driver in programs.items()}
    if any(item['returncode'] for item in records.values()):
        return dict(records=records, passed=False)
    reports = {label: json.loads((folder / label / 'stdout').read_text()) for label in programs}
    signatures = {}
    for label, report in reports.items():
        signatures[label] = [(r['fixture'], r['motion'], r['initial'], r['trace']) for r in report['records']]
    return dict(records=records, cases=len(signatures['base']),
                passed=all(d['passed'] for d in reports.values()) and signatures['base'] == signatures['candidate'])


def compare_m1(programs, flags, case, params, folder):
    records = {}
    for label, program in programs.items():
        data = folder / label / 'data'
        args = ['--case', case, '--n', str(params['n']), '--time', str(params['time']),
                '--threads', '1', '--trace-diagnostics', '--output', 'data', *flags]
        records[label] = native_run(program, args, data.parent)
        files = {p.name: pin(p.read_bytes()) for p in data.iterdir() if p.is_file()} if data.exists() else {}
        records[label]['timing_sha256'] = files.pop('timing.json', None)
        records[label]['scientific_files'] = files
        # Native logs also record the independently measured mesh-build time.
        stdout = (data.parent / 'stdout').read_bytes().splitlines(keepends=True)
        records[label]['stdout_without_mesh_time'] = pin(b''.join(
            row for row in stdout if not row.startswith(b'mesh ready: ')))
    base, candidate = records['base'], records['candidate']
    return dict(records=records, passed=base['returncode'] == candidate['returncode'] == 0
                and 'final.csv' in base['scientific_files'] and all(
                    base[k] == candidate[k] for k in ('stdout_without_mesh_time', 'stderr', 'scientific_files')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base_release', type=Path)
    parser.add_argument('candidate_release', type=Path)
    parser.add_argument('targets', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--jobs', type=int, default=3)
    args = parser.parse_args()
    bases = {'base': args.base_release.resolve(strict=True), 'candidate': args.candidate_release.resolve(strict=True)}
    c03, c02, m1 = ({k: folder / binary for k, folder in bases.items()}
                   for binary in ('examples/m2c-c03-initial', 'examples/m2c-alfven', 'vector-potential'))
    frozen = json.loads(FREEZE.read_text())
    matrix = frozen['switch_off_identity']
    c03_params = matrix['c03']
    targets, output = args.targets.resolve(strict=True), args.output.resolve()
    output.mkdir()
    report = dict(freeze_sha256=pin(FREEZE.read_bytes()), cases={},
                  binary_sha256={k: {p.name: pin(p.read_bytes()) for p in (c03[k], c02[k], m1[k])} for k in bases})
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        tasks = {}
        for fixture, end in c03_params['fixtures_and_endpoints'].items():
            target = []
            if ':' in fixture:
                field = fixture.split(':')[1]
                target = ['--targets', str(targets / f'{field}-8/targets.txt')]
            for motion in c03_params['motions']:
                case = f'c03-{fixture}-{motion}'
                folder = output / case
                folder.mkdir()
                cmd = ['--projected-initial-v1', *target, 'evolve', fixture, str(c03_params['n']),
                       str(c03_params['threads']), motion, str(end), str(c03_params['cap_count'])]
                tasks[case] = pool.submit(compare_native, c03, cmd, folder)
        control_dir = output / 'projected-controls'
        control_dir.mkdir()
        tasks['projected-controls'] = pool.submit(compare_controls, c03, targets, control_dir)
        with tarfile.open(PHASE0) as archive:
            for member in archive:
                if member.name.startswith('phase0-1/identity/') and member.name.endswith('/case.json'):
                    case = json.load(archive.extractfile(member))
                    label = 'c02-' + member.name.split('/')[-2]
                    folder = output / label
                    folder.mkdir()
                    tasks[label] = pool.submit(compare_c02, c02, case, folder)
        flags = frozen['m1_brio_wu']['candidate_argv']
        m1_params = matrix['m1']
        for case in m1_params['candidate_cases']:
            label = 'm1-' + case
            folder = output / label
            folder.mkdir()
            tasks[label] = pool.submit(compare_m1, m1, flags, case, m1_params, folder)
        folder = output / 'm1-default'
        folder.mkdir()
        tasks['m1-default'] = pool.submit(compare_m1, m1, [], m1_params['default_profile_case'], m1_params, folder)
        for label, task in tasks.items():
            try:
                report['cases'][label] = task.result()
            except (OSError, ValueError) as error:
                report['cases'][label] = dict(passed=False, error=str(error))
            print(label, report['cases'][label]['passed'], flush=True)
    report['passed'] = all(record['passed'] for record in report['cases'].values())
    (output / 'review.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
