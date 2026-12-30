"""One REANA command per input pair, output snapshot or final comparison."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import h5py
import numpy as np

from cosmic_groups import require
from lineage import (INITIAL, TOL, WIDTH, Overlap, away, components, descendant, epoch,
                     native, pack, parents, permutation, strict_floors, tracked, unpack,
                     validate_parent)

BUILD = b"351aa8111a32e2e7433866bf8367ab7eba155d39"
ORIGINS = {32: "1df7c08f1a2f6d460eab01c9ff721e1de99fe439d9458d3edec88cc89243a7c6",
           64: "5eb049544a03564b3bd4d959cde284a9c5eed86f123addd8efbe14461cb25976"}


def read_reference(path, side, opening=False):
    n = side**3
    with h5py.File(path) as f:
        h = f["Header"].attrs
        a = float(h["Time"])
        fields = {"BoxSize": WIDTH, "Omega0": .308, "OmegaLambda": .692, "HubbleParam": .678,
                  "OmegaB" if opening else "OmegaBaryon": .0482, "Redshift": 1/a-1,
                  "NumFilesPerSnapshot": 1, "Flag_DoublePrecision": 1}
        if not opening:
            require(h["Git_commit"] == BUILD, "reference build")
            fields.update(UnitLength_in_cm=3.085678e24, UnitMass_in_g=1.989e43,
                          UnitVelocity_in_cm_per_s=1e5)
        for k, expected in fields.items():
            require(np.isclose(h[k], expected, rtol=TOL, atol=TOL), k)
        for name in ("NumPart_ThisFile", "NumPart_Total"):
            require(np.array_equal(h[name], [n, n, 0, 0, 0, 0]), name)
        p = f["PartType1"]
        sequence = permutation(p["ParticleIDs"][:], n)
        mass = p["Masses"][:] if "Masses" in p else np.full(n, h["MassTable"][1])
        require(mass.shape == (n,) and np.all(mass == mass[0]) and mass[0] > 0, "dark mass")
        dark = np.column_stack((mass, p["Coordinates"][:], p["Velocities"][:]))[sequence]
        require(dark.shape == (n, 7) and np.isfinite(dark).all(), "reference particles")
        return a, dark, sequence


def initial():
    starts = []
    output = {}
    for side in (32, 64):
        n = side**3
        raw = Path(f"start{side}.bin").read_bytes()
        digest = sha256(raw).hexdigest()
        require(digest == ORIGINS[side], "registered origin")
        a, dm = native(raw, n, True)
        b, ref, order = read_reference(f"ics{side}.hdf5", side, True)
        require(a == b == INITIAL and np.array_equal(dm[:, :4], ref[:, :4])
                and np.array_equal(dm[:, 4:]/a**1.5, ref[:, 4:]), "initial dark conversion")
        gas = np.frombuffer(raw, "<f8", 16*n, 48).reshape(n, 16)
        offset = abs(away(dm[:, 1:4]-gas[:, :3])-WIDTH/(2*side)).max()
        require(offset <= TOL, "species offset")
        starts.append(dm)
        output[side] = dict(origin=digest, max_offset_error=float(offset),
                            particle_mass=float(dm[0, 0]), particles=n,
                            ids_out_of_order=int(np.sum(order != np.arange(n))))
    parent, errors = parents(*starts, 32)
    try:
        validate_parent(np.roll(parent, 1), *starts, 32)
    except ValueError as exc:
        require(str(exc) == "parent conservation", "shifted negative control")
    else:
        raise ValueError("shifted mapping accepted")
    return dict(openings=output, errors=errors, shifted_rejected=True,
                mapping=pack(parent, 8, "payload.gz"))


def catalogue(a, positions, side, order, mass, center=None):
    labels = components(positions, side)
    n = side**3
    sizes = np.sort(np.bincount(labels))[::-1]
    result = dict(a=a, side=side, particle_mass=mass, components=int(np.sum(sizes > 0)),
                  ids_out_of_order=int(np.sum(order != np.arange(n))), top=sizes[:10].tolist(),
                  native_counts={cut: int(np.sum(sizes >= cut)) for cut in (64, 100)})
    if center is not None:
        d2 = np.sum(away(positions-center)**2, axis=1)
        anchor = int(np.argmin(d2))
        leader = int(labels[anchor])
        result["anchor"] = dict(id=n+anchor+1, leader=n+leader+1,
                                separation_mpc_h=float(np.sqrt(d2[anchor])),
                                members=(n+1+np.flatnonzero(labels == leader)).tolist())
    result["mapping"] = pack(labels, 1, "payload.gz")
    return result


def snapshot(side, index):
    require(index in (4, 11), "unsupported reference epoch")
    a, dark, order = read_reference("state.hdf5", side)
    epoch(a, .2 if index == 4 else 1.)
    center = None
    if index == 11:
        require(abs(a-1.) <= 1e-6, "endpoint")
    else:
        record = json.loads(Path("z4.json").read_bytes())
        require(record["anchor"] == 126830 and record["a"] == .2, "anchor origin")
        center = record["position"]
    result = catalogue(a, dark[:, 1:4], side, order, float(dark[0, 0]), center)
    if index == 11:
        earlier = json.loads(Path("published.json").read_bytes())["arepo"]
        require(result["top"] == earlier["largest"]
                and result["native_counts"] == {64: {32: 35, 64: 254}[side], 100: earlier["halos"]},
                "published census")
    return dict(result, index=index, code=BUILD.decode())


def native_catalogue(side, origin, state, sidecar):
    opening = Path(origin).read_bytes()
    require(sha256(opening).hexdigest() == ORIGINS[side], "matched native origin")
    a, dark, order = tracked(opening, Path(state).read_bytes(), Path(sidecar).read_bytes(), side**3)
    require(np.all(dark[:, 0] == dark[0, 0]), "unequal native particles")
    result = catalogue(a, dark[:, 1:4], side, order, float(dark[0, 0]))
    return dict(result, code="DXID0001", origin=ORIGINS[side])


def compare(parent, labels, masses, reference=False):
    overlap = Overlap(*labels, parent)
    report = {}
    for count in (64, 100):
        cuts = (count, 8*count)
        strict = strict_floors(count, *masses)
        result = overlap.selection(*cuts)
        exact = overlap.selection(*strict)
        if reference:
            expected = {64: [35, 38], 100: [29, 30]}[count]
            require(result["eligible"] == exact["eligible"] == expected, "mass floor")
        same = dict(result, cuts=None) == dict(exact, cuts=None)
        report[count] = dict(nominal=result, strict_cuts=strict, same=same,
                             strict_if_changed=None if same else exact)
    return report


def load_map(name):
    meta = json.loads(Path(name+".json").read_bytes())
    return meta, unpack(meta["mapping"], name+".gz")


def joined(reference=True):
    info, parent = load_map("initial")
    out = {}
    groups = {}
    for key in ("004", "011") if reference else ("native",):
        states, labels = zip(*(load_map(f"{key}-{s}") for s in (32, 64)))
        masses = [s["particle_mass"] for s in states]
        for side, state in zip((32, 64), states):
            require(state["side"] == side and state["particle_mass"]
                    == info["openings"][str(side)]["particle_mass"], "wrong resolution or mass")
            if reference:
                require(state["code"] == BUILD.decode() and state["index"] == int(key), "source")
            else:
                require(state["code"] == "DXID0001" and state["origin"] == ORIGINS[side],
                        "native receipt")
        epoch(states[0]["a"], states[1]["a"])
        groups[key] = labels
        out[key] = dict(a=[s["a"] for s in states], mass_cuts=compare(
                        parent, labels, masses, reference and key == "011"))
        if key == "004":
            leaders = [s["anchor"]["leader"]-s["side"]**3-1 for s in states]
            out[key]["source_location"] = Overlap(*labels, parent).pair(*leaders)
    if reference:
        out["descendants"] = {
            side: descendant(early, leader, late) for side, early, leader, late in
            zip((32, 64), groups["004"], leaders, groups["011"], strict=True)}
    return out


if __name__ == "__main__":
    command, *args = sys.argv[1:]
    if command == "initial":
        result = initial()
    elif command == "reference":
        result = snapshot(*map(int, args))
    elif command == "native":
        result = native_catalogue(int(args[0]), *args[1:])
    elif command in ("joined", "native-pair"):
        result = joined(command == "joined")
    else:
        raise ValueError(command)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
