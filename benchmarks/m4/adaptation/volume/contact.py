"""Score both gravity assignments on both changing-contact paths."""
import gzip
import json
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/"topology-clocks"))
import verify_gravity as contact
from review import parse, DT
from sample import Mesh, require, peak, cic, force_comparisons


def records(raw, mesh):
    rows = iter(raw.decode("ascii").splitlines())
    frames, legacy = [], []
    for line in rows:
        if line.startswith("FRAME "):
            label = ("START", "CONTACT", "END")[len(frames)]
            frame = parse(iter_block(line, rows), mesh, 27, label, len(frames)*contact.H/DT)
            require(next(rows) == "END_VOLUME", "missing volume record end")
            frames.append(frame)
        else:
            legacy.append(line)
    require(len(frames) == 3, "missing volume snapshot")
    return frames, contact.read("mixed", "\n".join(legacy))


def iter_block(line, rows):
    yield line
    yield from rows


def score(raw, law):
    require(law in ("centroid", "volume"), "unknown gas assignment")
    mesh = Mesh(8)
    frames, original = records(raw, mesh)
    errors = {}

    def check(key, x):
        a = peak(x)
        require(np.isfinite(a) and a <= 1e-10, (key, a))
        errors[key] = max(errors.get(key, 0.), a)

    forces, energies, comparisons, div = [], [], [], []
    for label, frame in zip(("START", "CONTACT", "END"), frames):
        gas, dm, rows = frame["gas"], frame["dm"], frame["rows"]
        require(frames[0]["ids"] == frame["ids"], "changed owner list")
        saved = np.array(original[label][0])
        masses = np.r_[gas[:, 8], dm[:, 0]]
        check("uniform", (gas[:, 6] @ rows)*512-1)
        check("mean_field", gas[:, 6] @ gas[:, 13:16]-[0.25, -0.125, 0.5])
        check("pressure", gas[:, 7] - (2/3)*((gas[:, 12]-0.5*np.sum(gas[:, 9:12]**2,
              axis=1)/gas[:, 8])/gas[:, 6]-0.5*np.sum(gas[:, 13:16]**2, axis=1)))
        check("gas_state", gas[:, 8:13].sum(axis=0)-saved[3:8])
        check("particle_momentum", dm[:, 0] @ dm[:, 4:7]-saved[9:12])
        check("kinetic", 0.5*dm[:, 0] @ np.sum(dm[:, 4:7]**2, axis=1)-saved[12])
        check("min_pressure", gas[:, 7].min()-saved[15])
        points = cic(8, np.concatenate((gas[:, :3]+gas[:, 3:6], dm[:, 1:4])))
        dark = points[27:]
        center, point_phi = mesh.solve(points, masses)
        volume, vol_phi = mesh.solve(np.concatenate((rows, dark)), masses)
        measured = np.concatenate((gas[:, 19:22], dm[:, 7:10]))
        check("volume_forces", volume-measured)
        check("centroid_net_force", masses @ center)
        check("volume_net_force", masses @ volume)
        forces.append(center if law == "centroid" else volume)
        own = mesh.particle_self(points, masses)
        diagonal = 0.5*(masses @ own)
        dm_diagonal = 0.5*(masses[27:] @ own[27:])
        e_point = 0.5*(masses @ point_phi)
        e_vol = 0.5*(masses @ vol_phi)
        check("point_energy", saved[13:15]-[e_point, e_point-diagonal])
        check("volume_energy", frame["energy"]-[e_vol, dm_diagonal])
        vol_phi[27:] -= own[27:]
        check("potential", vol_phi-np.r_[gas[:, 22], dm[:, 10]])
        total = saved[7]+saved[12]
        energies.append([total+e_point-diagonal, total+e_point, total+e_vol,
                         total+e_point-dm_diagonal, total+e_vol-dm_diagonal])
        comparisons.append(force_comparisons(mesh, gas, dark, frame["triangles"],
                                               frame["owner"], rows, volume, masses))
        div.append(np.sqrt(gas[:, 6] @ gas[:, 16:19]**2).tolist())

    for i, win in enumerate(original["WINDOW"][:2]):
        a, b = frames[i:i+2]
        check("peak", np.array(win[3:5])-[peak(f[:27]) for f in forces[i:i+2]])
        x0, x1 = a["dm"][:, 1:4], b["dm"][:, 1:4]
        p0, p1 = a["dm"][:, 4:7], b["dm"][:, 4:7]
        dv, dw = [contact.H*0.5*f for f in forces[i:i+2]]
        mid = p0+dv[27:]
        check("drift", (x0+contact.H*mid) % 1-x1)
        check("particle_impulse", mid+dw[27:]-p1)
        u0, u1 = a["gas"][:, 8:13], b["gas"][:, 8:13]
        impulse = u0[:, 0] @ dv[:27]+u1[:, 0] @ dw[:27]
        check("gas_impulse", (u1-u0)[:, 1:4].sum(axis=0)-impulse)
        work = np.sum((u0[:, 1:4]+0.5*u0[:, :1]*dv[:27])*dv[:27])
        work += np.sum((u1[:, 1:4]-0.5*u1[:, :1]*dw[:27])*dw[:27])
        check("gas_work", (u1-u0)[:, 4].sum()-work)
        dark = 0.5*a["dm"][:, 0] @ np.sum(p1*p1-p0*p0, axis=1)
        check("joint_work", work+dark-win[5])
    rms = {k:np.sqrt(np.mean(np.square([c[k] for c in comparisons]), axis=0)).tolist()
           for k in comparisons[0]}
    require(np.all(np.array(rms["256"][:2]) < rms["4"][:2]), "refinement")
    delta = np.array(energies[-1])-energies[0]
    return dict(law=law, initial=energies[0], delta=delta.tolist(),
                relative=(delta/energies[0]).tolist(), divergence=div, rms=rms,
                minimum_pressure=float(min(f["gas"][:, 7].min() for f in frames)),
                finest=original["HISTORY"][-1], errors=errors,
                checkpoint="".join(original["RESTART"][0]))


def compare(centroid, volume, baseline):
    result = {k:score(data, k) for k, data in [("centroid", centroid), ("volume", volume)]}
    a, control = records(centroid, Mesh(8))
    b, _ = records(volume, Mesh(8))
    for k in ("gas", "dm", "rows", "triangles", "energy"):
        require(np.array_equal(a[0][k], b[0][k]), "different initial states")
    prior = contact.read("mixed", baseline)
    fields = ("START", "CONTACT", "END", "CELL", "DM", "HISTORY", "WINDOW")
    err = max(peak(np.array(control[k])-prior[k]) for k in fields)
    require(err < 1e-10, "centroid control changed")
    result["control_max"] = err
    return result


if __name__ == "__main__":
    left, right, fixture = [gzip.decompress(Path(p).read_bytes()) for p in sys.argv[1:]]
    print(json.dumps(compare(left, right, fixture.decode("ascii")), allow_nan=False, indent=2))
