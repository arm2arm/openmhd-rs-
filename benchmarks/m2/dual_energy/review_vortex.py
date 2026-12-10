"""Reduce a frozen C03 dual-energy trace with the original C03 operators.

Use the C03 phase-0 PYTHONPATH plus benchmarks/m2/c03/athena. The initial export is made with the same
profile, fixture, resolution and motion. The registered CT128 endpoint is
sufficient to measure all candidate errors against the existing limits.
"""

import argparse
import csv
import gzip
import json
import math
from pathlib import Path
import struct

import numpy as np

from c03_run import final_cells, sha256_file
from review_c03_accuracy import finite_norms, spectrum_l1
from review_c03_fields import ct_endpoint, difference, midplane, restrict, statistics
from review_initial import number, require
from stitch_segments import DIVERGENCE, PhysicalReview, read_stage
from voronoi_cartesian_remap import c03_origin, project, unpack_snapshot


HERE = Path(__file__).resolve().parent
C03 = HERE.parent / 'c03'
FIXTURE = 'periodic-orszag-tang-v1'


def registered():
    frozen = json.loads((HERE / 'freeze_v1.json').read_text())['c03_vortex']
    for key in ('c03_limits', 'ct_reference'):
        pin = frozen[key]
        require(sha256_file(C03 / Path(pin['path']).name)[1] == pin['sha256'], f'intact {key} pin')
    c03 = json.loads((C03 / 'freeze_v1.json').read_text())['limits']
    source = json.loads((C03 / 'reference_accuracy_v1.json').read_text())['fixtures'][FIXTURE]
    return frozen, c03, source


def ct_grid(path, frozen, limits, reference):
    pin = frozen['ct_reference']
    require(sha256_file(path) == (pin['endpoint_bytes'], pin['endpoint_sha256']), 'pinned CT128 endpoint')
    native = reference['spatial'][-1]
    with gzip.open(path, 'rb') as table:
        grid, facts = ct_endpoint(table, native['n'], reference['time'], native['cycle'])
    return restrict(grid, limits['comparison_n']), facts


def parse_dual(stream, step, label, n):
    row = stream.readline().split()
    require(len(row) == 14 and row[:3] == [b'DUAL', str(step).encode(), label], 'matching dual stage')
    counts = tuple(map(int, row[3:10]))
    entropy, shock, pre, both, cold, invalid, faces = counts
    require(0 <= both <= min(entropy, pre) and entropy <= cold and entropy + shock <= n**3
            and all(0 <= v <= n**3 for v in counts[:-1]) and faces >= 0, 'consistent dual counts')
    injection, prior = map(number, row[10:12])
    pressures = tuple(struct.unpack('>d', bytes.fromhex(word.decode()))[0] for word in row[12:14])
    if entropy:
        require(all(map(math.isfinite, pressures)) and pressures[1] <= pressures[0], 'entropy reset pressures')
    else:
        require(pressures == (math.inf, math.inf) and injection == 0., 'unused entropy branch')
    return counts, injection, prior, pressures if entropy else (None, None)


