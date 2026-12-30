"""Stage the paired collision and sheet jobs, or verify downloaded evidence."""

import argparse
import lzma
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from prepare import FLAGS, IMAGE_SHA, PREFIX, prepare, script, sha
from convergence import require

BINARY = '587f73d44469b6b5bed982220bd4c06773b33ee43dad06c72242e3ff2f597edf'
CONTROLS = {
    'jump': 'convergence::check_perpendicular_jump_in_shock_frame',
    'energy': 'the_energy_of_gas_and_field_is_conserved',
    'passive': 'stages::observing_preserves_the_evolution',
}
CASES = {'box': (96, 192), 'long': (96, 192), 'sheet': (12, 24)}
GROUPS = {'controls': 'mst-c1202c2bb', 'profiles': 'mst-1202c2bb'}


def commands(phase):
    if phase == 'controls':
        for name, test in CONTROLS.items():
            yield name, f'{FLAGS} {PREFIX}{test}'
    elif phase == 'profiles':
        for case, sizes in CASES.items():
            for mode in ('heat', 'force'):
                for n in sizes:
                    settings = f'env STAGE_CASE={case} STAGE_MODE={mode} STAGE_N={n}'
                    yield f'{case}-{mode}-{n}', f'{settings} {FLAGS} --ignored {PREFIX}stages::substeps'
    else:
        raise ValueError(phase)


def archive(label):
    return HERE / 'rows' / (label + ('.txt' if label in CONTROLS else '.txt.xz'))


def receipts(partial=False):
    """Check all immutable submissions before comparing numerical measurements."""
    runs = {}
    for phase, group in GROUPS.items():
        for label, cmd in commands(phase):
            path = archive(label)
            if partial and phase == 'profiles' and not path.is_file():
                continue
            data = path.read_bytes()
            if path.suffix == '.xz':
                data = lzma.decompress(data)
            name, checksum, log = data.split(b'\n', 2)
            require(name.decode() == f'om26-{group}-{label}.1', label + ' workflow')
            require(checksum.decode() == sha(script(cmd, BINARY).encode()) + '  execute.sh', label + ' script')
            body, receipt = log.split(b'--- REANA receipt ---\n')
            lines = receipt.decode().splitlines()
            require(lines[-4] == BINARY + '  solver' and lines[-2:] == ['status 0', sha(body) + '  progress'],
                    label + ' receipt')
            head = f'\nrunning 1 test\ntest {cmd.split()[-1]} ... '
            text = body.decode()
            require(text.startswith(head) and text.count('test result: ok. 1 passed; 0 failed; 0 ignored;') == 1,
                    label + ' test')
            if label == 'passive':
                require('STEP ' in text and '\nHEAT ' in text, 'empty observer control')
            if phase == 'profiles':
                runs[label] = text[len(head):]
    return runs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['receipts', *GROUPS])
    parser.add_argument('binary', type=Path, nargs='?')
    parser.add_argument('directory', type=Path, nargs='?')
    args = parser.parse_args()
    if args.action == 'receipts':
        print(f'Verified {len(CONTROLS)} controls and {len(receipts())} profile receipts for {BINARY}')
    elif args.binary and args.directory:
        prepare(args.action, args.binary.read_bytes(), args.directory, matrix=commands)
    else:
        parser.error('Staging requires a binary and a new directory')
