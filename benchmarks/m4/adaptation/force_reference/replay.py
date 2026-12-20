"""Audit one force snapshot against a direct periodic band sum."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from reference import acceleration, continuum, grid, half_modes, near, particle_cic
from verify_density import entity, history
from verify_owners import require


def rms(a):
    return float(np.sqrt(np.mean(np.sum(a*a, axis=-1))))


def parse(rows, side, index, active):
    def take(*prefix):
        fields = next(rows).split()
        require(fields[:len(prefix)] == list(map(str, prefix)), "unexpected record")
        return fields[len(prefix):]

    count = len(active)
    time, = take("FRAME", index, side, count, 64)
    require(float(time) == (index+1)*2**-20, "time")
    labels, mass, sites, volumes, particles = [], [], [], [], []
    for i in range(count):
        namespace, number, m, x, y, z, v = take("GAS", i)
        labels.append(entity(int(namespace), int(number)))
        mass.append(float(m))
        sites.append([float(x), float(y), float(z)])
        volumes.append(float(v))
    require(set(labels) == active, "gas identity")
    for i in range(64):
        m, x, y, z = take("DM", i, 98, i)
        require(float(m) == 1/16, "particle mass")
        mass.append(float(m))
        particles.append([float(x), float(y), float(z)])
    mass, sites, volumes, particles = map(np.array, (mass, sites, volumes, particles))
    for pos in (sites, particles):
        require((pos >= 0).all() and (pos < 1).all(), "periodic coordinates")
    require((mass > 0).all() and (volumes > 0).all(), "positive state")
    near(volumes.sum(), 1., "periodic volumes")
    points = particle_cic(particles, side)
    output = {}
    for law in ("volume", "transport"):
        require(not take("LAW", law), "law")
        weights = np.zeros((count, side**3))
        for i in range(count):
            n, *pairs = take("WEIGHT", i)
            nodes = list(map(int, pairs[::2]))
            require(0 < int(n) == len(set(nodes)) == len(nodes) == len(pairs)/2
                    and min(nodes) >= 0 and max(nodes) < side**3, "node ledger")
            weights[i, nodes] = list(map(float, pairs[1::2]))
        require((weights >= 0).all(), "negative weight")
        near(weights.sum(axis=1), 1., "gas assignment")
        field = np.array([list(map(float, take("ACC", i))) for i in range(len(mass))])
        require(field.shape == (len(mass), 3) and np.isfinite(field).all(), "accelerations")
        output[law] = (np.vstack((weights, points)), field)
    require(not take("END", index), "end")
    fit = take("FIT", index, side)
    actual = output["volume"][1]-output["transport"][1]
    require(len(fit) == 5, "fit metadata")
    near(np.array([rms(actual[:count]), rms(actual[count:])]),
         np.array(list(map(float, fit[-2:]))), "matched acceleration sensitivity")
    take("DENSITY", index)
    return sites, volumes, particles, mass, output


def metrics(field, target, n):
    errors = field-target
    return {source: {species: rms(e[sl]) for species, sl in
                     (("gas", slice(None, n)), ("dm", slice(n, None)))}
            for source, e in zip(("gas", "dm", "total"), errors, strict=True)}


def measure(frame, side):
    sites, volumes, particles, mass, laws = frame
    n = len(sites)
    k = half_modes(side)
    direct, quadrature = continuum(sites, volumes, particles, k)
    coefficients, replay = {}, {}
    for name, (weights, expected) in laws.items():
        field, coefficients[name] = grid(weights, mass, side, k)
        replay[name] = near(field, expected, "native PM force")
    bands = {}
    for limit in sorted({1, side//2-1}):
        use = np.max(np.abs(k), axis=1) <= limit
        ref = acceleration(k[use], direct[:, use], mass, n)
        require(int(use.sum())*2 == (2*limit+1)**3-1, "interior shell")
        result = dict(reference=metrics(ref, 0., n))
        for name, rows in coefficients.items():
            field = acceleration(k[use], rows[:, use], mass, n)
            result[name] = metrics(field, ref, n)
        result["delta"] = {s: {t: result["transport"][s][t]-result["volume"][s][t]
                                for t in ("gas", "dm")} for s in ("gas", "dm", "total")}
        # The gas representation cannot change particle-particle forces.
        near(result["delta"]["dm"]["dm"], 0., "changed DM-only force")
        bands[str(limit)] = result
    return dict(cells=n, quadrature=quadrature, replay=replay, bands=bands)


def read(data, side, stop, index):
    text = data.decode("ascii").splitlines()
    records = [row for row in text if row.startswith("DENSITY ")]
    blocks = history(records, pilot=stop == "one")["blocks"]
    require(0 <= index < len(blocks), "snapshot index")
    active = {entity(40, i) for i in range(64)}
    rows = iter(text)
    result = None
    for i, block in enumerate(blocks):
        if block["action"] == "Merge":
            active.remove(block["site"])
        elif block["action"] == "Split":
            active.add(block["site"])
        frame = parse(rows, side, i, active)
        if i == index:
            result = frame
    require(next(rows, None) is None, "trailing data")
    return result


def compare(src, side, stop, index):
    jobs = []
    first = None
    for t in (1, 4):
        folder = src/f"{side}-{stop}-{t}"
        job, *args = (folder/"job").read_text().split()
        require(job.isdigit() and args == [str(side), stop, str(t)], "wrong case")
        jobs.append(int(job))
        sums = {file: digest for digest, file in
                (row.split() for row in (folder/"output.sha256").read_text().splitlines())}
        require(set(sums) == {"trace", "records", "job", "err", "result"}, "output list")
        for file in sums:
            require(sha256((folder/file).read_bytes()).hexdigest() == sums[file], "changed output")
        require(not (folder/"err").read_bytes(), "nonempty errors")
        if first is None:
            first = sums
        for key in ("trace", "records", "result"):
            require(sums[key] == first[key], "thread mismatch")
    require(jobs[0] != jobs[1], "repeated job")
    data = (folder/"trace").read_bytes()
    frame = read(data, side, stop, index)
    result = measure(frame, side)
    return dict(side=side, stop=stop, index=index, jobs=jobs, trace=first["trace"],
                checkpoint=first["result"], **result)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("src", type=Path)
    cli.add_argument("side", type=int, choices=(4, 8, 16))
    cli.add_argument("stop", choices=("one", "end"))
    cli.add_argument("index", type=int)
    args = cli.parse_args()
    print(json.dumps(compare(args.src, args.side, args.stop, args.index),
                     allow_nan=False, sort_keys=True, indent=2))
