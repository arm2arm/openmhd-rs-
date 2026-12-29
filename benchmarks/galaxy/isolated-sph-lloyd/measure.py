"""Audit REANA exports and compare the disks at equal physical time."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from movie import history

KM = 0.001022712165045695
BINS = np.arange(27.0)
MAIN = ("sph", "lloyd", "fluid", "sph56", "lloyd56", "sphhalf", "lloydhalf")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_case(folder):
    meta = json.loads((folder/"verified.json").read_text())
    rows, snapshots = (folder/"out"/f for f in ("progress", "snapshots"))
    assert meta["output_sha256"] == digest(rows)
    assert meta["snapshots_sha256"] == digest(snapshots)
    lines = rows.read_text().splitlines()
    rejections = [s for s in lines if s.startswith("rejected ")]
    a = np.genfromtxt([s for s in lines if not s.startswith("rejected ")],
                      names=True, delimiter=",")
    assert a["step"][-1] == len(a)-1 and np.all(np.diff(a["time"]) > 0)
    assert int(a["retries"].sum()) == len(rejections)
    assert all(np.isfinite(a[n]).all() for n in a.dtype.names)
    assert all(a[n].min() > 0 for n in ("min_mass", "min_pressure", "min_sigma"))
    return meta, a, snapshots


def annuli(p):
    radius = np.hypot(*p[:, 7:9].T)
    return np.histogram(radius, weights=p[:, 4], bins=BINS)[0]


def compare(a, b):
    # Radial total variation (integer-kpc annuli) and the largest difference
    # of the unbinned enclosed mass fractions at the union of both radii.
    wa, wb = a[:, 4]/a[:, 4].sum(), b[:, 4]/b[:, 4].sum()
    radii = np.hypot(*np.vstack([a[:, 7:9], b[:, 7:9]]).T)
    values, inverse = np.unique(radii, return_inverse=True)
    cdf = np.bincount(inverse, weights=np.r_[wa, -wb], minlength=len(values)).cumsum()
    return dict(annular_tv=0.5*abs(annuli(a)/a[:, 4].sum()-annuli(b)/b[:, 4].sum()).sum(),
                max_enclosed_difference=abs(cdf).max())


def summarize(folder):
    meta, a, snapshots = read_case(folder)
    n = int(meta["args"][2])**2
    phases = []
    for k, (t, p, edges) in enumerate(history(snapshots)):
        assert t == 1.5*k and len(p) == n
        assert (len(edges) == 0) == (meta["args"][1] == "sph")
        p = p.astype(float)
        row, = a[a["time"] == t]
        m = p[:, 4]
        lz = m @ (p[:, 7]*p[:, 3]-p[:, 8]*p[:, 2])
        assert abs(m.sum()/row["mass"]-1) < 1e-6 and abs(lz/row["lz"]-1) < 1e-6
        if not k:
            start = p
            r = np.hypot(*p[:, :2].T)
            ring = (r >= 5.5) & (r < 6.5)
        phases.append(np.arctan2(p[ring, 1], p[ring, 0]))
    assert len(phases) == 97 and a["time"][-1] == t == 144
    turns = np.unwrap(phases, axis=0)
    r = np.hypot(*p[:, 7:9].T)
    order = np.argsort(r)
    vphi = (p[:, 7]*p[:, 3]-p[:, 8]*p[:, 2])/r
    sample = (r >= 5.5) & (r < 6.5)
    dt = np.diff(a["time"])
    metrics = dict(
        count=n, steps=int(a["step"][-1]), duration_Myr=t, retries=int(a["retries"].sum()),
        initial_mass=a["mass"][0], final_mass=a["mass"][-1],
        max_mass_drift=abs(a["mass"]/a["mass"][0]-1).max(),
        initial_lz=a["lz"][0], final_lz=a["lz"][-1], lz_drift=a["lz"][-1]/a["lz"][0]-1,
        energy_drift=a["energy"][-1]/a["energy"][0]-1,
        minimum_mass=a["min_mass"].min(), minimum_density=a["min_sigma"].min(),
        minimum_pressure=a["min_pressure"].min(),
        half_mass_radius_kpc=r[order][np.searchsorted(m[order].cumsum(), m.sum()/2)],
        initial_ring_turns=np.average((turns[-1]-turns[0])/(2*np.pi), weights=start[ring, 4]),
        final_ring_kms=np.average(vphi[sample], weights=m[sample])/KM,
        final_mass_change=a["initial_change"][-1],
        cumulative_net_change=a["net_change"].sum())
    if meta["args"][1] != "sph":
        metrics.update(initial_offset=a["offset"][0], final_offset=a["offset"][-1],
                       mean_offset=np.average(a["offset"][1:], weights=dt),
                       rms_correction_kms=np.sqrt(np.average(a["rms_dv"][1:]**2, weights=dt))/KM,
                       max_correction_kms=a["max_dv"].max()/KM,
                       mean_trial=np.average(a["trial_offset"][1:], weights=dt),
                       mean_after=np.average(a["corrected_offset"][1:], weights=dt),
                       improved_steps=int((a["corrected_offset"] < a["trial_offset"]).sum()))
    else:
        np.testing.assert_array_equal(m, start[:, 4])
    return start, p, metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("main", type=Path, help="directory of verified case folders")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    answer = {}
    starts, ends = {}, {}
    for case in MAIN:
        starts[case], ends[case], answer[case] = summarize(args.main/case)
    for suffix in ("", "56", "half"):
        i, j = "sph"+suffix, "lloyd"+suffix
        np.testing.assert_array_equal(starts[i][:, :5], starts[j][:, :5])
        answer["initial"+suffix] = compare(starts[i], starts[j])
        answer["pair"+suffix] = compare(ends[i], ends[j])
    for case in ("sph", "lloyd"):
        answer[case+"_time_refinement"] = compare(ends[case], ends[case+"half"])
        answer[case+"_spatial_difference"] = compare(ends[case], ends[case+"56"])
    answer["sph_vs_fluid"] = compare(ends["sph"], ends["fluid"])
    answer["lloyd_vs_fluid"] = {
        what: 1 - answer["lloyd"][what]/answer["fluid"][what]
        for what in ("final_offset", "mean_offset", "final_mass_change", "cumulative_net_change")}
    delta = ends["sph"][:, :2]-ends["lloyd"][:, :2]
    answer["pair"]["id_position_rms_kpc"] = np.sqrt(
        np.average(np.sum(delta**2, axis=1), weights=starts["sph"][:, 4]))
    columns = {"sph_initial": starts["sph"], "lloyd_initial": starts["lloyd"], **ends}
    profile = {k: annuli(p)/(np.pi*np.diff(BINS**2)*1e6) for k, p in columns.items()}
    with (args.out/"profiles.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["r_in_kpc", "r_out_kpc", *columns])
        writer.writerows(zip(BINS[:-1], BINS[1:], *profile.values()))
    (args.out/"measurements.json").write_text(json.dumps(answer, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    main()
