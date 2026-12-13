"""Decode the read-only stage ledgers and apply the preregistered induction choice."""

import argparse
import json
from pathlib import Path
import struct

BRANCHES = ('upwind', 'hlld', 'hll_fallback', 'hll', 'hlld_shock', 'hlld_pressure', 'rusanov')
JUMPS = ('density', 'vx', 'vy', 'vz', 'pressure', 'bx', 'by', 'bz')
ENERGY = ('geometry', 'raw_potential', 'screened_correction')
INDUCTION = ('time', 'raw_rms', 'closed_rms', 'donor_raw_rms', 'donor_closed_rms',
             'donor_closed_effect_rms', 'baseline_solver_residual', 'donor_solver_residual')


def value(word):
    return struct.unpack('>d', bytes.fromhex(word))[0]


def read_file(path):
    result = {'induction_replay': [], 'faces': {}, 'ledger': {}, 'wall_seconds': {}}
    for line in path.read_text().splitlines():
        tag, *row = line.split()
        if tag in ('FACE', 'FACE_REPLAY'):
            if tag == 'FACE':
                step, stage, *row = row
                label = f'{step} {stage}'
            else:
                label = 'replay'
            assert len(row) == 20
            minimum, mean, *jump = map(value, row[10:])
            result['faces'][label] = dict(branches=dict(zip(BRANCHES, map(int, row[:7]))),
                                          weight_below_half=int(row[7]), weight_below_point9=int(row[8]),
                                          reconstruction_fallbacks=int(row[9]), weight_min=minimum,
                                          weight_mean=mean, jump_rms=dict(zip(JUMPS, jump)))
        elif tag == 'LEDGER':
            step, stage, *words = row
            rms, maximum, *energy = map(value, words)
            result['ledger'][f'{step} {stage}'] = dict(
                closed_minus_target_rms=rms, closed_minus_target_maximum=maximum,
                magnetic_energy_signed=dict(zip(ENERGY, energy[:3])),
                magnetic_energy_absolute=dict(zip(ENERGY, energy[3:])),
            )
        elif tag == 'INDUCTION_REPLAY':
            assert len(row) == len(INDUCTION)
            result['induction_replay'].append(dict(zip(INDUCTION, map(value, row))))
        elif tag == 'STEP_WALL':
            step, seconds = row
            result['wall_seconds'][step] = float(seconds)
        else:
            raise ValueError(f'unknown diagnostic row {tag}')
    return result


def induction_decision(rows):
    if sorted(row['time'] for row in rows) != [0., 1.]:
        return {'selection': 'hold', 'reason': 'both pinned archived state replays are required'}
    donor = all(row['donor_closed_rms'] <= .75 * row['closed_rms'] and row['raw_rms'] > 2 * row['closed_rms']
                for row in rows)
    correction = all(2 * row['closed_rms'] >= row['raw_rms'] and row['closed_rms'] > row['donor_closed_effect_rms']
                     for row in rows)
    selection = 'audit-low-dissipation-point' if donor else 'audit-stronger-correction' if correction else 'hold'
    return dict(selection=selection, donor_gate=donor, correction_gate=correction, replays=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths', type=Path, nargs='+')
    args = parser.parse_args()
    ledgers = {str(path): read_file(path) for path in args.paths}
    rows = [row for ledger in ledgers.values() for row in ledger['induction_replay']]
    print(json.dumps(dict(induction=induction_decision(rows), ledgers=ledgers), indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
