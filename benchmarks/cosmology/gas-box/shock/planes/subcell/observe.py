"""Coarse jump estimates against independent mass-overlap integrals of a cold sheet."""
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

from restrict import describe, p, project
from piece import State, TOL, check, observed, partition, reconstruct, save


def estimate(states, f):
    sp = reconstruct(*states)
    result = dict(stencil=[s.report() for s in states], reason=sp.reason,
                  available=states[1].k, supported=sp.supported)
    if sp.supported:
        result.update(asdict(sp), error=sp.f-f, usable_ratio=sp.used/sp.needed,
                      available_ratio=states[1].k/sp.needed)
    return result


def compare(x, m, v, energy, stored, ref):
    width = np.diff(x)
    heat = m*(energy-v**2/2)
    entropy = m*np.log10(heat/(m*p.COLD*(m/(p.PART*width))**(p.GAMMA-1)))
    native, fine = describe((x, m, heat, entropy), v, ref, local=False)
    for k in (*p.PROFILES, "front_mass", "front_place", "jump"):
        check(p.plain(fine[0][k]) == stored[k], "native "+k)
    (edges, mass, coarse_heat, _), vel, _, dual, budget = project(x, m, v, energy, 64)
    stride = len(m)//64
    V = np.diff(edges)/mass
    e = coarse_heat/mass
    out = {}
    for key, direction in (("plus", 1), ("minus", -1)):
        # Gas layer zero begins at the periodic fold. On the minus side the
        # first outward layer is 63, with inward velocity positive in x.
        metrics = native["sides"][key]["metrics"]
        position = 32*metrics["front_mass"]
        i = int(position)
        f = position-i
        check(0 < i < 31 and 0 < f < 1, "interior crossing")
        exact, obs = [], []
        for j in (i-1, i, i+1):
            b = (j if direction > 0 else 63-j)
            sl = slice(b*stride, (b+1)*stride)
            var = (m[sl]*(v[sl]-vel[b])**2).sum()/(2*mass[b])
            exact.append(State(V[b], e[b], -direction*vel[b], var))
            l, r = ((direction*j) % 64, (direction*(j+1)) % 64)
            obs.append(observed(V[b], e[b], -direction*dual[l], -direction*dual[r]))
        ids = range(i*stride, (i+1)*stride)
        if direction == -1:
            ids = [-1-index for index in ids]
        states = [State(width[z]/m[z], heat[z]/m[z], -direction*v[z]) for z in ids]
        integ = partition([m[z] for z in ids], states, f)
        all_gas = integ["all"]
        primary = exact[1]
        agreement = max(abs(all_gas[k]/all_gas["mass"]-a) for k, a in
                        zip(("volume", "heat", "momentum", "variance"),
                            (primary.V, primary.e, primary.u, primary.k)))
        check(agreement <= TOL and abs(integ["down"]["mass"]/all_gas["mass"]-f) <= TOL,
              "coarse primal identity")
        out[key] = dict(i=i, f=f, native=metrics, agreement=agreement, moments=integ,
                        between_fraction=integ["between"]/all_gas["variance"],
                        primal=estimate(exact, f), observable=estimate(obs, f))
    return dict(sides=out, budget=budget)


def main(tag):
    _, size, key = tag.split("-")
    path = Path(tag+".npz")
    digest = sha256(path.read_bytes()).hexdigest()
    check(digest == json.loads(Path("provenance.json").read_bytes())["states"][path.name], "digest")
    stored = json.loads(Path(f"reference-{size}.json").read_bytes())[key]
    ref = json.loads(Path("reference-4096.json").read_bytes())[key]
    with np.load(path, allow_pickle=False) as data:
        check(float(data["a"]) == float(key) and data["m"].size == int(size), "identity")
        result = compare(*(data[k] for k in ("x", "m", "v", "energy")), stored, ref)
    save("summary.json", dict(tag=tag, digest=digest, numpy=np.__version__, **result))
    for side, row in result["sides"].items():
        print(tag, side, row["i"], row["f"], row["observable"]["reason"],
              row["observable"].get("f"), row["between_fraction"])


if __name__ == "__main__":
    main(sys.argv[1])
