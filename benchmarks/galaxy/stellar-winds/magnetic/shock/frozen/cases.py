"""Stage the paired collision and sheet jobs, or verify downloaded evidence."""

import argparse
import lzma
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
from prepare import FLAGS, IMAGE_SHA, PREFIX, prepare, script, sha
from convergence import require

BINARY = '5211acc52b58f43314a245b0f13d9e11c38439b95cffe7449fd44cade3c3e7a0'
FIRST = '6215ac77780c1a52df14a6bb78acb134cf9e028f1650ad23b824d4bc579a7252'
CONTROLS = {
    'jump': 'convergence::check_perpendicular_jump_in_shock_frame',
    'energy': 'the_energy_of_gas_and_field_is_conserved',
    'passive': 'frozen::the_passive_tracer_preserves_a_heated_restart',
}
CASES = ('heat-96', 'heat-192', 'force-192', 'long-192', 'sheet-12')
GROUPS = {'controls': 'msf-cc2fc201c', 'profiles': 'msf-c2fc201c'}


def commands(phase):
    if phase == 'controls':
        for name, test in CONTROLS.items():
            yield name, f'{FLAGS} {PREFIX}{test}'
    elif phase == 'profiles':
        for case in CASES:
            for branch in ('full', 'skip'):
                settings = f'env FROZEN_CASE={case} FROZEN_BRANCH={branch}'
                yield f'{case}-{branch}', f'{settings} {FLAGS} --ignored {PREFIX}frozen::trial'
    else:
        raise ValueError(phase)


def archive(label):
    return HERE / 'rows' / (label + ('.txt' if label in ("jump", "energy") else '.txt.xz'))


def packet(path, group, label, cmd, binary, duplicate=None):
    """Read original output, or reconstitute a duplicate with its own libtest timing."""
    data = path.read_bytes()
    if path.suffix == '.xz':
        data = lzma.decompress(data)
    name, checksum, log = data.split(b'\n', 2)
    require(name.decode() == f'om26-{group}-{label}.1', label + ' workflow')
    require(checksum.decode() == sha(script(cmd, binary).encode()) + '  execute.sh', label + ' script')
    body, receipt = log.split(b'--- REANA receipt ---\n')
    if duplicate is not None:
        marker = b'test result: ok. '
        require(body.startswith(b'= rerun through ' + marker), label + ' duplicate footer')
        body = duplicate.split(marker)[0] + marker + body.split(marker)[1]
    failure = binary == FIRST and label.startswith('sheet')
    expected = 'status 101' if failure else 'status 0'
    lines = receipt.decode().splitlines()
    require(lines[-4] == binary + '  solver' and lines[-2:] == [expected, sha(body) + '  progress'],
            label + ' receipt')
    head = f'\nrunning 1 test\ntest {cmd.split()[-1]} ... '
    text = body.decode()
    require(text.startswith(head), label + ' entry point')
    if failure:
        require('assertion failed: s.time <= target' in text and '0 passed; 1 failed;' in text,
                label + ' original failure')
    else:
        require(text.count('test result: ok. 1 passed; 0 failed; 0 ignored;') == 1, label + ' test')
    if label == 'passive':
        count = 1 if binary == FIRST else 2
        require(text.count('REPLAY ') == count and '\nHEAT ' in text, 'empty observer control')
    return body, text[len(head):]


def receipts(partial=False):
    """Verify both campaigns before comparing the recorded numerical measurements."""
    runs = {}
    for phase, group in GROUPS.items():
        old = 'msf-c35afeae3' if phase == 'controls' else 'msf-35afeae3'
        for label, cmd in commands(phase):
            path = archive(label)
            if partial and phase == 'profiles' and not path.is_file():
                continue
            body, text = packet(path, group, label, cmd, BINARY)
            first = path.parent / 'first'
            if phase == 'profiles' and not label.startswith('sheet'):
                packet(first / (label + '.txt'), old, label, cmd, FIRST, duplicate=body)
            else:
                _, earlier = packet(first / path.name, old, label, cmd, FIRST)
                if label.startswith('sheet'):
                    require(text.startswith(earlier.split("\n\nthread ")[0] + "\n"), 'sheet prefix')
            if phase == 'profiles':
                runs[label] = text
    return runs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['receipts', *GROUPS])
    parser.add_argument('binary', type=Path, nargs='?')
    parser.add_argument('directory', type=Path, nargs='?')
    args = parser.parse_args()
    if args.action == 'receipts':
        print(f'Verified {len(CONTROLS)} controls and {len(receipts())} profiles for {BINARY}')
        print('Verified 13 earlier receipts including the two recorded sheet failures')
    elif args.binary and args.directory:
        prepare(args.action, args.binary.read_bytes(), args.directory, matrix=commands)
    else:
        parser.error('Staging requires a binary and a new directory')