def trace_review(trace, initial, motion, output, frozen, limits):
    argv = frozen['argv_prefix']
    n, threads = map(int, argv[-2:])
    end, cap_count = float(frozen['argv_suffix'][0]), int(frozen['argv_suffix'][1])
    cap = end / cap_count
    case = dict(profile='projected-initial-v1', fixture=FIXTURE, n=n, motion=motion, end=end, audit=False)
    setup = PhysicalReview(initial, case)
    baseline = setup.totals
    raw_max, corrected_max = [0.] * 5, [0.] * 5
    total_counts = [0] * 7
    accepted_entropy_cells = 0
    accepted_injection = 0.
    raw_pressure, density, pressure = math.inf, math.inf, math.inf
    mean_max, gcl_max, projection_max = 0., 0., 0.
    cfl_margin = math.inf
    capped_steps = 0
    time = 0.
    step = 0
    snapshot = None
    failed_where = None
    with trace.open('rb') as stream, (output / 'stages.csv').open('w', newline='') as csv_stream:
        stages = csv.writer(csv_stream)
        stages.writerow(('step', 'stage', 'time', 'density_min', 'pressure_min', 'energy_raw',
                         'budget_corrected_max', 'injected', 'accepted_injection_before', 'entropy_cells',
                         'shock_cells', 'pre_shock_cells', 'entropy_pre_shock_cells', 'cold_cells',
                         'invalid_entropy_cells', 'shock_faces', 'min_entropy_pressure', 'min_pre_reset_energy_pressure'))
        expected = f'openmhd-c03-projected-initial-dual-energy-evolution-v1 {FIXTURE} {n} {threads} {motion} {cap_count} -'
        require(stream.readline().strip() == expected.encode(), 'frozen dual-energy trace header')
        native_model = stream.readline().split()
        require(len(native_model) == 16 and native_model[0] == b'EVOLUTION', 'native evolution model header')
        stop, step_cap, *model = map(number, native_model[1:])
        require((stop, step_cap) == (end, cap), 'frozen clock')
        setup.header(model)
        scales = model[-5:]
        switch = stream.readline().split()
        require(switch[:2] == [b'DUAL_ENERGY', b'dual-energy-entropy-v1'] and
                tuple(map(number, switch[2:])) == (0.1, 1.1), 'frozen switch parameters')
        while time < end:
            first = stream.readline()
            if not first:
                failed_where = dict(step=step + 1, time=time, stage='predictor')
                break
            next_step = step + 1
            clock = None
            for label in (b'predictor', b'corrector'):
                stage = first if label == b'predictor' else stream.readline()
                if not stage:
                    failed_where = dict(step=next_step, time=time, stage=label.decode())
                    break
                current_clock = read_stage(lambda: stage, case, next_step, label, time, cap, None)
                require(clock is None or clock == current_clock, 'shared Heun stage clock')
                clock = current_clock
                _, _, dt, cfl, residual, gcl, _, rho, p, *fields = map(number, stage.split()[6:])
                counts, injected, prior, pressures = parse_dual(stream, next_step, label, n)
                require(prior == accepted_injection, 'only corrector injections accumulate')
                raw = [(q - q0) / scale for q, q0, scale in zip(fields[:5], baseline, scales)]
                corrected = raw.copy()
                corrected[4] = (fields[4] - baseline[4] - (prior + injected)) / scales[4]
                raw_max = list(map(max, raw_max, map(abs, raw)))
                corrected_max = list(map(max, corrected_max, map(abs, corrected)))
                density, pressure = min(density, rho), min(pressure, p)
                if pressures[1] is not None:
                    raw_pressure = min(raw_pressure, pressures[1])
                mean_max = max(mean_max, math.dist(fields[5:], setup.mean) / setup.field_scale)
                gcl_max, projection_max = max(gcl_max, gcl), max(projection_max, residual)
                cfl_margin = min(cfl_margin, cfl / dt)
                total_counts = [a + b for a, b in zip(total_counts, counts)]
                stages.writerow((next_step, label.decode(), clock[1], rho, p, raw[4], max(map(abs, corrected)),
                                  injected, prior, *counts, *pressures))
                if label == b'corrector':
                    accepted_injection += injected
                    accepted_entropy_cells += counts[0]
                    capped_steps += dt == cap
                    step, time = next_step, clock[1]
            if failed_where:
                break
        if time == end:
            snapshot = output / 'snapshot.txt'
            with snapshot.open('wb') as handle:
                for line in stream:
                    handle.write(line)
                    if line == f'END_SNAPSHOT {step}\n'.encode():
                        break
                else:
                    raise ValueError('incomplete terminal snapshot')
            header = stream.readline().split()
            require(len(header) == 4 and header[:3] == [b'DUAL_ENDPOINT', str(step).encode(), str(n**3).encode()]
                    and number(header[3]) == accepted_injection, 'terminal entropy inventory and injection')
            ledger_count = 0
            for i in range(n**3):
                row = stream.readline().split()
                require(len(row) == 4 and row[:2] == [b'DUAL_CELL', f'{303:016x}{i:016x}'.encode()]
                        and 0 <= int(row[2]) <= step and number(row[3]) > 0., 'ordered positive terminal entropy')
                ledger_count += int(row[2])
            require(ledger_count == accepted_entropy_cells and stream.readline() == f'END_DUAL_ENDPOINT {step}\n'.encode()
                    and not stream.read(1), 'consistent closed terminal entropy ledger')
    stage_limits = limits['every_stage']
    finite = lambda x: x if math.isfinite(x) else None
    result = dict(motion=motion, n=n, elapsed_simulation_time=time, steps=step, capped_steps=capped_steps,
                  failed_where=failed_where, minimum_cfl_to_dt=finite(cfl_margin), initial=setup.initial_pin,
                  min_density=finite(density), min_pressure=finite(pressure), min_pre_reset_energy_pressure=finite(raw_pressure),
                  raw_stage_budget_max=raw_max, corrected_stage_budget_max=corrected_max, injected=accepted_injection,
                  largest_mean_error=mean_max, largest_gcl_error=gcl_max, largest_projection_residual=projection_max,
                  closure_counts=dict(zip(('entropy', 'shocked', 'pre_shock', 'entropy_pre_shock', 'cold', 'invalid', 'shock_faces'), total_counts)),
                  checks=dict(positive_to_endpoint=time == end and min(density, pressure) > 0.,
                              raw_stage_budget=max(raw_max) <= stage_limits['budget'],
                              corrected_stage_budget=max(corrected_max) <= stage_limits['budget'],
                              normalized_mean=mean_max <= stage_limits['normalized_mean_field'],
                              gcl=gcl_max <= stage_limits['gcl'], projection=projection_max <= stage_limits['projection_residual']))
    return result, snapshot, baseline, scales


