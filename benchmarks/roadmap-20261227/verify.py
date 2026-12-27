#!/usr/bin/env python3
"""Verify the stored REANA stdout packets in the 27 December roadmap review."""

from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import runpy


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PARSER_STOPS = {f'om26-ttj71b1-{method}-scaled-16-{clock}.1'
                for method in ('drift', 'linear') for clock in (6144, 12288)}
CFL_STOPS = {'om26-nsw24fc6-g2-lead-6.1': 1083, 'om26-nsw24fc6-g2-phase-6.1': 1082,
             'om26-nsw24fc6-g53-lead-6.1': 1158, 'om26-nsw24fc6-g53-phase-6.1': 1159}
SHAPE_STOP = 'om26-vsh27p-path-order.1'
FIXTURE_STOP = 'om26-exd27p-replay.1'
STREAM_STOP = 'om26-xms27r192-stream-64-192-192.1'
STRAIN_STOP = 'om26-str27r-collision-256-16.1'
CAPACITY_STOP = 'om26-rect27s-seed-32.1'
SQUARE_FIXTURE = 'om26-sqf27p-receipt.1'
VERDICTS = {SQUARE_FIXTURE: 1, CAPACITY_STOP: 1, STREAM_STOP: 1, STRAIN_STOP: 1,
            'om26-bal5v402e-g2-5.1': 1, SHAPE_STOP: 1, FIXTURE_STOP: 1,
            **dict.fromkeys(PARSER_STOPS, 1), **dict.fromkeys(CFL_STOPS, 1)}
