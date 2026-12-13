"""Reduce the registered Newton encounter and its one-disk controls offline."""
import ast
import hashlib
import json
from pathlib import Path
import struct
import sys

import numpy as np


def frame(path):
    raw = path.read_bytes()
    assert len(raw) == 16 + (27+40000*6+20000)*8 + 32
    assert hashlib.sha256(raw[:-32]).digest() == raw[-32:]
    step, ng = struct.unpack_from('<QQ', raw)
    assert ng == 2 and path.name == f'frame-{step:06}.bin'
    f = np.frombuffer(raw, '<f8', offset=16, count=(len(raw)-48)//8)
    assert np.isfinite(f).all() and f[0] == 2*step
    b = f[27:-20000].reshape(40000, 6)
    area = f[-20000:]
    assert (b[:20000, [2, 5]] == 0).all() and 1e-12 < area.min() == f[8]
    assert area.max() <= np.pi*1.5**2+1e-8
    return f[:27], b, area, raw[-32:].hex()


def cores(x):
    labels = x.reshape(4, 10000, 3)
    current = labels
    while current.shape[1] > 256:
        r2 = np.sum((current-current.mean(1, keepdims=True))**2, axis=2)
        n = r2.shape[1]//2
        keep = np.argpartition(r2, n, axis=1)[:, :n]
        current = current[np.arange(4)[:, None], keep]
    center = current.mean(1)
    radii = np.linalg.norm(labels-center[:, None], axis=2)
    return center, np.partition(radii, 5000, axis=1)[:, 5000]


def log(base, job, two=False):
    lines = (base/f'pair-{job}.log').read_text().splitlines()
    assert lines[0] == 'pair-sim: OK' and lines[-1].startswith('END ')
    affinity = [json.loads(s[8:]) for s in lines if s.startswith('binding ')]
    assert len(affinity) == len({a['node'] for a in affinity}) == (2 if two else 1)
    assert all(len(set(a['cpus'])) == 48 for a in affinity)
    rows = [ast.literal_eval('['+s.split(' ', 2)[2].replace('] [', '],[')+']')
            for s in lines if s.startswith('FRAME ')]
    force = [float(s.split()[1]) for s in lines if s.startswith('AUDIT ')]
    assert len(force) == 2 and all(0 <= f < 0.03 for f in force)
    values = np.array([a for a, _, _ in rows])
    radius = np.array([r for _, r, _ in rows])
    assert np.isfinite(values).all() and values[:, 6].max() < 1e-5
    assert values[:, 8].min() > 0 and values[:, 10].max() < 1e-10
    return dict(job=job, force_relative_l2=force, cores=48*len(affinity),
                seconds=float(lines[-1].split()[-1]), frames=len(rows),
                steps=int(lines[-1].split()[1])), values, radius, rows


def review(base, dst):
    folder = base/'pair-1702'
    source, binary, *params = json.loads((folder/'config.json').read_text())
    assert params == ['2', '6000', '2', '10', '0.4'] and source.startswith('40499f82')
    result, values, radius, rows = log(base, 1702, True)
    files = sorted(folder.glob('frame-*.bin'))
    assert len(files) == len(rows) and result['steps'] == 10*(len(files)-1)
    assert np.array_equal(values[:, 0], np.arange(len(files))*20)
    hashes, small = [], []
    for path, (v, r, c) in zip(files, rows):
        a, b, area, checksum = frame(path)
        assert np.array_equal(np.r_[v, r, np.ravel(c)], a)
        center, half = cores(b[:, :3])
        assert np.allclose(center, c, atol=1e-9, rtol=0)
        assert np.allclose(half, r, atol=1e-9, rtol=0)
        assert np.allclose(np.linalg.norm(center[::2]-center[1::2], axis=1), a[1:3], atol=1e-9, rtol=0)
        hashes.append(checksum)
        small.append(np.mean(area < 0.03**2))
    inside = (values[:, 1] < 5) & (values[:, 2] < 10)
    start = np.flatnonzero(~inside)[-1]+1
    assert inside[-1] and np.all(inside[start:]) and values[-1, 0]-values[start, 0] >= 750
    assert not np.any(np.convolve(inside[:-1].astype(int), np.ones(39), mode="valid")==39)
    first = np.flatnonzero(np.diff(values[:, 1]) > 0)[0]
    widest = first + np.argmax(values[first:, 1])
    checks = {}
    for job, dt in ((1698, 2), (1700, 1), (1699, 2), (1701, 1), (1703, 2)):
        record, v, r, _ = log(base, job)
        assert record['steps']*dt == v[-1, 0]
        record.update(dt_myr=dt, end_myr=v[-1, 0])
        if job in (1698, 1700):
            delta = np.max(np.abs(r[:, :2]/r[0, :2]-1), axis=0)
            assert v[-1, 0] >= 500 and np.all(delta < [0.25, 0.15])
            record.update(maximum_fractional_radius_change=delta.tolist(), final_radius_kpc=r[-1, :2].tolist())
        elif job == 1703:
            assert np.array_equal(v[:, 0], values[:, 0])
            alone = r[:, :2]
            record.update(final_radius_kpc=alone[-1].tolist(), first_pass_radius_kpc=alone[first].tolist())
        else:
            assert v[-1, 0] == 24
            record.update(final_separation_kpc=v[-1, 1:3].tolist())
        checks[str(job)] = record
    def point(index):
        return dict(t_myr=values[index, 0], gas_kpc=values[index, 1], halo_kpc=values[index, 2],
                    half_mass_kpc=radius[index].tolist(), fraction_below_pressure_area=small[index])
    result.update(source=source, binary_sha256=binary.split()[0], controls=checks,
                  initial=point(0), first_pass=point(first), rebound=point(widest), compact_from=point(start),
                  final=point(-1), continuous_sample_span_myr=values[-1, 0]-values[start, 0],
                  compact_max_kpc=np.max(values[start:, 1:3], axis=0).tolist(),
                  max_force_imbalance=values[:, 10].max(), max_in_plane_drift_km_s=values[:, 6].max(),
                  max_relative_Lz_change=np.max(np.abs(values[:, 5]/values[0, 5]-1)),
                  min_area_kpc2=values[:, 8].min(), frame_sha256=hashes)
    csv = np.c_[values[:, :3], radius, alone, small, values[:, [6,8,10]]]
    dst.mkdir(parents=True, exist_ok=True)
    np.savetxt(dst/'history.csv', csv, delimiter=',', fmt='%.12g', comments='',
               header='t_myr,gas_kpc,halo_kpc,gas_a_r50,gas_b_r50,dm_a_r50,dm_b_r50,alone_gas_r50,alone_dm_r50,fraction_below_pressure_area,drift_km_s,min_area_kpc2,force_imbalance')
    (dst/'review.json').write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('frame_sha256','controls')}))


if __name__ == '__main__':
    review(*map(Path, sys.argv[1:]))