def endpoint_review(snapshot, initial, result, baseline, scales, field_scale, c03, ct):
    n = result['n']
    cells, time = unpack_snapshot(snapshot.read_bytes(), n)
    original, fixture, frame = c03_origin(initial.read_bytes(), n)
    require(time == result['elapsed_simulation_time'] == 1. and fixture == FIXTURE, 'registered remap origin')
    accuracy_limits = c03['accuracy'][FIXTURE]
    grid, coverage = project(cells, original, n, accuracy_limits['comparison_n'], frame_velocity=frame, time=time)
    errors = finite_norms(difference(grid, ct))
    values = {k: dict(error=e, limit=accuracy_limits['field_limits'][k], passed=e <= accuracy_limits['field_limits'][k])
              for k, e in errors.items()}
    common = {name: statistics(data, fixture) for name, data in (('voronoi', grid), ('ct128', ct))}
    spectra = [row['resolved_spectrum']['magnetic_energy_by_shell'] for row in common.values()]
    spectrum_error = spectrum_l1(*spectra, accuracy_limits['comparison_n'])
    spectrum_limit = accuracy_limits['magnetic_spectrum_limit']
    native, _ = final_cells(snapshot.parent, n)
    volume = math.fsum(c['volume'] for c in native.values())
    totals = [math.fsum(c['conserved'][k] for c in native.values()) for k in range(5)]
    raw = [(q - q0) / scale for q, q0, scale in zip(totals, baseline, scales)]
    corrected = raw.copy()
    corrected[4] -= result['injected'] / scales[4]
    dimensionless = {key: math.sqrt(math.fsum(
        c['volume'] * ((3 * c['volume'] / (4 * math.pi))**(1 / 3) * c['divergence'][k] /
                       (math.hypot(*c['magnetic']) + 1e-12 * field_scale))**2 for c in native.values()) / volume)
                     for k, key in enumerate(DIVERGENCE)}
    result.update(endpoint=dict(volume=volume, raw_budget=raw, corrected_budget=corrected,
                                divergence=dimensionless, pressure_min=min(c['pressure'] for c in native.values()),
                                density_min=min(c['density'] for c in native.values())),
                  accuracy=dict(fields=values, spectrum=dict(error=spectrum_error, limit=spectrum_limit,
                                                             passed=spectrum_error <= spectrum_limit),
                                coverage=coverage, common_grid=common))
    gates = c03['every_stage']
    result['checks'].update(raw_endpoint_budget=max(map(abs, raw)) <= gates['budget'],
                            corrected_endpoint_budget=max(map(abs, corrected)) <= gates['budget'],
                            endpoint_volume=abs(volume - 1.) <= gates['terminal_unit_volume'],
                            limited_face_divergence=dimensionless['face_limited'] <= c03['divergence']['limits'][FIXTURE],
                            accuracy_fields=all(r['passed'] for r in values.values()),
                            magnetic_spectrum=spectrum_error <= spectrum_limit)
    return {name: midplane(data, fixture) for name, data in (('voronoi', grid), ('ct128', ct))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('initial', type=Path)
    parser.add_argument('ct128', type=Path)
    parser.add_argument('motion', choices=('fixed', 'rigid-rest'))
    parser.add_argument('output', type=Path)
    parser.add_argument('--rerun-amendment', choices=('v1', 'v2'), help='use the pinned accelerated rerun layout')
    args = parser.parse_args()
    frozen, c03, reference = registered()
    if args.rerun_amendment:
        amendment = json.loads((HERE / f'vortex_rerun_{args.rerun_amendment}.json').read_text())
        require(sha256_file(HERE / 'freeze_v1.json')[1] == amendment['parent_freeze_sha256'], 'intact parent freeze')
        frozen['argv_prefix'][-1] = str(amendment['threads'])
    args.output.mkdir()
    result, snapshot, baseline, scales = trace_review(args.trace, args.initial, args.motion, args.output, frozen, c03)
    if snapshot:
        # The existing endpoint reader needs the conventional stitched filename.
        (args.output / 'stitched.txt').symlink_to(snapshot.resolve())
        ct, result['ct128'] = ct_grid(args.ct128, frozen, c03['accuracy'][FIXTURE], reference)
        result['midplanes'] = endpoint_review(snapshot, args.initial, result, baseline, scales,
                                            1 / math.sqrt(4 * math.pi), c03, ct)
    else:
        result['accuracy'] = None
        result['endpoint'] = None
    size, digest = sha256_file(args.trace)
    result['trace'] = dict(bytes=size, sha256=digest)
    (args.output / 'review.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')


if __name__ == '__main__':
    main()
