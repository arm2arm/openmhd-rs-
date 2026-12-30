"""Read-only extraction of host samples from existing archives, no evolution."""

import gzip
import hashlib
import json
from pathlib import Path
import sys

from sampling import BOX, KEEP, density_factor, probe, require

HERE = Path(__file__).resolve().parent
COSMO = HERE.parent
GAS = COSMO / "gas-box"
CLOCKS = ("coarse", "fine", "local", "joint")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def collisionless(root):
    path = root / "parent.gz"
    require(sha(path) == "11039a74ea3be466c6ffc008aa0a72ce57e08c252b0a86dc7d8f6831edb9344a",
            "A parent archive")
    parent = json.loads(gzip.decompress(path.read_bytes()))
    source = COSMO / "nonlinear-clock/softening/histories/full.json.gz"
    history = json.loads(gzip.decompress(source.read_bytes()))
    require(parent["a"] == 1 and parent["box"] == 100 and parent["cutoff"] == KEEP and
            parent["linking_ratio"] == .2 and parent["solver"] == history["binary"], "C1 units")
    epochs = []
    edges = [64, 128, 256, 512, 1024, 2048, 4096]
    for e in history["epochs"]:
        counts = {name: [r["bins"][str(b)]["groups"] for b in edges]
                  for name, r in e["snapshots"].items()}
        require(len(counts) == 12, "clock matrix")
        epochs.append(dict(a=e["scale_factor"], counts=counts))
    groups = {}
    for clock in CLOCKS:
        require(parent["inputs"][clock]["snapshot"] ==
                history["epochs"][-1]["snapshot_sha256"]["eps020-"+clock], "wrong input")
        groups[clock] = [[g["fof"]["count"], *g["centre"]] for g in parent["catalogues"][clock]]
    return dict(parent_sha256=sha(path), history_sha256=sha(source), epochs=epochs, edges=edges,
                catalogues=groups, mass=parent["particle_mass"], inputs=parent["inputs"])


def load_geometry(root):
    p = root / "parent_halo.py"
    require(sha(p) == "31518a14084135acd2ab3d2a727ac58232d20dd4869ebd017d6fe151c6e5544d",
            "A geometry reader")
    sys.path[:0] = [str(root), str(GAS / "arepo")]
    import compare
    import parent_halo
    return compare, parent_halo


def extract_one(compare, parent, path, side, code, threshold, endpoints):
    import numpy as np
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree

    state = (compare.arepo if code == "arepo" else compare.read)(path)
    a, dark, gas = float(state["a"]), state["dark"], state["gas"]
    n = side**3
    dm = float(dark["mass"][0])
    require(len(dark["mass"]) == len(gas["mass"]) == n and dm > 0 and
            np.all(dark["mass"] == dm), "particle sampling")
    require(all(np.isfinite(gas[k]).all() and (gas[k] > 0).all() for k in ("mass", "volume")),
            "gas sampling")
    x = dark["place"] % BOX
    pairs = cKDTree(x, boxsize=BOX).query_pairs(.2*BOX/side, output_type="ndarray")
    graph = coo_matrix((np.ones(len(pairs), bool), pairs.T), (n, n))
    labels = connected_components(graph, directed=False)[1]
    sizes = np.bincount(labels)
    if endpoints:
        archive, expected_hash = endpoints
        require(sha(path) == expected_hash, "endpoint hash")
        require(sorted(sizes.tolist(), reverse=True)[:10] == archive["largest"] and
                np.count_nonzero(sizes >= 100) == archive["halos"], "FoF replay")
    retained = np.flatnonzero(sizes[labels] >= KEEP)
    particles = [parent.Particle(int(i), dm, tuple(x[i].tolist()), int(labels[i]), "uniform")
                 for i in retained]
    haloes = parent.Catalogue(particles, BOX, KEEP).catalogue() if particles else []
    require(len(haloes) == np.count_nonzero(sizes >= KEEP), "host inventory")
    tree = cKDTree(gas["place"] % BOX, boxsize=BOX)
    hosts = []
    for halo in haloes:
        r = halo["r90"]
        ix = tree.query_ball_point(halo["centre"], r, return_sorted=True)
        hosts.append(dict(row=halo["leader"], n=halo["fof"]["count"], r90=r,
                          sample=probe(gas["mass"][ix].tolist(), gas["volume"][ix].tolist(),
                                       r, a, threshold)))
    rho = gas["mass"] / gas["volume"] * density_factor(a)
    return dict(code=code, side=side, a=a, snapshot=path.name, sha256=sha(path), dm=dm,
                retained_from=KEEP, hosts=hosts, max_density=float(rho.max()),
                above=int(np.count_nonzero(rho > threshold)))


def series(root, code):
    compare, parent = load_geometry(root)
    source = COSMO / "source-transfer/rows/early1.txt"
    threshold = json.loads(source.read_bytes())["start"]["constants"][0]
    rows = []
    hashes = {}
    for side in (32, 64):
        manifest = root / f"apertures-{side}.json"
        pins = json.loads(manifest.read_bytes())["sha256"]
        result = GAS / f"arepo/rows/arepo-{side}.json"
        require(sha(result) == pins["archive"], "archived comparison")
        hashes[str(side)] = dict(aperture=sha(manifest), published=sha(result))
        files = (sorted((root / f"raw/arepo-{side}/output").glob("snap_*.hdf5"))
                 if code == "arepo" else
                 sorted((root / f"raw/collapsing-{side}").glob("a-*.bin")))
        if side == 64 and code == "ours":
            require(files[0].name == "a-0.0156.bin", "initial record")
            files = files[1:]
        require(len(files) == (1 if side == 32 else 12), "snapshot count")
        for f in files:
            endpoints = (json.loads(result.read_bytes())[code], pins[code]) if f == files[-1] else None
            rows.append(extract_one(compare, parent, f, side, code, threshold, endpoints))
    return dict(code=code, threshold=threshold, threshold_source=sha(source), snapshots=rows,
                pins=hashes, reader=sha(Path(compare.__file__)), judge=sha(GAS / "judge.py"),
                geometry=sha(Path(parent.__file__)))


if __name__ == "__main__":
    folder, task = Path(sys.argv[1]).resolve(), sys.argv[2]
    require(task in ("ours", "arepo", "c1"), "task")
    data = collisionless(folder) if task == "c1" else series(folder, task)
    print(json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False))
