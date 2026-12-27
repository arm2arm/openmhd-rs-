"""Verify downloaded packet ledgers, reconstruct LTE spectra and compare linear maps."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import numpy as np

from campaign import CASES, FIXTURES, LEVELS, digest
from prepare import HERE, PARENT, VIEWS, light

PIXEL = .25
LSUN = 3.828e33
MSUN = 1.3271244e20/6.67430e-11*1e3


def read(path):
    return json.loads(path.read_text())


def verified(path, checksum):
    if digest(path) != checksum:
        raise ValueError(f"{path.name} checksum mismatch")


def result(path, cells):
    with path.open("rb") as f:
        def array(shape):
            a = np.fromfile(f, dtype="<f8", count=int(np.prod(shape))).reshape(shape)
            if not (np.isfinite(a).all() and (a >= 0).all()):
                raise ValueError("invalid result arrays")
            return a
        worst, packet = array(2)
        blocks = array((12, 18))
        primary, heat = array((2, cells))
        emitted, escaped = array((2, 256))
        maps = array((2, 120, 120, 6))
        if f.read(1) or maps[1, 40:].any():
            raise ValueError("unexpected binary layout")
    return worst, packet, blocks, primary, heat, emitted, escaped, maps


def equilibrium(mesh, luminosity, emitted):
    """Reconstruct the cumulative equilibrium spectrum independently in physical units."""
    mass, nu, dnu, k = (mesh[key] for key in ("mdust", "nu", "dnu", "k_abs"))
    warm = luminosity > 0
    if np.any((mass <= 0) & warm):
        raise ValueError("heating in an empty site")
    h, c, kb = 6.62607015e-27, 2.99792458e10, 1.380649e-16
    scale = 8*np.pi*h*nu**3/c**2*k*dnu
    knots = np.r_[0., np.geomspace(1.,1500.,4096)]
    table = np.zeros((len(knots),len(nu)))
    with np.errstate(over="ignore"):
        table[1:] = scale/np.expm1(h*nu/kb/knots[1:, None])
    power = table.sum(axis=1)
    target = luminosity[warm]*LSUN/(mass[warm]*MSUN)
    hi = np.searchsorted(power, target)
    if np.any(hi==len(power)):
        raise ValueError("hotter than 1500 K")
    f = (target-power[hi-1])/(power[hi]-power[hi-1])
    temperature = np.zeros_like(mass)
    temperature[warm] = knots[hi-1]+f*(knots[hi]-knots[hi-1])
    weights = mass[warm]*MSUN/LSUN
    levels = (np.bincount(hi-1, weights*(1-f), minlength=len(knots))
              + np.bincount(hi, weights*f, minlength=len(knots)))
    spectrum = levels @ table
    np.testing.assert_allclose(spectrum.sum(), luminosity.sum(), rtol=2e-12, atol=0)
    if not warm.any():
        return temperature, spectrum, dict(heated_cells=0)
    with np.errstate(over="ignore"):
        exact = (scale/np.expm1(h*nu/kb/temperature[warm,None])).sum(axis=1)
    report = dict(heated_cells=int(warm.sum()), unheated_mass_fraction=mass[~warm].sum()/mass.sum(),
                  mass_weighted_heated_K=np.average(temperature[warm], weights=mass[warm]),
                  min_heated_K=temperature[warm].min(), max_K=temperature.max(),
                  max_relative_planck_interpolation_error=np.max(abs(exact/target-1)),
                  emission_cdf_sup=np.max(abs(np.cumsum(spectrum-emitted)))/spectrum.sum(),
                  peak_nu_lnu_um=light.C*1e-4/nu[np.argmax(spectrum*nu/dnu)])
    return temperature, spectrum, report


def legacy(root, case, view, info):
    name = f"{case}-{view}.npz"
    arrays = []
    for group in ("hst","dust"):
        path = root/group/name
        info["sha256"][group+"/"+name] = digest(path)
        with np.load(path) as a:
            np.testing.assert_array_equal(a["bands"], light.BANDS)
            if float(a["time_gyr"]) != .5 or float(a["kpc_per_pixel"]) != .0125:
                raise ValueError("unexpected reference frame")
            im = a["lnu_per_kpc2"]
            rows = 120 if view == "face" else 40
            arrays.append(im.reshape(rows,20,120,20,3).mean(axis=(1,3), dtype=np.float64))
    ratio = arrays[1].sum(axis=(0,1))/arrays[0].sum(axis=(0,1))
    ref = read(PARENT/"dust.json")["cases"][case]["views"][view]["transmitted"]
    np.testing.assert_allclose(ratio, ref, rtol=1e-11, atol=0)
    return arrays


def photometry(output, case, view, beam, old, image, batch):
    intrinsic, direct = beam
    previous, attenuated = old
    scattered, bol = image[:, :, :3], image[:, :, 3:]
    total = direct+scattered
    if np.any(direct > intrinsic*(1+1e-6)) or not np.isfinite(total).all():
        raise ValueError("invalid reconstructed brightness")
    def sums(a):
        return a.sum(axis=(0,1))*PIXEL**2
    measured = sums(image)
    np.testing.assert_allclose(measured, batch.mean(axis=0), rtol=5e-11, atol=0)
    noise = batch.std(axis=0, ddof=1)/np.sqrt(len(batch))
    flux = sums(intrinsic)
    old_ratio = sums(attenuated)/sums(previous)
    path = output/f"{case}-{view}.npz"
    np.savez_compressed(path, lnu_per_kpc2=total, intrinsic_lnu_per_kpc2=intrinsic,
                        direct_lnu_per_kpc2=direct, scattered_lnu_per_kpc2=scattered,
                        direct_lsun_per_kpc2=bol[:, :, 0], scattered_lsun_per_kpc2=bol[:, :, 1],
                        thermal_lsun_per_kpc2=bol[:, :, 2], kpc_per_pixel=PIXEL,
                        bands=light.BANDS, observer="+z" if view=="face" else "-y", time_gyr=.5)
    return dict(intrinsic_lnu=flux, direct_lnu=sums(direct), scattered_lnu=sums(scattered),
                legacy_direct_lnu=sums(attenuated), legacy_direct_fraction=old_ratio,
                direct_fraction=sums(direct)/flux, scattered_fraction=sums(scattered)/flux,
                scattered_fraction_se=noise[:3]/flux, total_fraction=sums(total)/flux,
                direct_minus_legacy_fraction=sums(direct)/flux-old_ratio,
                direct_map_L1_over_legacy=sums(abs(direct-attenuated))/sums(attenuated),
                directional_lsun=measured[3:], directional_lsun_se=noise[3:],
                npz_sha256=digest(path))


def reduce_one(case, level, folder, group, out, info, legacy_maps):
    name = case+"-"+level
    n, seed = LEVELS[level]
    archive = group/name/"out"
    receipt = read(archive/"verified.json")
    verified(archive.parent/"execute.sh", receipt["execute_sha256"])
    invocation = f"./transport scene.bin result.bin {n} {seed}"
    if invocation not in (archive.parent/"execute.sh").read_text().splitlines():
        raise ValueError("execution parameters differ")
    verified(archive/"result.bin", receipt["sha256"]["result.bin"])
    verified(HERE/"transport.c", receipt["sha256"]["transport.c"])
    verified(folder/"scene.bin", receipt["sha256"]["scene.bin"])
    values = result(archive/"result.bin", info["gas_cells"])
    worst, packet, blocks, primary, heat, emitted, escaped, image = values
    np.testing.assert_allclose(n*packet, info["stellar_lsun"], rtol=2e-13, atol=0)
    np.testing.assert_array_equal(blocks[:, :3].sum(axis=1), n/len(blocks))
    counts = blocks[:, :6].sum(axis=0)
    if not (primary.sum() == escaped.sum() == counts[2] and
            heat.sum() == emitted.sum() == counts[2]+counts[5] and
            (heat >= primary).all() and worst < 1e-12):
        raise ValueError("energy or geometry ledger failed")
    with np.load(folder/"mesh.npz") as mesh:
        t, sed, report = equilibrium(mesh, heat*packet, emitted*packet)
        path = out/f"{case}-thermal.npz"
        np.savez_compressed(path, **mesh, temperature_K=t, stellar_absorbed_lsun=primary*packet,
                            reabsorbed_lsun=(heat-primary)*packet, bin_lsun_emitted=emitted*packet,
                            bin_lsun_lte=sed, bin_lsun_escaped=escaped*packet,
                            escaped_lnu=escaped*packet/mesh["dnu"], packet_lsun=packet,
                            blocks=blocks)
    report["thermal_npz_sha256"] = digest(path)
    views = {}
    for eye, view in enumerate(VIEWS):
        with np.load(folder/(view+".npz")) as beam:
            views[view] = photometry(out, case, view, (beam["intrinsic"], beam["direct"]),
                                     legacy_maps[view], image[eye, :40 if eye else 120]*packet/PIXEL**2,
                                     blocks[:, 6+eye*6:12+eye*6]*packet*len(blocks))
    return dict(packets=n, seed=seed, packet_lsun=packet, worst_column_g_cm2=worst,
                direct_escape_lsun=counts[0]*packet, scattered_escape_lsun=counts[1]*packet,
                stellar_absorbed_lsun=primary.sum()*packet, thermal_escape_lsun=escaped.sum()*packet,
                thermal_emitted_lsun=emitted.sum()*packet, thermal_reabsorbed_lsun=counts[5]*packet,
                stellar_scattering_events=int(counts[3]), thermal_scattering_events=int(counts[4]),
                escape_fractions=counts[:3]/n,
                escape_fractions_se=blocks[:, :3].std(axis=0,ddof=1)*np.sqrt(len(blocks))/n,
                signed_closure_packets=int(counts[:3].sum())-n,
                equilibrium=report, views=views, provenance=receipt)


def convergence(out, case, runs):
    pilot, main = runs["pilot"], runs["main"]
    views = {}
    for view in VIEWS:
        fn = f"{case}-{view}.npz"
        with np.load(out/"pilot"/fn) as a, np.load(out/"main"/fn) as b:
            key = "scattered_lnu_per_kpc2"
            rel = abs(a[key]-b[key]).sum(axis=(0,1))/b[key].sum(axis=(0,1))
            delta = pilot["views"][view]["scattered_fraction"]-main["views"][view]["scattered_fraction"]
            views[view] = dict(scattered_fraction_pilot_minus_main=delta,
                               scattered_map_absolute_change_over_main=rel)
    return dict(escape_fraction_pilot_minus_main=pilot["escape_fractions"]-main["escape_fractions"],
                views=views)


def population_reference(inputs, root, folder, case, info):
    """Compare to independently integrated maps with the same cloud-stage population."""
    for fn in ("bc03.tar.gz", "UVIS.zip"):
        info["sha256"][fn] = digest(root/"photometry"/fn)
    for name in ("0000.npz", "0100.npz"):
        info["sha256"]["cache/"+name] = digest(root/"dust-film/cache"/case/name)
    info["model"] = "populations-Config-default-cloud"
    info["same_sources_direct_relative_difference"] = {}
    for view in VIEWS:
        path = inputs/f"{case}-{view}.npz"
        info["sha256"]["populations/direct/"+path.name] = digest(path)
        with np.load(path) as a, np.load(folder/(view+".npz")) as b:
            np.testing.assert_array_equal(a["bands"], light.BANDS)
            if float(a["time_gyr"]) != .5 or float(a["kpc_per_pixel"]) != .0125:
                raise ValueError("inconsistent population image")
            reference = a["lnu_per_kpc2"].sum((0,1), dtype=np.float64)*.0125**2
            current = b["direct"].sum((0,1))*PIXEL**2
            info["same_sources_direct_relative_difference"][view] = current/reference-1


def main(root, work, prefix, out, population_direct=None):
    group = work/prefix
    out.mkdir(parents=True, exist_ok=False)
    for level in LEVELS:
        (out/level).mkdir()
    tests = {name: read(group/name/"out/verified.json") for name in FIXTURES}
    for record in tests.values():
        for name in ("transport.c", "checks.c"):
            verified(HERE/name, record["sha256"][name])
    evidence = dict(schema=1, bands=light.BANDS, requested_cpus=1, requested_memory="2Gi",
                    fixtures=tests, cases={}, code_sha256={}, parent_sha256={})
    for path in [*HERE.glob("*.py"), *HERE.glob("*.c")]:
        evidence["code_sha256"][path.name] = digest(path)
    for fn in ("light.py","dust.py","sightlines.py","movie_columns.py","starlight.py",
               "measure.py","drawing.py","evidence.json","dust.json","../bar/orbits.py"):
        evidence["parent_sha256"][fn] = digest(PARENT/fn)
    for case in CASES:
        folder = work/case
        info = read(folder/"input.json")
        for fn in ("scene.bin","mesh.npz","edge.npz","face.npz"):
            verified(folder/fn, info["sha256"][fn])
        if population_direct:
            verified(work/(case+".npz"), info["sha256"]["sources.npz"])
            population_reference(population_direct, root, folder, case, info)
        compare = {view: legacy(root, case, view, info) for view in VIEWS}
        data = {k: reduce_one(case,k,folder,group,out/k,info,compare) for k in LEVELS}
        evidence["cases"][case] = dict(input=info, runs=data, convergence=convergence(out,case,data))
    text = json.dumps(evidence, indent=2, allow_nan=False, sort_keys=True,
                      default=lambda a: a.tolist())
    (out/"record.json").write_text(text+"\n")
    print("record.json", sha256((text+"\n").encode()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("work",type=Path)
    parser.add_argument("prefix")
    parser.add_argument("out",type=Path)
    parser.add_argument("--population-direct",type=Path,
                        help="matched maps for the optional default cloud-stage run")
    a = parser.parse_args()
    main(a.root,a.work,a.prefix,a.out,a.population_direct)
