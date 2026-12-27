"""Fixed-state TSC captures at three mesh phases. See PROTOCOL.md."""

import argparse
import gzip
import json
from pathlib import Path
import subprocess

from softening_case import BINARY, REVISION, SIZE, SOURCE, arguments, sha


SHIFTS = {'origin': ('0', '0', '0'), 'whole': ('1', '-2', '3'), 'half': ('0.5',) * 3}
SIDES = (128, 256, 512)
CASES = {f'{side}-{name}': (side, shift) for side in SIDES for name, shift in SHIFTS.items()
         if (side, name) != (512, 'origin')}


def command(key):
    side, shift = CASES[key]
    args = arguments('eps010')
    args[8] = str(side)
    args[-3:] = shift
    return args


def run(key):
    initial = Path('initial.csv')
    if initial.stat().st_size != SIZE or sha(initial.read_bytes()) != SOURCE:
        raise ValueError('wrong late state')
    if sha(Path('solver').read_bytes()) != BINARY:
        raise ValueError('wrong solver')
    args = command(key)
    raw = subprocess.run(args, stdout=subprocess.PIPE, timeout=900, check=True).stdout
    if not raw.startswith(b'id,mass,x,y,z,gx,gy,gz\n') or raw.count(b'\n') != 1 + 64**3:
        raise ValueError('incomplete native table')
    packet = gzip.compress(raw, compresslevel=2, mtime=0)
    with Path('forces.csv.gz').open('xb') as stream:
        stream.write(packet)
    print(json.dumps(dict(case=key, revision=REVISION, command=args, initial=SOURCE,
                          binary=BINARY, raw=sha(raw), packet=sha(packet)), sort_keys=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=CASES)
    run(parser.parse_args().case)
