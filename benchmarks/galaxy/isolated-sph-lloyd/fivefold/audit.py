"""Reduce already downloaded REANA histories. No solver runs here."""
from pathlib import Path
import argparse
import csv
import hashlib
import json
import sys
import numpy as np
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from movie import history
from measure import annuli, compare, KM, BINS


def sha(path):
    hasher = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            hasher.update(chunk)
    return hasher.hexdigest()


def verify(folder):
    meta = json.loads((folder/'verified.json').read_text())
    receipt = (folder/'out/receipt').read_text().splitlines()
    assert 'status 0' in receipt
    assert meta['inputs']['solver'] + '  solver' in receipt
    for name, key in [('progress', 'output_sha256'), ('snapshots', 'snapshots_sha256')]:
        assert sha(folder/'out'/name) == meta[key]
        assert meta[key] + '  ' + name in receipt
    return meta


def summary(folder, method, count, adaptive):
    meta = verify(folder)
    assert meta['args'] == ['./solver', method, '160x200', str(count),
                            'adaptive' if adaptive else '16', 'snapshots']
    lines = (folder/'out/progress').read_text().splitlines()
    rows = np.genfromtxt([s for s in lines if not s.startswith('BINS,')],
                         names=True, delimiter=',')
    dt = 0.375 if adaptive else 1.5/16
    steps = count*(4 if adaptive else 16)
    assert len(rows) == steps+1
    assert np.array_equal(rows['step'], np.arange(steps+1))
    assert np.array_equal(rows['time'], dt*np.arange(steps+1))
    assert all(np.isfinite(rows[name]).all() for name in rows.dtype.names)
    assert all(rows[name].min() > 0 for name in ('min_mass', 'min_sigma', 'min_pressure'))
    assert not rows['retries'].any()
    assert abs(rows['mass']/3e9-1).max() < 1e-9
    info = dict(workflow=meta['name'], duration_myr=1.5*count, elements=32000,
                frame_count=count+1, synchronizations=steps,
                max_relative_mass_drift=float(abs(rows['mass']/rows['mass'][0]-1).max()),
                angular_momentum_change=float(rows['lz'][-1]/rows['lz'][0]-1),
                energy_change=float(rows['energy'][-1]/rows['energy'][0]-1),
                minimum_pressure=float(rows['min_pressure'].min()),
                minimum_mass=float(rows['min_mass'].min()),
                final_mass_change_by_id=float(rows['initial_change'][-1]),
                final_rms_offset=float(rows['offset'][-1]))
    bins = [s.split(',')[1:] for s in lines if s.startswith('BINS,')]
    if adaptive:
        assert len(bins) == steps
        levels = np.array([b[5:] for b in bins], dtype=np.int64)
        assert levels.shape == (steps, 7) and np.all(levels >= 0)
        assert np.all(levels.sum(axis=1) == 32000)
        changes = 0
        for i, (b, hist) in enumerate(zip(bins, levels), 1):
            window, ticks, updates, changed = map(int, b[:4])
            assert window == i and ticks == 1 << int(np.flatnonzero(hist)[-1])
            assert updates == int(hist @ (2**np.arange(7)))
            assert dt/ticks <= float(b[4]) and np.isfinite(float(b[4]))
            assert (changed == 0 if i == 1 else 0 <= changed <= 32000)
            changes += changed
        assert np.sum(levels.sum(axis=0) > 0) >= 2
        info.update(finest_ticks=sum(int(b[1]) for b in bins),
                    local_updates=sum(int(b[2]) for b in bins),
                    owner_level_changes=changes,
                    windows_with_multiple_levels=int(np.sum((levels > 0).sum(axis=1)>1)),
                    populated_windows_by_dt_myr={str(dt/2**level):int((col>0).sum())
                        for level, col in enumerate(levels.T) if col.max()},
                    average_population_by_dt_myr={str(dt/2**level):float(col.mean())
                        for level, col in enumerate(levels.T) if col.max()})
    else:
        assert not bins
    start, half, end = None, None, None
    max_face_error = 0.
    angles = []
    samples = []
    for k, (t, p, edges) in enumerate(history(folder/'out/snapshots')):
        assert t == 1.5*k and p.shape == (32000,9)
        assert (len(edges) == 0) == (method == 'sph')
        assert abs(p[:, :2]).max() <= 18.0001
        if method == 'lloyd':
            assert len(edges) > len(p) and abs(edges).max() <= 18.0001
            # At the midpoint of each exported internal face the nearest
            # two generators should be equidistant to export precision.
            dist, _ = cKDTree(p[:,:2]).query(edges.mean(axis=1, dtype=float), k=2, workers=4)
            max_face_error = max(max_face_error, float((dist[:,1]-dist[:,0]).max()))
            assert max_face_error < 1e-5
        p = p.astype(float)
        row = rows[k*(4 if adaptive else 16)]
        mass = p[:,4]
        lz = mass @ (p[:,7]*p[:,3]-p[:,8]*p[:,2])
        assert abs(mass.sum()/row['mass']-1) < 1e-6 and abs(lz/row['lz']-1) < 1e-6
        if k == 0:
            start = p
            initial_radii = np.hypot(*p[:,:2].T)
            initial_ring = (initial_radii >= 5.5) & (initial_radii < 6.5)
        elif method == 'sph':
            np.testing.assert_array_equal(mass, start[:,4])
        angles.append(np.arctan2(p[initial_ring,1],p[initial_ring,0]))
        if t == 144:
            half = p
        r = np.hypot(*p[:,7:9].T)
        order = np.argsort(r)
        rhalf = r[order[np.searchsorted(mass[order].cumsum(), mass.sum()/2)]]
        ring = (r >= 5.5) & (r < 6.5)
        v = (p[ring,7]*p[ring,3]-p[ring,8]*p[ring,2])/r[ring]/KM
        speed = float(np.average(v, weights=mass[ring]))
        samples.append([t,len(edges),float(rhalf),speed,float(row['mass']),
                        float(row['lz']),float(row['energy']),float(row['offset'])])
        end = p
    assert len(samples) == count+1
    unwrapped = np.unwrap(angles, axis=0)
    turns = np.average((unwrapped[-1]-unwrapped[0])/(2*np.pi), weights=start[initial_ring,4])
    info.update(final_half_mass_radius_kpc=samples[-1][2], final_ring_kms=samples[-1][3],
                initial_ring_turns=float(turns), total_edges=sum(s[1] for s in samples),
                min_edges=min(s[1] for s in samples), max_edges=max(s[1] for s in samples))
    if method == 'lloyd':
        info['max_face_midpoint_distance_difference_kpc'] = max_face_error
    return dict(info=info, start=start, half=half, end=end, samples=samples, bins=bins)


