"""Compare the fixed C03 endpoints with their pinned CT ladder and stage gates."""

import argparse
import gzip
import json
from pathlib import Path

import numpy as np

from c03_run import sha256_file
from review_athena_refinement import spectrum
from review_c03_accuracy import spectrum_l1
from review_c03_fields import ct_endpoint, difference, restrict
from review_initial import number, require
from stitch_segments import PhysicalReview, read_segment, read_stage, receipt
from voronoi_cartesian_remap import CHANNELS

HOME = Path(__file__).resolve().parent
FIXTURE = 'periodic-orszag-tang-v1'
SIZE = 64
TARGET = 16


def digest(path):
    return sha256_file(path)[1]


def fixed_grid(path):
    """The nested periodic cubes here each lie wholly inside one target cube."""
    native = np.empty((SIZE, SIZE, SIZE, len(CHANNELS)))
    with path.open('rb') as stream:
        for line in stream:
            if line.startswith(b'C03_SNAPSHOT '):
                break
        else:
            raise ValueError('missing final C03 snapshot')
        _, step, cells, faces, time = line.split()
        require(int(cells) == SIZE**3 and int(faces) == 3 * SIZE**3 and number(time) == 1.,
                'original fixed endpoint inventory and clock')
        cell_count = polygons = 0
        for line in stream:
            row = line.split()
            if row[0] == b'POLYGON':
                polygons += 1
                continue
            if row[0] == b'END_SNAPSHOT':
                require(row[1] == step, 'same endpoint ordinal')
                break
            require(len(row) == 29 and row[:2] == [b'CELL', f'{303:016x}{cell_count:016x}'.encode()],
                    'canonical owner inventory')
            i = cell_count
            idx = (i % SIZE, i // SIZE % SIZE, i // SIZE**2)
            centers = tuple((j + .5) / SIZE for j in idx)
            v = number(row[11])
            require(row[2:5] == [b'0'] * 3 and tuple(map(number, row[5:8])) == centers and v == SIZE**-3,
                    'axis-aligned Cartesian cell centers, widths and chart')
            b = tuple(map(number, row[21:24]))
            gas = [number(word) / v for word in row[12:17]]
            native[idx] = (*gas, number(row[25]), *b, .5 * sum(x*x for x in b))
            cell_count += 1
        else:
            raise ValueError('unclosed fixed endpoint')
        require(cell_count == SIZE**3 and polygons == 6 * SIZE**3 and not stream.read(1),
                'complete fixed endpoint and face inventory')
    require(np.isfinite(native).all() and (native[..., 0] > 0).all() and (native[..., 5] > 0).all(),
            'finite positive native gas')
    coarse = restrict(native, TARGET)
    closure = np.max(np.abs(native[..., :5].mean(axis=(0, 1, 2)) - coarse[..., :5].mean(axis=(0, 1, 2))))
    require(closure < 1e-12, 'conservative nested-grid restriction')
    return coarse, float(closure)


def ct_grid(path, record):
    pin = record['compressed_table']
    require(path.stat().st_size == pin['bytes'] and digest(path) == pin['sha256'], 'pinned CT endpoint')
    with gzip.open(path, 'rb') as stream:
        field, facts = ct_endpoint(stream, record['n'], 1., record['cycle'])
    return restrict(field, TARGET), facts


def shell(field):
    return spectrum(field[..., 6:9])['magnetic_energy_by_shell']


def norms(a, b):
    return dict(difference(a, b), spectrum=spectrum_l1(shell(a), shell(b), TARGET))


def mask_features(reference):
    def grad(q, axis):
        return (np.roll(q, -1, axis=axis) - np.roll(q, 1, axis=axis)) * (TARGET / 2)

    velocity = reference[..., 1:4] / reference[..., 0, None]
    divergence = sum(grad(velocity[..., k], k) for k in range(3))
    pressure = np.linalg.norm([grad(reference[..., 5], k) for k in range(3)], axis=0)
    b = reference[..., 6:9]
    current = np.linalg.norm([grad(b[..., (k+2) % 3], (k+1) % 3) - grad(b[..., (k+1) % 3], (k+2) % 3)
                              for k in range(3)], axis=0)
    score = np.maximum(-divergence, 0.) * pressure
    compression = score >= np.quantile(score, .9)
    high_current = current >= np.quantile(current, .9)
    smooth = ((np.abs(divergence) < np.median(np.abs(divergence))) & (pressure < np.median(pressure))
              & (current < np.median(current)))
    return {'compression': compression, 'current_only': high_current & ~compression, 'smooth': smooth}


def channel(field, key):
    if key == 'magnetic_vector':
        return field[..., 6:9]
    if key == 'gas_energy':
        return field[..., 4] - field[..., 9]
    return field[..., CHANNELS.index(key)]


def residual_metrics(candidate, ct64, ct128, masks, field_names):
    rows = {}
    for key in field_names:
        error = channel(candidate - ct128, key)
        refinement = channel(ct128 - ct64, key)
        r, d = error.ravel(), refinement.ravel()
        product = np.dot(r, d)
        magnitude = lambda x: np.linalg.norm(x, axis=-1) if x.ndim == 4 else np.abs(x)
        absolute, spatial = magnitude(error), magnitude(refinement)
        rows[key] = {
            'cosine': float(product / (np.linalg.norm(r) * np.linalg.norm(d))),
            'projection': float(product / np.dot(d, d)),
            'regions': {name: {'residual_share': float(absolute[mask].sum() / absolute.sum()),
                               'residual_to_refinement': float(absolute[mask].mean() / spatial[mask].mean())}
                        for name, mask in masks.items()},
        }
    return rows


def stage_review(trace, stderr, initial, frozen):
    with trace.open('rb') as stream:
        header = stream.readline().split()
        require(len(header) == 7, 'projected fixed evolution header')
        case = dict(fixture=FIXTURE, n=SIZE, threads=int(header[3]), motion='fixed',
                    end=1., cap_count=6144, audit=False, profile='projected-initial-v1', targets='-')
        stream.seek(0)
        physical = PhysicalReview(initial, case)
        errors = stderr.read_bytes()
        if not errors.startswith(b'C03_CHECKPOINT '):
            stream.readline()
            model = stream.readline().split()
            require(len(model) == 16 and model[0] == b'EVOLUTION', 'partial trace evolution model')
            stop, cap, *fields = map(number, model[1:])
            require(stop == 1. and cap == 1 / 6144, 'partial trace preserves the frozen clock')
            physical.header(fields)
            time = 0.
            step = 0
            while True:
                predictor = stream.readline()
                if not predictor.startswith(b'STAGE '):
                    break
                corrector = stream.readline()
                if not corrector.startswith(b'STAGE '):
                    break
                left = read_stage(lambda: predictor, case, step + 1, b'predictor', time, cap, physical)
                right = read_stage(lambda: corrector, case, step + 1, b'corrector', time, cap, physical)
                require(left == right, 'partial trace preserves both Heun stage clocks')
                step += 1
                time = right[1]
            result = physical.result(step, partial=True)
            return dict(result, passed=False, time=time, error=errors.decode(errors='replace').strip()
                        or 'unsealed native endpoint')
        marker = receipt(errors)
        time = read_segment(stream.readline, case, marker, 0., physical)
        require(not stream.read(1), 'no extra native trace data')
        result = physical.result(marker['last'], not marker['finished'])
        result['time'] = time
        if marker['finished']:
            result['limited_face_divergence_passed'] = (
                result['endpoint']['dimensionless_divergence_rms']['face_limited']
                <= frozen['limits']['divergence']['limits'][FIXTURE])
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('initial', 'baseline', 'ct32', 'ct64', 'ct128', 'ct64half', 'trace', 'stderr', 'output'):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    plan = json.loads((HOME / 'freeze.json').read_text())
    freeze, reference = (HOME.parent / f for f in ('freeze_v1.json', 'reference_accuracy_v1.json'))
    require(digest(freeze) == plan['freeze_sha256'] and digest(reference) == plan['reference_sha256'],
            'original C03 limits and registration bytes')
    require(digest(args.initial) == plan['archive']['initial_sha256']
            and digest(args.baseline) == plan['archive']['snapshot_sha256'], 'exact original fixed C03 archive')
    frozen = json.loads(freeze.read_text())
    limits = plan['criteria']
    require(frozen['limits']['accuracy'][FIXTURE] == limits, 'identical frozen vortex criteria')
    ct_registration = json.loads(reference.read_text())['fixtures'][FIXTURE]
    require(ct_registration == plan['reference_tables'], 'identical registered CT tables')
    records = [*ct_registration['spatial'], ct_registration['half_cfl']]
    references = [ct_grid(path, record) for path, record in zip(
        (args.ct32, args.ct64, args.ct128, args.ct64half), records)]
    ct32, ct64, ct128, half = [row[0] for row in references]
    limit_values = dict(limits['field_limits'], spectrum=limits['magnetic_spectrum_limit'])
    allowances = [norms(ct64, ct128), norms(ct64, half)]
    require(all(abs(limit - sum(row[k] for row in allowances)) < 1e-13 for k, limit in limit_values.items()),
            'reproduced frozen spatial and half-CFL allowances')
    baseline, baseline_closure = fixed_grid(args.baseline)
    baseline_errors = norms(baseline, ct128)
    require(all(baseline_errors[k] > limit for k, limit in limit_values.items()), 'original 13 frozen misses')
    result = dict(
        baseline=dict(errors=baseline_errors, conservation_remap_absolute_error=baseline_closure),
        references=[row[1] for row in references],
        ct32_to_ct64=norms(ct32, ct64),
        allowances=allowances,
    )
    try:
        result['physical'] = stage_review(args.trace, args.stderr, args.initial, frozen)
    except (ValueError, AssertionError, StopIteration, IndexError) as error:
        result['physical'] = {'passed': False, 'error': str(error)}
    try:
        candidate, closure = fixed_grid(args.trace)
    except (ValueError, AssertionError) as error:
        result['candidate'] = {'complete': False, 'error': str(error)}
    else:
        errors = norms(candidate, ct128)
        masks = mask_features(ct128)
        result['candidate'] = dict(
            complete=True, conservation_remap_absolute_error=closure,
            frozen={key: dict(error=e, original=baseline_errors[key], limit=limit_values[key],
                              normalized=e / limit_values[key], passed=e <= limit_values[key])
                    for key, e in errors.items()},
            direct_to_baseline=norms(candidate, baseline),
            residual_to_refinement=residual_metrics(candidate, ct64, ct128, masks, limits['field_limits']),
            signed_shells_minus_ct128=(np.asarray(shell(candidate)) - np.asarray(shell(ct128))).tolist(),
            regions={k: int(v.sum()) for k, v in masks.items()},
        )
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')


if __name__ == '__main__':
    main()