CAMPAIGNS = {
    'benchmarks/m2/inclined-tube/rectangular/capacity/provenance.json': {
        'rect27t': (6, 'mhd_vector_pot'), 'rect27f': (1, 'mhd_vector_pot'),
        'rect27e': (5, 'inclined-tube-tests'), 'rect27p': (7, 'Rectangular'), 'rect27s': (2, None)},
    'benchmarks/m2/inclined-tube/rectangular/rows/provenance.json': {
        'rct27t': (6, 'mhd_vector_pot'), 'rct27f': (1, 'mhd_vector_pot'),
        'rct27e': (6, 'inclined-tube-tests'), 'rct27p': (7, 'Rectangular'), 'rct27s': (2, None),
        'rct27a': (3, None), 'rct27b': (3, None)},
    'benchmarks/discs/sheet-onset/balanced/controls/provenance.json': {
        'bal27t': (5, 'mhd_vector_pot')},
    'benchmarks/discs/sheet-onset/balanced/ridge-controls/provenance.json': {
        'bsh27w': (6, 'Ridges')},
    'benchmarks/discs/sheet-onset/balanced/rows/provenance.json': {
        'bsh27t': (16, 'sheet-onset-tests'), 'bsh27p': (6, 'Balanced'), 'bsh27r6': (12, None),
        'bsh27r12': (12, None), 'bsh27r18': (12, None)},
    'benchmarks/cosmology/volume-expansion/magnetic/source-controls/provenance.json': {
        'vmg27f': (6, 'fixed_expansion'), 'vmg27m': (5, 'synchronized_expansion')},
    'benchmarks/cosmology/volume-expansion/magnetic/rows/provenance.json': {
        'vmg27t': (14, 'volume-expansion-tests'), 'vmg27p': (8, 'Magnetic'), 'vmg27a': (2, None),
        'vmg27b': (4, None), 'vmg27c': (2, None), 'vmg27d': (4, None)},
    'tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/overlap-controls/provenance.json': {
        'ahp27p': (6, 'AdaptiveOverlap')},
    'benchmarks/cosmology/nonlinear-clock/softening/histories/controls/provenance.json': {
        'sah27p': (6, 'History')},
    'benchmarks/m2/inclined-tube/faces/induction/rust-controls/provenance.json': {
        'ind27t': (11, 'inclined-tube-tests')},
    'benchmarks/m2/inclined-tube/faces/induction/controls/provenance.json': {
        'ind27p': (8, 'Induction')},
    'benchmarks/m2/inclined-tube/faces/induction/steps-64/provenance.json': {
        'ind27a': (6, None)},
    'benchmarks/cosmology/coupled-box/material/collision/strain/balance-controls/provenance.json': {
        'str27b': (6, 'Balance')},
    'benchmarks/cosmology/coupled-box/material/collision/strain/front-controls/provenance.json': {
        'str27f': (6, 'Front')},
    'benchmarks/cosmology/coupled-box/material/collision/strain/collision-controls/provenance.json': {
        'str27c': (5, 'Collision')},
    'benchmarks/cosmology/coupled-box/material/collision/strain/strain-controls/provenance.json': {
        'str27p': (6, 'Strain')},
    'benchmarks/cosmology/coupled-box/material/collision/strain/rust-controls/provenance.json': {
        'str27t': (35, 'sheet-force-tests')},
    'benchmarks/cosmology/coupled-box/material/collision/strain/rows/provenance.json': {
        'str27r': (6, None)},
    'benchmarks/cosmology/nonlinear-clock/opening/trajectories/controls/provenance.json': {
        'oat27p': (8, 'Opening')},
    'benchmarks/cosmology/nonlinear-clock/particle-clocks/controls/provenance.json': {
        'idc27p': (7, 'Sensitivity')},
    'benchmarks/discs/sheet-onset/balanced/square/checkpoint-controls/provenance.json': {
        'sqf27v': (11, 'Square')},
    'benchmarks/m2/c03/live-blast/clocks/original-controls/provenance.json': {
        'hbl27p': (7, 'LiveBlast')},
    'benchmarks/m2/c03/live-blast/clocks/controls/provenance.json': {
        'hbl27q': (3, 'Clocks')},
    'benchmarks/m2/c03/live-blast/clocks/reference-controls/provenance.json': {
        'hbl27c': (6, 'References')},
    'benchmarks/m2/c03/live-blast/clocks/rust-controls/provenance.json': {
        'hbl27t': (7, 'm2c-c03-initial-tests')},
    'benchmarks/m2/c03/live-blast/clocks/rows/provenance.json': {
        'hbl27r': (3, None)},
    'benchmarks/cosmology/coupled-box/material/crossing/paired/rust-controls/provenance.json': {
        'pac27t': (30, 'sheet-force-tests')},
    'benchmarks/cosmology/coupled-box/material/crossing/paired/controls/provenance.json': {
        'pac27p': (9, 'Paired')},
    'benchmarks/cosmology/coupled-box/material/crossing/paired/rows/provenance.json': {
        'pac27r98': (2, None), 'pac27r128': (2, None), 'pac27r192': (2, None)},
    'benchmarks/discs/sheet-onset/balanced/square/first-controls/provenance.json': {
        'sqf27p': (8, 'Square')},
    'benchmarks/discs/sheet-onset/balanced/square/controls/provenance.json': {
        'sqf27q': (8, 'Square')},
    'benchmarks/discs/sheet-onset/balanced/square/rust-controls/provenance.json': {
        'sqf27t': (25, 'sheet-onset-tests')},
    'benchmarks/discs/sheet-onset/balanced/strip/rust-controls/provenance.json': {
        'stp27t': (20, 'sheet-onset-tests')},
    'benchmarks/discs/sheet-onset/balanced/strip/controls/provenance.json': {
        'sct27x': (7, 'Compatibility')},
    'benchmarks/gravity/blob-surface/isolated/torque/strict-controls/provenance.json': {
        'tq27v': (12, 'Torque')},
    'benchmarks/gravity/blob-surface/isolated/torque/strict-comparison-controls/provenance.json': {
        'tq27w': (6, 'TorqueComparison')},
    'benchmarks/cosmology/coupled-box/material/crossing/budget/localization-controls/provenance.json': {
        'loc27p': (6, 'Localization')},
    'benchmarks/cosmology/coupled-box/material/crossing/budget/versioned-controls/provenance.json': {
        'cal27p': (6, 'Localization')},
    'benchmarks/cosmology/coupled-box/material/crossing/budget/controls/provenance.json': {
        'exc27p': (7, 'Exchange')},
    'benchmarks/cosmology/coupled-box/material/crossing/budget/affine/controls/provenance.json': {
        'aff27p': (8, 'Affine')},
    'benchmarks/gravity/blob-surface/isolated/torque/controls/provenance.json': {
        'tq27p': (11, 'Torque')},
    'benchmarks/gravity/blob-surface/isolated/torque/comparison-controls/provenance.json': {
        'tq27q': (6, 'TorqueComparison')},
    'benchmarks/cosmology/nonlinear-clock/softening/histories/response-controls/provenance.json': {
        'rsp27p': (7, 'Response')},
    'benchmarks/cosmology/nonlinear-clock/softening/histories/early/provenance.json': {
        'sah27e': (8, None)},
    'benchmarks/cosmology/nonlinear-clock/softening/histories/late/provenance.json': {
        'sah27l': (8, None)},
    'benchmarks/discs/riols-comparison/profiles/controls/provenance.json': {
        'rio27p': (6, 'Profiles')},
    'benchmarks/discs/riols-comparison/sampling/controls/provenance.json': {
        'smp27p': (6, 'Sampling')},
    'benchmarks/cosmology/volume-expansion/adjoint/controls/provenance.json': {
        'adj27p': (7, 'Adjoint')},
    'benchmarks/m2/c03/live-blast/rows/provenance.json': {
        'lbl27t': (5, 'm2c-c03-initial-tests'), 'lbl27p': (7, 'LiveBlast'), 'lbl27s': (2, None),
        'lbl27a': (3, None), 'lbl27b': (3, None)},
    'benchmarks/m2/inclined-tube/rectangular/full/initial-controls/provenance.json': {
        'fct27p': (7, 'Full')},
    'benchmarks/m2/inclined-tube/rectangular/full/rows/provenance.json': {
        'fct27q': (8, 'Full'), 'fct27e': (8, 'inclined-tube-tests'), 'fct27t': (6, 'mhd_vector_pot'),
        'fct27w': (1, 'mhd_vector_pot'), 'fct27f': (1, None)},
    'benchmarks/gravity/blob-surface/isolated/entropy/controls/provenance.json': {
        'ebd27p': (6, 'Split')},
    'tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/clock-controls/provenance.json': {
        'acp27p': (4, 'AdaptiveClocks')},
    'benchmarks/cosmology/magnetic-expansion/extent/rows/provenance.json': {
        'ext27t': (9, 'mhd_vector_pot'), 'ext27p': (6, 'Extent'),
        'ext27h': (2, 'magnetic_expansion'), 'ext27w': (16, 'magnetic_expansion')},
    'benchmarks/cosmology/magnetic-expansion/extent/live/rows/provenance.json': {
        'liv27t': (6, 'fixed_expansion'), 'liv27p': (5, 'Live'),
        'liv27h': (1, 'magnetic_expansion'), 'liv27w': (8, 'magnetic_expansion')},
    'benchmarks/discs/sheet-onset/extended/stages/rows/provenance.json': {
        'swk27t': (15, 'sheet-onset-tests'), 'swk27p': (8, 'Stages'), 'swk27r': (4, None)},
    'benchmarks/cosmology/coupled-box/material/crossing/refine/width-controls/provenance.json': {
        'wid27p': (7, 'Widths')},
    'benchmarks/cosmology/coupled-box/material/crossing/refine/rows/provenance.json': {
        'rfs27t': (25, 'sheet-force-tests'), 'rfs27p': (7, 'Refinement'),
        'rfs27r98': (4, None), 'rfs27r128': (2, None), 'rfs27r192': (2, None)},
    'benchmarks/gravity/collapse-initial/rows/provenance.json': {
        'sci27t': (3, 'collapse-initial-tests'), 'sci27r': (9, None)},
    'benchmarks/gravity/collapse-radial/rows/provenance.json': {
        'rad27t': (10, 'collapse-radial-tests'), 'rad27p': (7, 'Profiles'), 'rad27q': (5, 'Radial'),
        'rad27r20': (18, None), 'rad27r125': (18, None)},
    'benchmarks/gravity/collapse-radial/finer/rows/provenance.json': {
        'rfn27t': (10, 'collapse-radial-tests'), 'rfn27p': (7, 'Profiles'), 'rfn27q': (5, 'Radial'),
        'rfn27f': (2, 'Finer'), 'rfn27r20': (5, None), 'rfn27r125': (5, None)},
    'benchmarks/gravity/collapse-radial/resolution/rows/provenance.json': {
        'rsn27t': (10, 'collapse-radial-tests'), 'rsn27p': (7, 'Profiles'), 'rsn27q': (5, 'Radial'),
        'rsn27f': (2, 'Finer'), 'rsn27s': (4, 'Resolution'),
        'rsn27r20': (5, None), 'rsn27r125': (5, None)},
    'benchmarks/gravity/blob-surface/isolated/rows/provenance.json': {
        'iso27t': (17, 'gas-blob-tests'), 'iso27m': (2, 'mhd_vector_pot'),
        'iso27u': (6, 'Surface'), 'iso27v': (3, 'Spin'), 'iso27w': (5, 'SpinGrid'),
        'iso27f': (5, 'Field'), 'iso27p': (7, 'Isolated'), 'iso27q': (4, 'Pairs'),
        'iso27r': (16, None)},
    'benchmarks/discs/sheet-onset/trace/rows/provenance.json': {
        'trc27t': (22, 'mhd_vector_pot'), 'trc27s': (9, 'sheet-onset-tests'),
        'trc27p': (5, 'Dyadic'), 'trc27q': (4, 'Compare'), 'trc27r': (14, None)},
    'benchmarks/cosmology/volume-expansion/sites/rows/provenance.json': {
        'vqs27t': (10, 'volume-expansion-tests'), 'vqs27p': (6, 'Sites'), 'vqs27r': (14, None)},
    'benchmarks/discs/sheet-onset/cadence/rows/provenance.json': {
        'cad27t': (12, 'sheet-onset-tests'), 'cad27p': (5, 'Cadence'), 'cad27r': (12, None)},
    'benchmarks/discs/sheet-onset/extended/first-controls/provenance.json': {
        'exd27p': (6, 'Extended')},
    'benchmarks/discs/sheet-onset/extended/drift-controls/provenance.json': {
        'sdf27d': (4, 'Drift')},
    'benchmarks/discs/sheet-onset/extended/rows/provenance.json': {
        'exd27t': (12, 'sheet-onset-tests'), 'exd27q': (6, 'Extended'),
        'exd27r6': (12, None), 'exd27r12': (12, None), 'exd27r18': (12, None)},
    'benchmarks/cosmology/coupled-box/material/precursor/rows/provenance.json': {
        'mfp27t': (7, 'sheet-force-tests'), 'mfp27p': (5, 'Precursor'),
        'mfp27r1': (6, None), 'mfp27r48': (6, None), 'mfp27r98': (6, None)},
    'benchmarks/cosmology/coupled-box/material/precursor/fixed-controls/provenance.json': {
        'mfx27p': (6, 'Fixed')},
    'benchmarks/cosmology/coupled-box/material/collision/rows/provenance.json': {
        'sgc27t': (13, 'sheet-force-tests'), 'sgc27b': (6, 'Balance'), 'sgc27f': (6, 'Front'),
        'sgc27p': (5, 'Collision'), 'sgc27r': (6, None)},
    'benchmarks/cosmology/coupled-box/material/crossing/rows/provenance.json': {
        'xms27t': (18, 'sheet-force-tests'), 'xms27s': (7, 'Stream'), 'xms27p': (6, 'Profiles'),
        'xms27c': (6, 'Crossing'), 'xms27r98': (6, None), 'xms27r128': (6, None),
        'xms27r192': (6, None)},
    'benchmarks/cosmology/coupled-box/material/crossing/jump/controls/provenance.json': {
        'ejp27p': (6, 'EntropyJump')},
    'benchmarks/cosmology/coupled-box/material/crossing/iteration/controls/provenance.json': {
        'mdp27d': (5, 'Slope'), 'mdp27e': (6, 'Spectrum')},
    'benchmarks/cosmology/coupled-box/material/crossing/relaxed/report-controls/provenance.json': {
        'rxp27q': (3, 'Relaxed')},
    'benchmarks/cosmology/coupled-box/material/crossing/relaxed/rows/provenance.json': {
        'rxp27t': (22, 'sheet-force-tests'), 'rxp27p': (3, 'Relaxed'), 'rxp27c': (5, 'Compare'),
        'rxp27r128': (2, None), 'rxp27r192': (2, None)},
    'benchmarks/cosmology/coupled-box/material/rows/provenance.json': {
        'mat27t': (44, 'sheet-force-tests'), 'mat27p': (5, 'Material'), 'mat27r': (12, None)},
    'benchmarks/cosmology/coupled-box/material/controls/provenance.json': {
        'mpw27p': (5, 'Power')},
    'benchmarks/cosmology/coupled-box/material/support-controls/provenance.json': {
        'msp27p': (5, 'Support')},
    'benchmarks/cosmology/magnetic-expansion/joint/rows/provenance.json': {
        'jmg27t': (4, 'expanding-guide-tests'), 'jmg27p': (5, 'Joint'), 'jmg27r': (2, None)},
    'benchmarks/cosmology/magnetic-expansion/growth/rows/provenance.json': {
        'gwv27t': (7, 'expanding-guide-tests'), 'gwv27p': (6, 'Growth'), 'gwv27n': (2, None),
        'gwv27a': (4, None), 'gwv27b': (4, None)},
    'benchmarks/m2/inclined-tube/faces/rows/provenance.json': {
        'tfc27t': (4, 'inclined-tube-tests'), 'tfc27p': (8, 'Faces'),
        'tfc27s': (6, None), 'tfc27r': (6, None)},
    'benchmarks/gravity/blob-surface/field/rows/provenance.json': {
        'cld27t': (13, 'gas-blob-tests'), 'cld27u': (6, 'Surface'), 'cld27v': (3, 'Spin'),
        'cld27w': (5, 'SpinGrid'), 'cld27p': (5, 'Field'), 'cld27q': (4, 'Contrast'),
        'cld27r': (16, None)},
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(data):
    return sha256(data).hexdigest()


def legacy(rows):
    """These early preflight archives preserve stdout without any edits."""
    for row in rows:
        key = row['name'].split('-', 2)[2].removesuffix('.1').replace('-', '_')
        yield key, dict(row, archived_sha256=row['output_sha256'], trailing_lfs_removed=0,
                        return_code=None)


def single_test(args, raw, name):
    """A Rust harness can exit successfully with every test filtered out."""
    if '--exact' in args:
        require(args[0] == './solver' and raw.count(b'running 1 test\n') == 1
                and ('test ' + args[1] + ' ... ').encode() in raw
                and raw.count(b'test result: ok. 1 passed; 0 failed; 0 ignored;') == 1,
                f'{name}: invalid exact Rust test')
        return 'rust'
    methods = [arg.split('.')[-1] for arg in args if '.test_' in arg]
    if methods:
        require(len(methods) == 1 and raw.startswith((methods[0] + ' ').encode())
                and raw.count(b'Ran 1 test in ') == 1 and raw.rstrip().endswith(b'\nOK'),
                f'{name}: invalid unittest result')
        return 'python'
    return None


def campaign(meta, expected):
    """Bind the required control counts to distinct named methods and their harness."""
    rows = meta['runs']
    require(Counter(job['group'] for job in rows.values()) ==
            {group: n for group, (n, _) in expected.items()}, 'incomplete campaign')
    for key, job in rows.items():
        group = job['group']
        harness = expected[group][1]
        if harness is None:
            continue  # The physical reader validates every command in this group.
        args = job['args']
        if harness in meta.get('binaries', {}):
            options = ['--exact', '--nocapture']
            if group in ('cld27t', 'iso27t', 'tq27t') and key == 'gas_kick_is_atomic_and_preserves_thermal_state':
                options.append('--ignored')  # This example explicitly reserves that test for REANA.
            require(args[0] == './solver' and args[2:] == options
                    and args[1].split('::')[-1] == key
                    and job['inputs'] == {'solver': meta['binaries'][harness]}, key+' Rust control')
        else:
            require(len(args) == 5 and args[:2] == ['python3', '-B'] and args[2] in job['inputs']
                    and args[3:] == [harness+'.test_'+key, '-v'], key+' Python control')


def verify_packet(directory, key, job, binaries):
    name = job['name']
    if job['return_code'] is not None:
        require(type(job['return_code']) is int and job['return_code'] == VERDICTS.get(name, 0),
                f'{name}: unexpected process status')
    else:
        require(directory.name in ('rows', 'overlap-tests')
                and name.startswith(('om26-mhda26-', 'om26-fofdec26-')), f'{name}: missing status')
    require(0 < job['threads'] <= job['cpu'] and job['memory'], f'{name}: resources')
    if 'solver' in job['inputs']:
        require(job['inputs']['solver'] in binaries, f'{name}: binary')
    paths = [directory / (key + suffix) for suffix in ('.txt', '.csv', '.txt.gz')]
    paths = [p for p in paths if p.is_file()]
    require(len(paths) == 1, f'{name}: missing or ambiguous output')
    packet = paths[0].read_bytes()
    require(digest(packet) == job['archived_sha256'], f'{name}: archive digest')
    compressed = paths[0].suffix == '.gz'
    require(job.get('compression') == ('gzip' if compressed else None), f'{name}: compression')
    raw = gzip.decompress(packet) if compressed else packet
    induction = ROOT / 'benchmarks/m2/inclined-tube/faces/induction'
    if directory in (induction / 'steps-64', induction / 'steps-512'):
        require(key.endswith('-' + directory.name.split('-')[1]), f'{name}: wrong duration')
        raw = runpy.run_path(str(induction / 'induction.py'))['restore'](key, job, raw)
    else:
        require('reconstruction' not in job, f'{name}: unexpected stdout reconstruction')
    removed = job['trailing_lfs_removed']
    require(isinstance(removed, int) and 0 <= removed <= 4, f'{name}: newline count')
    require(digest(raw + b'\n' * removed) == job['output_sha256'], f'{name}: raw digest')
    if name in CFL_STOPS:
        step = CFL_STOPS[name]
        require(raw.splitlines()[-1] == f'Error: "step {step}: step exceeds shearing face CFL bound"'.encode()
                and b'COMPLETE ' not in raw, f'{name}: expected the recorded face CFL stop')
    if name in PARSER_STOPS:
        require(raw == b'Error: "unsupported coupled controls"\n' and 'ledger_sha256' not in job,
                f'{name}: expected the recorded pre-step parser rejection')
    if name == CAPACITY_STOP:
        require(job['args'] == ['timeout', '5400', './solver', 'rectangular', 'seed', '32', '4']
                and raw == b'Error: TooManyGenerators { count: 65536, limit: 32768 }\n',
                f'{name}: missing geometry capacity rejection')
    if name == STREAM_STOP:
        require(job['args'] == ['timeout', '1800', './solver', 'stream', '64', '192', '192']
                and raw.splitlines()[-1] == b'Error: "material Picard solve failed to converge in 32 iterations"'
                and b'\nSTATE 172 ' in raw and b'\nSTEP 173 ' not in raw and b'\nEND ' not in raw,
                f'{name}: expected the recorded step 173 stop')
    if name == STRAIN_STOP:
        require(job['args'] == ['timeout', '1800', './solver', 'strain-collision', '256', '16']
                and raw.splitlines()[-1] == b'Error: "collision Picard iteration failed to converge"'
                and raw.splitlines()[-2].startswith(b'STEP 1257 ')
                and b'\nSTEP 1258 ' not in raw and b'\nEND ' not in raw,
                f'{name}: expected the recorded step 1258 stop')
    if name == SHAPE_STOP:
        require(job['args'] == ['python3', '-B', 'test_shape.py', 'Shape.test_path_order', '-v']
                and b'AssertionError: 0.0 not greater than 0.0001' in raw
                and raw.rstrip().endswith(b'FAILED (failures=1)'),
                f'{name}: expected the original symmetric cancellation')
    if name == SQUARE_FIXTURE:
        require(job['args'] == ['python3', '-B', 'test_square.py', 'Square.test_receipt', '-v']
                and b'ValueError: native completion' in raw and raw.rstrip().endswith(b'FAILED (errors=1)'),
                f'{name}: expected rejection of the duplicate synthetic terminator')
    if name == FIXTURE_STOP:
        require(job['args'] == ['python3', '-B', 'test_extended.py', 'Extended.test_replay', '-v']
                and b'max_abs_source_error' in raw and b"KeyError: 'error'" in raw
                and raw.rstrip().endswith(b'FAILED (errors=1)'),
                f'{name}: expected the missing synthetic source residual')
    if job['return_code'] in (None, 0):
        language = single_test(job['args'], raw, name)
        if job['return_code'] is None:
            require(language == 'python', f'{name}: missing legacy unittest result')
    extra = 0
    sidecars = [('.flux', 'flux_sha256'), ('.visc', 'ledger_sha256')]
    old_surface = directory.parent.name == 'blob-surface' and directory.name == 'rows'
    if not old_surface:
        sidecars.append(('.faces.gz', 'faces_sha256'))
    for suffix, column in sidecars:
        path = directory / (key + suffix)
        require(path.is_file() == (column in job), f'{name}: sidecar inventory')
        if column in job:
            require(digest(path.read_bytes()) == job[column], f'{name}: {suffix} digest')
            extra += 1
    if old_surface and key in ('control', 'gravity'):
        result = json.loads((directory.parent / 'balances.json').read_bytes())['cases'][key]
        path = directory / (key + '.faces.gz')
        require(digest(path.read_bytes()) == result['sha256']
                and digest(raw) == result['stdout_sha256'], f'{name}: surface ledger')
        extra += 1
    return extra


def linked_archives():
    """Verify displayed planes, the original inputs and signed Ewald samples."""
    archive = ROOT / 'benchmarks/mhd-archive'
    inputs = json.loads((archive / 'inputs.json').read_bytes())
    for name, tag in inputs.items():
        require(digest((ROOT / name).read_bytes()) == tag, f'{name}: historical input')
    planes = archive / 'paper-planes'
    plots = json.loads((planes / 'display.json').read_bytes())
    for name, tag in [('planes.npz', 'planes_sha256'), ('reduction.json', 'reduction_sha256')]:
        require(digest((planes / name).read_bytes()) == plots[tag], f'{name}: plane evidence')
    for key in ('vortex', 'vortex-log', 'blast', 'blast-log'):
        require(digest((planes / (key + '.png')).read_bytes()) == plots[key]['sha256'],
                f'{key}: displayed map')
    force = ROOT / 'benchmarks/cosmology/nonlinear-clock/late-force'
    for name in ('close', 'physical'):
        tags = json.loads((force / name / 'results.json').read_bytes())['samples']
        packet = (force / name / 'samples.json.gz').read_bytes()
        require(digest(packet) == tags['gzip_sha256']
                and digest(gzip.decompress(packet)) == tags['raw_sha256'], f'{name}: Ewald sample')
    figure = ROOT / 'benchmarks/m2/inclined-tube/figure-15'
    panels = {
        'flux_loop_3d_B2.pdf': 'c9acf55dd13fe0767c5308ca52f4c3082dab5b27bc8e2879c283314856179851',
        'flux_loop_3d_Bz.pdf': '659674c057acd2d213fa8e7910cbf4655d2ff9dfff40da27d7d9fbb17e39e9ba',
        'figure-15.csv': '28eb05f255719eeb5a49ff3ebf95aa345bd6f344c040c618bd48a9adab2ce17c',
    }
    for name, tag in panels.items():
        require(digest((figure / name).read_bytes()) == tag, f'{name}: Figure 15 source or vertices')
    return dict(historical_inputs=len(inputs), maps=4, force_samples=2, figure15_sources=len(panels))


def verify():
    catalogue = json.loads((HERE / 'inventory.json').read_bytes())
    require(set(CAMPAIGNS) <= {entry['receipt'] for entry in catalogue}, 'missing campaign')
    totals = Counter()
    seen = set()
    for entry in catalogue:
        path = ROOT / entry['receipt']
        body = path.read_bytes()
        require(digest(body) == entry['sha256'], f'{path}: manifest digest')
        meta = json.loads(body)
        if entry['receipt'] in CAMPAIGNS:
            campaign(meta, CAMPAIGNS[entry['receipt']])
        if isinstance(meta, list):
            rows, binaries = list(legacy(meta)), []
        else:
            rows = list(meta['runs'].items())
            binaries = list(meta.get('binaries', {}).values())
        require(len(rows) == entry['jobs'], f'{path}: job count')
        for key, job in rows:
            name = job['name']
            require(name not in seen, f'{name}: duplicate job')
            seen.add(name)
            totals['sidecars'] += verify_packet(path.parent, key, job, binaries)
            totals['stdout_packets'] += 1
            totals['unittest_logs_without_exit_field'] += int(job['return_code'] is None)
            totals['nonzero_exits'] += int(job['return_code'] not in (0, None))
        totals['manifests'] += 1
    require(set(VERDICTS) <= seen, 'missing failure record')
    return dict(totals, **linked_archives())


if __name__ == '__main__':
    print(json.dumps(verify(), indent=2, sort_keys=True))
