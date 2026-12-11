"""Retrieve and verify one Newton control, then run the pinned C03 endpoint review."""

import argparse
import gzip
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parent
FILES = {'execution.txt', 'solver-started.txt', 'solver-exit.txt', 'evolution.stderr', 'trace.txt.gz',
         'native-trace.sha256', 'diagnostics.txt', 'resources.json', 'endpoint.ckpt', 'initial-match.txt',
         'initial-words.sha256', 'outputs.sha256', 'finished.txt'}


REMOTE = os.environ['OPENMHD_CAMPAIGN_DIR']

def newton(command, **kwargs):
    host = os.environ['OPENMHD_CLUSTER_HOST']
    return subprocess.run(['ssh', '-o', 'BatchMode=yes', '--', host, command], check=True, **kwargs)


def sha256(path):
    hasher = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            hasher.update(block)
    return hasher.hexdigest()


def verify(destination, manifest):
    for line in (destination / manifest).read_text().splitlines():
        expected, name = line.split()
        assert Path(name).name == name and sha256(destination / name) == expected, name


def retrieve(variant, job, destination):
    folder = shlex.quote(f'{REMOTE}/endpoint-{variant}-{job}')
    command = (f'cd {folder} && test -s finished.txt && test -s outputs.sha256 && '
               'tar -cf - finished.txt outputs.sha256 $(awk \'{print $2}\' outputs.sha256)')
    destination.mkdir(parents=True, exist_ok=True)
    transfer = destination / 'transfer.tar.part'
    with transfer.open('wb') as stream:
        newton(command, stdout=stream)
    with tarfile.open(transfer) as bundle:
        for member in bundle:
            assert member.isfile() and member.name in FILES, member.name
            with bundle.extractfile(member) as source, (destination / member.name).open('wb') as target:
                shutil.copyfileobj(source, target)
    verify(destination, 'outputs.sha256')
    with gzip.open(destination / 'trace.txt.gz', 'rb') as src, (destination / 'trace.txt').open('wb') as dst:
        shutil.copyfileobj(src, dst)
    verify(destination, 'native-trace.sha256')
    transfer.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('variant', choices=('weight-one', 'gas-van-leer'))
    parser.add_argument('job', type=int)
    parser.add_argument('destination', type=Path)
    for name in ('initial', 'baseline', 'ct32', 'ct64', 'ct128', 'ct64half'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    retrieve(args.variant, args.job, args.destination)
    subprocess.run([sys.executable, ROOT / 'review.py', args.initial, args.baseline,
                    args.ct32, args.ct64, args.ct128, args.ct64half,
                    args.destination / 'trace.txt', args.destination / 'evolution.stderr',
                    args.destination / 'review.json'], check=True)


if __name__ == '__main__':
    main()
