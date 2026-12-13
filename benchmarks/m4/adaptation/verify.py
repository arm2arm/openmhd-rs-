"""Verify independent REANA receipts and replay the adaptive controls."""
import gzip
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"moving-bins"))
import review
from review import require

CASES = ("patch-4-rest", "patch-8-rest", "mixed-4-rest", "mixed-4-boost",
         "equal-4-rest", "resume-4-rest", "fixed-4-rest")
CYCLES = ("uniform-4-rest", "field-4-rest", "field-8-rest")
DT = 2.**-20
FIELD = np.array([0.125, -0.0625, 0.25])


def maximum(a):
    return float(np.max(np.abs(a)))


def unpack(raw):
    """Return each (time, ID map) and the edit or clock block connecting it."""
    frames, links = [], []
    rows = iter(line.split() for line in raw.decode("ascii").splitlines())
    for row in rows:
        if row[0] == "STATE":
            _, t, n = row
            cells = {}
            for _ in range(int(n)):
                kind, owner, *data = next(rows)
                require(kind == "CELL" and len(data) == 30 and len(owner) == 32
                        and owner not in cells, "cell schema")
                cells[owner] = np.array(data, float)
            require(len(links) == len(frames) and cells, "state order")
            frames.append((float(t), cells))
        elif row[0] == "EDIT":
            _, action, target, site, count, residual, budget, db = row
            volume = {}
            for _ in range(int(count)):
                kind, owner, v = next(rows)
                require(kind == "VOLUME" and owner not in volume and float(v) > 0, "claimant")
                volume[owner] = float(v)
            require(volume and 0 <= float(residual) <= 1e-10 and 0 <= float(budget) <= 1e-10,
                    "edit budget")
            links.append(dict(action=action, target=target, site=site, volume=volume,
                              closure=float(residual), defect=float(budget), magnetic=float(db)))
        elif row[0] == "TICK":
            block = []
            while True:
                require(row[0] == "TICK" and len(row) == 21, "clock schema")
                block.append(row[1:])
                if row[2] == row[3]:
                    break
                row = next(rows)
            links.append(np.array(block, float))
        else:
            raise ValueError("unexpected record")
    require(len(links)+1 == len(frames), "missing endpoint")
    return frames, links


def audit_edit(before, after, edit, scales, child, patch):
    t, a = before
    u, b = after
    site, target = edit["site"], edit["target"]
    split = edit["action"] == "Split"
    require(t == u and target in a and edit["action"] in ("Split", "Merge"), "edit event")
    if not patch:
        wanted = (max if split else min)(a, key=lambda i: a[i][21])
        require(wanted == target, "wrong mass decision")
    large, small = (b, a) if split else (a, b)
    require(set(large)-set(small) == {site} and set(small) <= set(large), "changed owners")
    if split:
        require(int(site, 16) == (77 << 64)+child, "wrong child ID")
    else:
        require(target == site, "wrong retired ID")
    volume = edit["volume"]
    require(set(volume) <= set(small), "unidentified transfer")
    total = sum(volume.values())
    require(abs(total/large[site][3]-1) <= 1e-10, "total claimed volume")
    moved = np.zeros(5)
    error = 0.
    for key in small:
        old, new = small[key], large[key]
        amount = volume.get(key, 0.)
        require(np.array_equal(old[:3], new[:3]) and
                abs((old[3]-new[3])-amount) <= 1e-10*old[3], "nested volumes")
        transfer = (old[21:26]*(amount/old[3]) if split
                    else large[site][21:26]*(amount/total))
        moved += transfer
        error = max(error, maximum((old[21:26]-new[21:26]-transfer)/scales))
    error = max(error, maximum((moved-large[site][21:26])/scales))
    require(error <= 1e-10, "conservative scatter")
    def energy(cells):
        return sum(0.5*c[3]*(c[9:12]@c[9:12]) for c in cells.values())
    require(abs(energy(b)-energy(a)-edit["magnetic"]) <= 1e-12, "magnetic energy")
    return dict(action=edit["action"], site=site, target=target, owners=len(volume),
                closure=edit["closure"], transfer_error=error, magnetic_change=edit["magnetic"])


