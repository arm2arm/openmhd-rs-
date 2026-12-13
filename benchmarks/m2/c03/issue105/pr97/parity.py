"""Verify native stage/state bytes and rebind a pinned archive for diagnostic replay."""

import argparse
import hashlib
import json
from pathlib import Path
import statistics
import struct

ARCHIVED_EXECUTABLE = 'a0a0370d3d9fa7a3065bc392d4bfe9df5238cf40c1e37709a7d834119f0057b4'
FORMAT = 0x4D32_4333_0000_000B
PLAN = json.loads(Path(__file__).with_name('freeze.json').read_text())


def sealed(path, executable):
    body = path.read_bytes()
    layout = struct.unpack_from('<16sQQQQQ', body)
    assert layout == (b'OPENMHD-RESTART\0', FORMAT, len(body) - 64,
                      0x4D32_4333_0000_0005, 0x4D32_4333_0000_0001, 0), path
    assert hashlib.sha256(body[:-32]).digest() == body[-32:], path
    slen, _, elen, binary = struct.unpack_from('<Q32sQ32s', body, 56)
    assert (slen, elen, binary.hex()) == (32, 32, executable), path
    return body


def digest_file(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def rebind(args):
    old = sealed(args.archive, ARCHIVED_EXECUTABLE)
    assert hashlib.sha256(old).hexdigest() == PLAN['evolved_archive']['checkpoint_sha256']
    fresh = sealed(args.fresh, digest_file(args.driver))
    rebound = old[:56] + fresh[56:136] + old[136:-32]
    with args.output.open('xb') as stream:
        stream.write(rebound)
        stream.write(hashlib.sha256(rebound).digest())


def checkpoint_pair(old, new, old_binary, new_binary):
    before, after = sealed(old, old_binary), sealed(new, new_binary)
    assert len(before) == len(after) and before[:56] == after[:56]
    assert before[136:-32] == after[136:-32], f'{old} differs from {new} in scientific checkpoint data'
    return hashlib.sha256(after[136:-32]).hexdigest()


def ledger(path):
    lines = path.read_bytes().splitlines()
    timing = [float(line.split()[2]) for line in lines if line.startswith(b'STEP_WALL ')]
    return timing, [line for line in lines if not line.startswith(b'STEP_WALL ')]


def compare(args):
    root = args.results
    binary = {k: digest_file(path) for k, path in (('control', args.original), ('pr97', args.optimized))}
    native_pins = args.native / 'binary.sha256'
    native_binary = native_pins.read_text().split()[0]
    assert native_binary == PLAN['original_binary_sha256']
    native = args.native / 'qualified' / args.variant
    native_stem = 'baseline32' if args.variant == 'baseline' else f'{args.variant}-32'
    rows = {}
    for phase in ('fresh', 'evolved', 'native-face-audit'):
        a, b = [root / f'{phase}-{k}' for k in ('control', 'pr97')]
        native_a, native_b = a.with_suffix('.trace').read_bytes(), b.with_suffix('.trace').read_bytes()
        assert native_a == native_b, f'{phase}: exact scientific stdout mismatch'
        states = [digest_file(prefix.with_suffix('.state')) for prefix in (a, b)]
        assert states[0] == states[1], f'{phase}: exact terminal gas, A, phi and B words differ'
        physical = checkpoint_pair(a.with_suffix('.ckpt'), b.with_suffix('.ckpt'), binary['control'], binary['pr97'])
        timing = [ledger(prefix.with_suffix('.diagnostics')) for prefix in (a, b)]
        assert timing[0][1] == timing[1][1], f'{phase}: exact stage ledger mismatch'
        expected = 8 if phase == 'evolved' else 2 if phase == 'native-face-audit' else 4
        assert [len(row[0]) for row in timing] == [expected] * 2
        assert native_b.count(b'STAGE ') == 2 * expected
        step_times = {k: row[0] for k, row in zip(binary, timing)}
        steady = {k: statistics.median(values[1:]) for k, values in step_times.items()}
        rows[phase] = dict(accepted_steps=expected, stdout_bytes=len(native_b),
                           stdout_sha256=hashlib.sha256(native_b).hexdigest(),
                           scientific_checkpoint_sha256=physical, terminal_state_sha256=states[0],
                           step_seconds=step_times, steady_median_seconds=steady,
                           speedup=steady['control'] / steady['pr97'])
        if phase == 'fresh':
            recorded = (native / (native_stem + '.trace')).read_bytes().splitlines()
            actual = native_b.splitlines()
            assert recorded[0].split()[:3] == actual[0].split()[:3]
            assert recorded[0].split()[4:] == actual[0].split()[4:]
            assert recorded[0].split()[3] == b'32' and actual[0].split()[3] == b'16'
            assert recorded[1:] == actual[1:], 'original 32-thread native prefix differs'
            assert checkpoint_pair(native / (native_stem + '.ckpt'), b.with_suffix('.ckpt'),
                                   native_binary, binary['pr97']) == physical
            rows[phase]['live_32_thread_prefix_match'] = True
            if args.variant == 'baseline':
                archived = (args.archive / 'seg-000.out').read_bytes().splitlines()
                assert actual[1:] == archived[1:len(actual)], 'archived C03 prefix differs'
                rows[phase]['archived_native_prefix_match'] = True
    print(json.dumps(dict(variant=args.variant, binaries=binary, compared=rows), indent=2, allow_nan=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='operation', required=True)
    replay = commands.add_parser('rebind')
    for name in ('archive', 'fresh', 'driver', 'output'):
        replay.add_argument(name, type=Path)
    pair = commands.add_parser('compare')
    pair.add_argument('variant', choices=PLAN['variants'])
    for name in ('results', 'native', 'archive', 'original', 'optimized'):
        pair.add_argument(name, type=Path)
    args = parser.parse_args()
    (rebind if args.operation == 'rebind' else compare)(args)


if __name__ == '__main__':
    main()
