"""Stage the crossed curl measurements, or verify downloaded evidence."""

import argparse
import lzma
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
from prepare import FLAGS, IMAGE_SHA, PREFIX, prepare, script, sha
from convergence import require

BINARY = 'd04f27712df61cbd185f7fba738df161afc061a3249fd9f05a4f6bb5ef852eaf'
CONTROLS = {
    'jump': 'convergence::check_perpendicular_jump_in_shock_frame',
    'energy': 'the_energy_of_gas_and_field_is_conserved',
    'passive': 'frozen::the_passive_tracer_preserves_a_heated_restart',
    'stationary': 'split::stationary_samples_and_curls_agree',
}
CASES = ('heat-96', 'heat-192', 'force-192', 'long-192', 'sheet-12', 'smooth-8', 'smooth-16')
GROUPS = {'controls': 'msx-c69a55f9b', 'profiles': 'msx-69a55f9b'}


def commands(phase):
    if phase == 'controls':
        for name, test in CONTROLS.items():
            yield name, f'{FLAGS} {PREFIX}{test}'
    elif phase == 'profiles':
        for case in CASES:
            yield case, f'env SPLIT_CASE={case} {FLAGS} --ignored {PREFIX}split::compare'
    else:
        raise ValueError(phase)


def archive(label):
    return HERE / 'rows' / (label + ('.txt' if label in ("jump", "energy", "stationary") else '.txt.xz'))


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
                require(text.count('REPLAY ') == 2 and '\nHEAT ' in text, 'empty observer control')
            if label == 'stationary':
                require('CONSTANT ' in text and 'MAP 8 0.' in text, 'empty stationary control')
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