def audit_ticks(before, after, rows, mode):
    t, a = before
    u, b = after
    r = rows.copy()
    r[:, 0] -= t
    review.validate_ticks(r, len(a), dict(mode=mode, end=DT, count=1))
    require(u == t+DT and a.keys() == b.keys() and np.isfinite(r).all(), "clock endpoint")
    require(np.all(r[:, 15:17] > 0) and max(r[:, 17]) <= 1e-10
            and max(r[:, 18]) <= 1e-9 and max(r[:, 19]) <= 1e-12 and r[-1, 14] == 0,
            "stage diagnostics")
    mixed = mode != "equal"
    require(len(r) == (4 if mixed else 1) and r[0, 3] > 0 and
            (r[0, 4] > 0) == mixed and (r[:, 9].sum() > 0) == mixed
            and (r[:, 14].max() > 0) == mixed, "clock activity")
    motion = max(maximum(b[i][:3]-a[i][:3]) for i in a)
    drift = max(maximum(b[i][:3]-a[i][:3]-DT*b[i][18:21]) for i in a)
    require(motion > 0 and drift <= 1e-12, "generator trajectory")
    return dict(mixed_faces=int(r[:, 9].sum()), gcl=float(r[:, 19].max()),
                projection=float(r[:, 18].max()), drift=drift, budget=float(r[:, 17].max()))


def patch_errors(frames, n):
    # The octahedron cuts 8 tetrahedra out of the parent cubes.
    # Integrate each 1-D triangular cross section with 20-point Gauss quadrature.
    (_, a), (_, b), (_, c) = frames
    child, = b.keys()-a.keys()
    h = 1./n
    length = 0.75*h
    volume = length**3/6.
    require(maximum(b[child][:3]-0.5) <= 1e-14 and abs(b[child][3]-8*volume) <= 1e-14,
            "patch geometry")
    nodes, weights = np.polynomial.legendre.leggauss(20)
    r = 0.5*length*(nodes+1)
    w = 0.25*length*weights*(length-r)**2
    clipped = abs(b[child][4]-1)
    restored = 0.
    for key, row in a.items():
        x = row[0]
        rho = 1+0.25*np.sin(2*np.pi*x)*np.sinc(h)
        require(abs(rho-row[4]) <= 1e-13, "initial patch average")
        exact = rho
        if maximum(row[:3]-0.5) <= h/2:
            cut = w@(1+0.25*np.sin(2*np.pi*(0.5+np.sign(x-0.5)*r)))
            exact = (rho*h**3-cut)/(h**3-volume)
        clipped = max(clipped, abs(exact-b[key][4]))
        restored = max(restored, abs(rho-c[key][4]))
    return dict(clipped=float(clipped), restored=float(restored))


