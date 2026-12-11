"""Retrieve and verify one Newton control, then run the pinned C03 endpoint review."""

import argparse
import gzip
import hashlib
import os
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
         'initial-words.sha256', 'verified-initial.sha256', 'outputs.sha256', 'finished.txt'}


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


def retrieve(variant, job, destination, campaign):
    folder = shlex.quote(f'{campaign}/endpoint-{variant}-{job}')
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
    checkpoint = destination / 'endpoint.ckpt'
    if checkpoint.is_file():
        rows = (destination / 'evolution.stderr').read_text().splitlines()
        receipts = [row.split() for row in rows if row.startswith('C03_CHECKPOINT ')]
        assert len(receipts) == 1, 'unique native checkpoint receipt'
        receipt = receipts[0]
        assert len(receipt) == 8 and int(receipt[5]) == checkpoint.stat().st_size
        assert receipt[6] == sha256(checkpoint), 'native checkpoint file matches its solver receipt'
        payload = checkpoint.read_bytes()
        assert hashlib.sha256(payload[:-32]).digest() == payload[-32:], 'native checkpoint seal'
    transfer.unlink()


def retrieve_unsealed(variant, job, destination, campaign):
    """Recover immutable partial artifacts after Slurm reports a terminal job."""
    folder = shlex.quote(f'{campaign}/endpoint-{variant}-{job}')
    names = (*sorted(FILES - {'outputs.sha256'}), 'trace.txt')
    available = ('for name in ' + ' '.join(names) +
                 '; do if test -f "$name"; then printf "%s\\n" "$name"; fi; done')
    change = f'cd {folder} && '
    files = newton(change + available, capture_output=True, text=True).stdout.split()
    assert files and all(name in {*FILES, 'trace.txt'} for name in files), files
    archive = shlex.join(['tar', '-cf', '-', *files])
    checksums = shlex.join(['sha256sum', *files])
    destination.mkdir(parents=True, exist_ok=True)
    manifest = destination / 'terminal-unsealed.sha256'
    manifest.write_bytes(newton(change + checksums, capture_output=True).stdout)
    transfer = destination / 'transfer.tar.part'
    with transfer.open('wb') as stream:
        newton(change + archive, stdout=stream)
    with tarfile.open(transfer) as bundle:
        for member in bundle:
            assert member.isfile() and member.name in files, member.name
            with bundle.extractfile(member) as source, (destination / member.name).open('wb') as target:
                shutil.copyfileobj(source, target)
    verify(destination, manifest.name)
    transfer.unlink()
    if not (destination / 'trace.txt').exists():
        (destination / 'trace.txt').touch()
    if not (destination / 'evolution.stderr').exists():
        (destination / 'evolution.stderr').touch()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('variant', choices=('weight-one', 'gas-van-leer'))
    parser.add_argument('job', type=int)
    parser.add_argument('destination', type=Path)
    for name in ('initial', 'baseline', 'ct32', 'ct64', 'ct128', 'ct64half'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--terminal-unsealed', action='store_true')
    parser.add_argument('--campaign', required=True)
    args = parser.parse_args()
    fetch = retrieve_unsealed if args.terminal_unsealed else retrieve
    fetch(args.variant, args.job, args.destination, campaign=args.campaign)
    subprocess.run([sys.executable, ROOT / 'review.py', args.initial, args.baseline,
                    args.ct32, args.ct64, args.ct128, args.ct64half,
                    args.destination / 'trace.txt', args.destination / 'evolution.stderr',
                    args.destination / 'review.json'], check=True)


if __name__ == '__main__':
    main()