def compare_ids(a, b):
    delta = a['end'][:, :2]-b['end'][:, :2]
    sep = np.sqrt(np.average(np.sum(delta**2, axis=1), weights=a['start'][:,4]))
    return dict(**compare(a['end'], b['end']), id_rms_kpc=float(sep),
                rotation_difference_kms=a['info']['final_ring_kms']-b['info']['final_ring_kms'])


def run(root, stage, out):
    out.mkdir(parents=True, exist_ok=True)
    old = json.loads((HERE.parent/'provenance.json').read_text())['workflows']['preview']
    count = 2 if stage == 'short' else 192
    results = {}
    runs = {}
    for method in ('sph','lloyd'):
        folder = Path(str(root)+stage+method)
        path = folder/'adaptive'
        case = runs[method] = summary(path, method, count, True)
        results[method] = case['info']
        if stage == 'short':
            original = verify(folder/'original')
            assert original['args'] == ['./solver', method,'80','1','6','snapshots']
            assert original['snapshots_sha256'] == old[method]['snapshots_sha256']
            fixed = summary(folder/'fixed', method, count, False)
            np.testing.assert_array_equal(fixed['start'], case['start'])
            results[method+'_fixed'] = fixed['info']
            results[method+'_vs_fixed'] = compare_ids(case, fixed)
        else:
            short = Path(str(root)+'short'+method)/'adaptive'
            assert verify(short)['inputs'] == verify(path)['inputs']
            for name in ('progress','snapshots'):
                data=(short/'out'/name).read_bytes()
                with (path/'out'/name).open('rb') as src:
                    assert src.read(len(data)) == data
        with (out/(method+'-clocks.csv')).open('w') as stream:
            writer = csv.writer(stream, lineterminator='\n')
            writer.writerow(['window','ticks','updates','changed','min_bound_myr',
                             *[f'level{k}' for k in range(7)]])
            writer.writerows(case['bins'])
        with (out/(method+'-frames.csv')).open('w') as stream:
            writer = csv.writer(stream, lineterminator='\n')
            writer.writerow(['time_myr','edges','half_mass_radius_kpc','ring_kms','mass_solar',
                             'angular_momentum','energy','normalized_offset'])
            writer.writerows(case['samples'])
    a, b = runs.values()
    np.testing.assert_array_equal(a['start'][:,:5],b['start'][:,:5])
    results['end'] = compare_ids(a,b)
    if stage == 'full':
        results['at_144_myr'] = compare(a['half'],b['half'])
        with (out/'profiles.csv').open('w') as stream:
            writer = csv.writer(stream, lineterminator='\n')
            writer.writerow(['r_in_kpc','r_out_kpc','sph_144','lloyd_144','sph_288','lloyd_288'])
            area = np.pi*np.diff(BINS**2)*1e6
            cols = [annuli(q)/area for q in (a['half'], b['half'], a['end'], b['end'])]
            writer.writerows(zip(BINS[:-1],BINS[1:],*cols))
    report = json.dumps(results,indent=2,allow_nan=False)
    (out/'measurements.json').write_text(report+'\n')
    print(report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path,help='REANA folder prefix ending in the 8-character revision')
    parser.add_argument('stage',choices=('short','full'))
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    run(args.root,args.stage,args.out)