def audit(name, raw):
    mode, size, chart = name.split("-")
    n = int(size)
    cycling = mode in ("uniform", "field")
    patch = mode == "patch" or cycling
    frames, links = unpack(raw)
    require(len(frames) == (17 if cycling else 3 if patch else 5 if mode == "fixed" else 9),
            "frame count")
    time, start = frames[0]
    require(time == 0 and {int(i, 16) for i in start} == {(40 << 64)+k for k in range(n**3)},
            "initial IDs")
    totals = np.array(list(start.values()))[:, 21:26].sum(axis=0)
    mass, energy = totals[0], totals[4]
    scales = np.array([mass]+[np.sqrt(2*energy*mass)]*3+[energy])
    boost = np.array([1., -0.5, 0.25]) if chart == "boost" else np.zeros(3)
    defects, divergences, field_errors, volumes, minima = [], [], [], [], []
    for _, cells in frames:
        c = np.array(list(cells.values()))
        v = c[:, 3]
        require(np.isfinite(c).all() and c[:, 3:6].min() > 0, "positivity")
        volumes.append(abs(1.-v.sum()))
        minima.append(c[:, 3:6].min(axis=0))
        field_errors.append(maximum(v@c[:, 9:12]/v.sum()-FIELD))
        divergences.append(np.sqrt(v@(c[:, 12:15]**2)/v.sum()))
        defects.append(maximum((c[:, 21:26].sum(axis=0)-totals)/scales))
        velocity = c[:, 6:9]+boost
        mass = v*c[:, 4]
        energy = (1.5*c[:, 5]*v + 0.5*mass*(velocity**2).sum(axis=1)
                  + 0.5*v*(c[:, 9:12]**2).sum(axis=1))
        expected = np.column_stack((mass, mass[:, None]*velocity, energy))
        require(maximum((expected-c[:, 21:26])/scales) <= 1e-10, "EOS and momentum")
    require(max(defects) <= 1e-10 and max(field_errors) <= 1e-9 and max(volumes) <= 1e-12,
            "integrals")
    edits, clocks = [], []
    for k, item in enumerate(links):
        editing = patch or (mode != "fixed" and k % 2 == 0)
        require(isinstance(item, dict) == editing, "phase order")
        if editing:
            require(item["action"] == ("Split" if len(edits) % 2 == 0 else "Merge"), "edit order")
            edits.append(audit_edit(frames[k], frames[k+1], item, scales, len(edits)//2, patch))
        else:
            clocks.append(audit_ticks(frames[k], frames[k+1], item, mode))
    report = dict(sha256=review.sha(raw), counts=[len(c) for _, c in frames],
                  minima=np.min(minima, axis=0).tolist(), volume_error=float(max(volumes)),
                  mean_field_error=max(field_errors), budget=max(defects), edits=edits,
                  peak_rms_divergence=np.max(divergences, axis=0).tolist(),
                  last_rms_divergence=divergences[-1].tolist())
    if cycling:
        initial = np.array(list(start.values()))
        energies, amplitudes, changes = [], [], []
        for i, (_, state) in enumerate(frames):
            c = np.array(list(state.values()))
            b = c[:, 9:12]-FIELD
            amplitudes.append(maximum(b))
            energies.append(float(0.5*c[:, 3]@(b*b).sum(axis=1)))
            if i % 2 == 0:
                require(list(start) == list(state) and maximum(c[:, :4]-initial[:, :4]) < 1e-12,
                        "restored magnetic mesh")
                changes.append(float(c[:, 3]@((c[:, 9:12]-initial[:, 9:12])**2).sum(axis=1)))
        report.update(fluctuation_energy=energies, max_component_change=max(amplitudes))
        if mode == "uniform":
            require(max(amplitudes) <= 2e-12, "spurious magnetic field")
        else:
            require(energies[0] > 0, "missing magnetic signal")
            relative = np.array(energies)/energies[0]-1.
            rms = float(np.sqrt(changes[-1]/(2*energies[0])))
            report.update(restored_energy_drift=relative[2::2].tolist(),
                          insertion_energy_drift=relative[1::2].tolist(), relative_rms_change=rms)
            require(maximum(relative[2::2]) < (0.05 if n == 4 else 0.01), "magnetic energy drift")
    elif patch:
        report["errors"] = patch_errors(frames, n)
    else:
        report["mixed_faces"] = sum(d["mixed_faces"] for d in clocks)
        report["clock_max"] = {k:max(d[k] for d in clocks) for k in clocks[0] if k != "mixed_faces"}
    return report, frames


def compare(traces):
    if set(traces) == set(CYCLES):
        reports = {name:audit(name, traces[name])[0] for name in CYCLES}
        coarse, fine = (reports[name]["relative_rms_change"] for name in CYCLES[1:])
        require(fine < coarse, "magnetic error did not decrease")
        return dict(cases=reports, coarse_rms=coarse, fine_rms=fine)
    require(set(traces) == set(CASES), "campaign membership")
    reports, frames = {}, {}
    for name in CASES:
        reports[name], frames[name] = audit(name, traces[name])
    ref = "mixed-4-rest"
    require(traces[ref] == traces["resume-4-rest"], "restart bytes")
    def difference(other):
        error = 0.
        for (t, a), (u, b) in zip(frames[ref], frames[other], strict=True):
            require(t == u and a.keys() == b.keys(), "different adaptive decisions")
            for key, c in a.items():
                error = max(error, maximum((c-b[key])[np.r_[:12, 15:18]]))
        return error
    boost = difference("mixed-4-boost")
    require(boost <= 1e-9, "boost error")
    equal = difference("equal-4-rest")
    ratios = {}
    for phase in ("clipped", "restored"):
        coarse, fine = (reports[f"patch-{n}-rest"]["errors"][phase] for n in (4, 8))
        require(0 < fine < coarse, f"non-decreasing {phase} error")
        ratios[phase] = coarse/fine
    def density_spread(name):
        c = np.array(list(frames[name][-1][1].values()))
        v, rho = c[:, 3], c[:, 4]
        return float(np.sqrt(v@((rho-v@rho/v.sum())**2)/v.sum()))
    return dict(cases=reports, boost_max=boost, equal_max=equal, restart_identical=True,
                error_ratios=ratios, density_rms={k:density_spread(k) for k in [ref, "fixed-4-rest"]})


def extract(root, dest, cases):
    release = review.release(root, "../adaptation/run_case.py")
    require(release["source"].startswith(root.name) and root.name == dest.name, "revision")
    records, traces = {}, {}
    for name in cases:
        mode, size, chart = name.split("-")
        job = dict(release, mode=mode, n=int(size), chart=chart, threads=4)
        args = [mode, size, chart, "4"]
        raw, workflow, seconds = review.raw_case(root, job, name, args)
        records[name] = dict(workflow=workflow, seconds=seconds, sha256=review.sha(raw))
        traces[name] = raw
    require(len({r["workflow"] for r in records.values()}) == len(cases), "repeated workflow")
    result = compare(traces)
    dest.mkdir(exist_ok=True, parents=True)
    for name, raw in traces.items():
        (dest/(name+".gz")).write_bytes(gzip.compress(raw, mtime=0))
    manifest = dict(release=release, runs=records, measurements=result)
    (dest/"comparison.json").write_text(json.dumps(manifest, indent=2, allow_nan=False)+"\n")


def same_report(actual, original):
    # Re-evaluate the gates before this comparison. NumPy reductions and
    # quadrature may round differently across processors. IDs, hashes,
    # counts and flags always compare exactly.
    if isinstance(actual, dict):
        return (isinstance(original, dict) and actual.keys() == original.keys()
                and all(same_report(v, original[k]) for k, v in actual.items()))
    if isinstance(actual, list):
        return (isinstance(original, list) and len(actual) == len(original)
                and all(same_report(a, b) for a, b in zip(actual, original)))
    if isinstance(actual, float):
        return isinstance(original, float) and np.isclose(actual, original, rtol=2e-12, atol=2e-15)
    return type(actual) is type(original) and actual == original


def replay(dest):
    manifest = review.read(dest/"comparison.json")
    release = manifest["release"]
    require(release["script"] == review.digest(HERE/"run_case.py")
            and release["source"].startswith(dest.name), "unbound release")
    cases = tuple(manifest["runs"])
    require(cases in (CASES, CYCLES), "incomplete comparison")
    traces = {name:gzip.decompress((dest/(name+".gz")).read_bytes()) for name in cases}
    require(all(review.sha(raw) == manifest["runs"][k]["sha256"] for k, raw in traces.items()),
            "trace digest")
    result = compare(traces)
    require(same_report(result, manifest["measurements"]), "archived measurements differ")
    print("Verified", len(cases), "adaptive traces")
    print({k:v for k, v in result.items() if k != "cases"})


if __name__ == "__main__":
    if len(sys.argv) == 3:
        root = Path(sys.argv[1])
        extract(root, Path(sys.argv[2]), CYCLES if (root/"bin-field-4-rest").is_dir() else CASES)
    elif len(sys.argv) != 2:
        raise SystemExit("usage: verify.py [REANA_RESULTS] EVIDENCE")
    replay(Path(sys.argv[-1]))
