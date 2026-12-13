"""Measure clustering at one epoch after verifying a six-case restart."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import sys
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

sys.path.append(str(Path(__file__).resolve().parents[1]))
from replay_gravity_time_bins import PLAN, pin, read_particles, require, save
from review_matched_box import compare_power, fourier, friends, independent_modes

LABELS = ['shared', 'block', 'block_half', 'coarse', 'half', 'quarter']
PROTOCOL = 'de6e2b07dc986cfd54acf0fc10ed5eed48f456705a2d2dec93c67f40b5ddf681'


def fof_labels(x, mass, ids, length, ratio):
    # The archived group catalogue retains sizes and leaders only. Reconstruct
    # the partition and check it against that independent catalogue.
    groups, linking = friends(x, mass, ids, length, ratio)
    pairs = cKDTree(x, boxsize=length).query_pairs(linking, output_type='ndarray')
    graph = coo_matrix((np.ones(len(pairs), dtype=bool), (pairs[:, 0], pairs[:, 1])), shape=(len(x), len(x)))
    count, labels = connected_components(graph, directed=False)
    sizes = np.bincount(labels)
    leaders = np.full(count, np.iinfo(np.uint64).max, dtype=np.uint64)
    np.minimum.at(leaders, labels, ids)
    require(sorted(zip(leaders.tolist(), sizes.tolist())) ==
            sorted((g['leader'], g['particles']) for g in groups), 'FoF inventory mismatch')
    return labels


def extract(directory, name, receipt, window, protocol):
    record = receipt['cases'][name]
    path = directory/record['path']
    require(record['endpoint'] == pin(path), 'changed snapshot')
    p = read_particles(path, window, window['end'])
    length = window['length_mpc_over_h']
    x = np.column_stack([p[axis] for axis in 'xyz'])
    labels = fof_labels(x, p['mass'], p['id'], length,
                        protocol['haloes']['linking_length_over_spacing'])
    modes = np.concatenate(independent_modes(protocol['power']['mode_edges']))
    cpus = sorted(os.sched_getaffinity(0))
    require(len(cpus) == 8, 'expected eight dedicated cores')
    with ThreadPoolExecutor(max_workers=8) as pool:
        def transform(vectors):
            return fourier(x, p['mass'], length, vectors)
        spectrum = np.concatenate(list(pool.map(transform, np.array_split(modes, 8))))
    require(np.isfinite(spectrum).all(), 'nonfinite Fourier coefficients')
    np.savez(directory/(name+'.npz'), ids=p['id'], mass=p['mass'], labels=labels,
             spectrum=spectrum, cpus=cpus, endpoint=pin(path)['sha256'])
    print(name, len(modes), len(labels), flush=True)


def pairs(sizes):
    return int(np.sum(sizes.astype(np.int64)*(sizes-1)//2))


def membership(labels, ref, edges):
    sizes = np.bincount(labels)
    keep = sizes[labels] >= edges[0]
    baseline = np.bincount(ref)[ref] >= edges[0]
    both = keep & baseline
    joint = np.column_stack((labels[both], ref[both]))
    shared = pairs(np.unique(joint, axis=0, return_counts=True)[1])
    c, r = (pairs(np.bincount(a[b])) for a, b in [(labels, keep), (ref, baseline)])
    require(0 <= shared <= min(c, r), 'overlap bounds')
    return dict(counts=np.histogram(sizes, bins=edges)[0].tolist(), particles=int(keep.sum()),
                entered=int((keep & ~baseline).sum()), left=int((baseline & ~keep).sum()),
                same_group_pairs=c, reference_pairs=r, common_pairs=shared,
                added_pairs=c-shared, lost_pairs=r-shared)


def reduce(directory, receipt, window, protocol):
    power, halo = protocol['power'], protocol['haloes']
    length = window['length_mpc_over_h']
    results, seen = {}, set()
    for name in LABELS:
        with np.load(directory/(name+'.npz'), allow_pickle=False) as data:
            cpus = set(data['cpus'].tolist())
            require(len(cpus) == 8 and seen.isdisjoint(cpus), 'overlapping teams')
            seen.update(cpus)
            endpoint = str(data['endpoint'])
            require(endpoint == receipt['cases'][name]['endpoint']['sha256'], 'endpoint hash')
            if name == 'shared':
                ids, masses, labels, reference = (data[k] for k in ('ids', 'mass', 'labels', 'spectrum'))
            require(np.array_equal(ids, data['ids']) and np.array_equal(masses, data['mass'])
                    and np.all(masses == masses[0]), 'shared equal-mass catalogue')
            candidate = data['spectrum']
            entries, offset = [], 0
            edges = power['mode_edges']
            for low, high, group in zip(edges, edges[1:], independent_modes(edges)):
                part = slice(offset, offset + len(group))
                row = compare_power(candidate[part], reference[part], length, length**3/len(ids),
                                    power, power['comparisons']['rust_time'])
                row.update(low=low, high=high, signed=row['candidate_power']/row['reference_power']-1)
                entries.append(row)
                offset += len(group)
            require(offset == len(candidate) == len(reference), 'incomplete bands')
            results[name] = dict(endpoint=endpoint, power=entries,
                                 groups=membership(data['labels'], labels, halo['count_edges']))
    identity = results['shared']
    require(all(row['signed'] == 0. for row in identity['power']) and
            identity['groups']['added_pairs'] == identity['groups']['lost_pairs'] == 0, 'self check')
    return dict(job=os.environ['SLURM_JOB_ID'], scales=halo['count_edges'], cases=results,
                source=receipt['source'], clock_job=receipt['job'], receipt=pin(directory/'result.json'),
                protocol=PROTOCOL, driver=pin(Path(__file__)), inputs=pin(Path('structure.sha256')))


if __name__ == '__main__':
    directory = Path(sys.argv[1])
    receipt = json.loads((directory/'result.json').read_bytes())
    plan = json.loads(PLAN.read_bytes())
    window = plan['windows']['box64']
    require(receipt['passed'] and receipt['plan'] == pin(PLAN)
            and receipt['input'] == window['input'] and set(receipt['cases']) == set(LABELS),
            'clock prerequisite')
    raw = Path('resolved-protocol.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest() == PROTOCOL, 'unregistered protocol')
    protocol = json.loads(raw)
    if sys.argv[2] == 'measure':
        extract(directory, LABELS[int(os.environ['SLURM_PROCID'])], receipt, window, protocol)
    elif sys.argv[2] == 'review':
        save(directory/'structure.json', reduce(directory, receipt, window, protocol))
    else:
        raise ValueError('unknown action')
