"""Independent C3part03 and C3part04 reader for the registered aligned 32³ and 64³ radiation cases."""
from csv import DictReader
from hashlib import sha256
from math import fsum, hypot, isclose, isfinite, log10, pi, sqrt
from pathlib import Path
import re
from struct import iter_unpack, pack, unpack_from
import zipfile

from cosmic_formation import read, require

END = dict(transfer="0.2", zerotransfer="0.2", prefix="0.202", zero="0.205", public="0.205",
           fine="0.205", resume="0.205", direct="0.205", grid="0.205", gridfine="0.205",
           gridtransfer="0.2", finetransfer="0.2")
GRIDS = dict(grid="z4", gridfine="z4-fine", gridtransfer="z4", finetransfer="z4-fine")


def command(label):
    case = label.removeprefix("low-")
    anchor = 13041 if label.startswith("low-") else 126830
    mode = "stars-zero-uv" if case in ("zero", "zerotransfer") else "stars-test-uv"
    args = [mode, "--c2-collapsing", "parent.bin", END[case], "0.75", "box", "0.678", "0.1",
            "17", "--k08-bh", "0.202", str(anchor), "245", "--wind-fraction", "0.25",
            "--wind-loading", "2", "--particle-blocks", "0.001", "8"]
    if case in GRIDS:
        return args+["--cooling-grid", GRIDS[case]]
    return args+(["--uv-dex", "0.001"] if case == "fine" else [])


def archive(folder):
    with zipfile.ZipFile("state.zip", "w", compression=zipfile.ZIP_DEFLATED, compresslevel=2) as z:
        for path in sorted(folder.iterdir()):
            if path.name == "restart.bin" or path.suffix in (".tsv", ".txt"):
                z.write(path, path.name)


def restore(folder):
    folder.mkdir()
    with zipfile.ZipFile("state.zip") as z:
        for name in z.namelist():
            require(name in ("restart.bin", "radiation.txt", "c2-origin.txt")
                    or re.fullmatch(r"(history|births-rank-[0-9]{6}|sources|holes|winds)\.tsv", name),
                    "unsafe resume filename")
            (folder/name).write_bytes(z.read(name))


def identity(case, folder, pressure=None):
    path = folder/"radiation.txt"
    if pressure is not None:
        require(case in ("zero", "fine") and pressure in ("atomic", "ionized"),
                "unregistered pressure control")
        words = path.read_text().split()
        label = pressure+"-1e4-endpoint"
        require(words[:2] == ["C3join01", label] and not (folder/"cooling.txt").exists(),
                "pressure receipt")
        if case == "zero":
            require(words[3:] == ["zero-uv", "cmb-once"], "dark pressure rates")
            rates = b""
        else:
            rates = radiation_header(case, words[3:]+["ionized-zero-z0"])
        key = sha256(b"C3join01/direct-primordial/wind-thermal/"+label.encode()
                     +(rates[8:] if rates else bytes(32))).digest()
        require(words[2] == key.hex(), "pressure binding")
        return b"C3join01"+key+rates
    if case in ("zero", "zerotransfer"):
        require(not path.exists(), "unexpected UV receipt")
        return b""
    header = radiation_header(case, path.read_text().split())
    expected = header[8:]
    cooling = folder/"cooling.txt"
    if case not in GRIDS:
        require(not cooling.exists(), "unexpected cooling table")
        return header
    fields = cooling.read_text().split()
    require(fields[:2] == ["C3tab001", "passive-Z"] and fields[3] == expected.hex()
            and fields[5:] == ["no-extrapolation", "no-shielding", "ionized-zero-z0"],
            "cooling receipt")
    table = bytes.fromhex(fields[2])
    binding = sha256(b"C3tab001/opening-Z/no-extrapolation/no-shielding/ionized-zero-z0/"
                     +b"\x01"+table).digest()
    require(len(table) == 32 and binding.hex() == fields[4], "cooling identity")
    return b"C3tab001"+binding+header


def radiation_header(case, words):
    dex = 0.001 if case == "fine" else 0.05
    require(words[:5] == ["C3UV1", "synthetic-v1", "dark-through-onset", str(dex), "0.005"]
            and words[7:] == ["log10-rates", "right-endpoint", "unscaled", "cmb-once",
                              "ionized-zero-z0"], "radiation receipt")
    member = bytes.fromhex(words[5])
    expected = sha256(b"C3UV1/log10-rates/right-endpoint/unscaled/cmb-once/ionized-zero-z0/"
                      +b"synthetic-v1\x01"+member+pack("<dd", .005, dex)).digest()
    require(len(member) == 32 and expected.hex() == words[6], "radiation identity")
    return b"C3rad001"+expected


def ledger(data, plan, tag, raw):
    n, case = plan["ranks"], plan["case"].removeprefix("low-")
    side = 32 if plan["case"].startswith("low-") else 64
    anchor = 13041 if side == 32 else 126830
    count = side**3
    require(len(raw) == 48+184*count, "parent shape")
    start = case.endswith("transfer")
    key = sha256(data[:2016]).digest()
    require(data[2016:2048] == key, "header digest")
    field = plan.get("magnetic_seed")
    clock = (pack("<8sQdd", b"C3part03", 2, .001, 8.) if field is None
             else pack("<8sQddd", b"C3part04", 2, field, .001, 8.))
    require(data.startswith(clock + tag), "particle clock and UV signature")
    settings = data[len(clock)+len(tag):2016]
    require(unpack_from("<8sddQ8sdd", settings) ==
            (b"C3k08v01", .202, 245., anchor, b"C3wind01", .25, 2.), "K08 and wind")
    config = unpack_from("<13d2Q", settings, 56)
    seed = plan["pair"]["seed"] if "pair" in plan else 17
    require(config[3:5] == (2./side, .3) and config[9:11] == (.678, .1)
            and config[13:] == (2*side, 4) and int.from_bytes(settings[176:208], "little") == seed,
            "accuracy or stochastic seed")
    writers, gas, dark, stars = unpack_from("<4Q", settings, 208)
    require((writers, gas, dark) == (n, count, count) and count % (1024*n) == 0, "aligned layout")
    state = unpack_from("<11d3Q", settings, 240)
    a, first, threshold = state[:3]
    motion, steps, _ = state[-3:]
    require(a == float(END[case]) and first == .2 and threshold > 0 and state[5] == 50.
            and motion == 2 and (steps == 0) == start and all(map(isfinite, state)), "endpoint")
    active, = unpack_from("<Q", settings, 352+17*16)
    require(active == int(a >= .202), "BH activation epoch")
    bh = unpack_from("<9d", settings, 352+17*16+8)[6] if active else 0.
    more = {}
    if field is not None:
        # State and G3 budgets, K08 with optional live orbit, wind ledger.
        offset = 352 + 17*16 + 8 + 72*active + 16*8 + 56
        values = unpack_from("<Q8d", settings, offset)
        unit = 1. / sqrt(4*pi * 1.98841e43 * 1.e10 / 3.0856776e24**3)
        require(field > 0. and all(map(isfinite, values)) and min(values[6:]) >= 0.
                and values[1:3] == (0., 0.) and isclose(values[3], sqrt(a)*field*unit, rel_tol=1.e-10)
                and not any(settings[offset+72:]), "magnetic header")
        if start:
            require(not values[0] and not any(values[4:]), "nonempty magnetic budgets")
        more["magnetic"] = dict(ledger=values, seed=field)
    if start:
        stop = offset if field is not None else len(settings)
        require(not stars and not any(settings[352:stop]) and state[3] == 0, "nonempty initial budgets")
    pos = 2048
    hashes = {}

    def pages(name, size, groups):
        nonlocal pos
        checksum = sha256()
        for count in groups:
            for lo in range(0, count, 256):
                stop = pos+size*min(256, count-lo)
                block = data[pos:stop]
                require(sha256(key+pack("<Q", pos)+block).digest() == data[stop:stop+32],
                        f"{name} page {pos}")
                pos = stop+32
                checksum.update(block)
                for j in range(0, len(block), size):
                    yield block[j:j+size]
        hashes[name] = checksum.hexdigest()

    heat, masses, volumes, dense, drawn = [], [], [], [], []
    densities, specific, metals = [], [], []
    vmax = 0.
    factor = config[11]/(a*config[12])**3
    for i, row in enumerate(pages("gas", 120, [count])):
        r = unpack_from("<15d", row)
        m, energy, _, v = r[3:7]
        thermal = energy-.5*fsum(t*t for t in r[7:10])/m
        require(all(map(isfinite, r)) and m > 0 and thermal > 0 and v > 0 and r[-1] >= 0,
                f"physical gas cell {i}")
        masses.append(m)
        heat.append(thermal)
        volumes.append(v)
        densities.append(m/v*factor)
        specific.append(1e6*thermal/(m*a*a))
        metals.append(r[10])
        if m/v*factor > threshold:
            dense.append(m)
        if start:
            old = 48+128*i
            require(row[:32]+row[56:80]+row[32:40]+row[80:112] == raw[old:old+96]
                    and row[40:48] == row[112:120] == bytes(8), f"parent gas {i}")
            vmax = max(vmax, abs(v/unpack_from("<d", raw, old+120)[0]-1))
    require(vmax <= 1e-8 and abs(fsum(volumes)/50**3-1) < 1e-9, "gas volumes")
    for i, row in enumerate(pages("dark", 56, [count])):
        require(all(map(isfinite, unpack_from("<7d", row))), "dark row")
        if start:
            old = 48+128*count+56*i
            require(row == raw[old:old+56], f"dark transfer {i}")
    ids = set()
    for row in pages("stars", 112, [1+(stars-1-i)//n for i in range(min(stars, n))]):
        r = unpack_from("<3Q11d", row)
        require(2*count <= r[0] < 2*count+stars and r[1] < count and 0 < r[2] <= steps
                and first < r[3] <= a and all(map(isfinite, r)) and r[5] > 0, "birth")
        ids.add(r[0])
        drawn.append(r[5])
    if field is not None:
        energy = []
        peak = 0.
        for i, row in enumerate(pages("field", 32, [count])):
            x, y, z, e = unpack_from("<4d", row)
            require(all(map(isfinite, (x, y, z, e))) and e >= 0., "magnetic row")
            if start:
                require(x == y == z == 0. and
                        isclose(e, 0.5*volumes[i]*values[3]**2, rel_tol=1.e-10), "uniform field")
            energy.append(e)
            peak = max(peak, abs(x), abs(y), abs(z))
        require(fsum(energy) > 0., "positive magnetic energy")
        more["magnetic"].update(energy=fsum(energy), peak_potential=peak)
    require(len(ids) == stars and len(data) == pos, "stellar catalogue and ending")
    initial = fsum(unpack_from("<d", raw, 48+128*i+24)[0] for i in range(count))
    inventory = fsum((fsum(masses), fsum(drawn), bh))
    require(abs(inventory/initial-1) <= 1e-9, "final baryons")
    def quantiles(values):
        values.sort()
        return [values[int(p*(len(values)-1))] for p in (0., .1, .5, .9, 1.)]

    return dict(a=a, steps=steps, ranks=n, gas_cells=gas, dark_particles=dark, stars=stars,
                density_kg_m3=quantiles(densities), specific_thermal_j_kg=quantiles(specific),
                gas_metals=fsum(metals),
                threshold_kg_m3=threshold, gas=fsum(masses), bh=bh, stellar=fsum(drawn),
                initial_baryons=initial, gas_fraction=fsum(masses)/initial,
                stellar_fraction=fsum(drawn)/initial, baryon_error=abs(inventory/initial-1),
                dense_gas_mass=fsum(dense), dense_cells=len(dense), thermal=fsum(heat),
                min_cell_thermal=min(heat), max_volume_change=vmax if start else None,
                checkpoint=sha256(data).hexdigest(), rows=hashes, **more)


def inspect(plan, folder, log, *, pressure=None):
    case = plan["case"].removeprefix("low-")
    raw = Path("parent.bin").read_bytes()
    receipt = (folder/"c2-origin.txt").read_text()
    require(receipt.startswith(f"sha256 {sha256(raw).hexdigest()}\nmotion Collapsing\na 0.2\n"),
            "parent provenance")
    tag = identity(case, folder, pressure)
    name = "a-"+END[case]+".bin"
    data = (folder/name).read_bytes()
    out = ledger(data, plan, tag, raw)
    out["radiation"] = (folder/"radiation.txt").read_text().strip() if tag else None
    out["cooling"] = (folder/"cooling.txt").read_text().strip() if case in GRIDS else None
    if "magnetic" in out:
        b = out["magnetic"]
        vector = (folder/("b-"+END[case]+".bin")).read_bytes()
        require(len(vector) == out["gas_cells"]*24, "magnetic catalogue")
        norms = [hypot(*p) for p in iter_unpack("<3d", vector)]
        require(all(map(isfinite, norms)), "nonfinite comoving field")
        history = (folder/"history.tsv").read_text().splitlines()
        sample = list(map(float, history[-1].split()))
        require(len(sample) == 26 and all(map(isfinite, sample)) and
                isclose(sample[20], b["energy"], rel_tol=1.e-8) and
                isclose(sample[16], max(norms), rel_tol=1.e-8), "field diagnostics")
        if case.endswith("transfer"):
            require(all(isclose(v, b["seed"], rel_tol=1.e-10) for v in norms), "initial field")
        b.update(comoving_sha256=sha256(vector).hexdigest(), divergence=sample[17:19],
                 magnitude=sample[14], peak=sample[16], max_pressure_ratio=sample[19])
    if case.endswith("transfer"):
        return out
    require((folder/"restart.bin").read_bytes() == data, "restart and endpoint snapshot")
    flow = read(folder, .678, 50., out["initial_baryons"])
    require(flow["max_relative_baryon_error"] <= 1e-9 and
            len(flow["history"]) == out["steps"], "integrated inventory")
    for path in folder.glob("*.tsv"):
        with path.open() as stream:
            if path.name == "history.tsv":
                for line in stream:
                    require(all(isfinite(float(value)) for value in line.split()), "history")
                continue
            for row in DictReader(stream, delimiter="\t"):
                for key, value in row.items():
                    if key in ("id", "parent"):
                        require(re.fullmatch(r"[a-fA-F0-9]{32}", value), "birth identity")
                        if key == "parent":
                            require(int(value, 16) < out["gas_cells"], "birth parent")
                    else:
                        require(key and value and isfinite(float(value)), "table "+path.name)
    with (folder/"sources.tsv").open() as stream:
        table = [{k: float(v) for k, v in row.items()} for row in DictReader(stream, delimiter="\t")]
    with (folder/"holes.tsv").open() as stream:
        events = [row for row in DictReader(stream, delimiter="\t") if float(row["seeded_step"])]
    require(len(events) == 1 and float(events[0]["a"]) == .202, "K08 seed timing")
    final = table[-1]
    require(final["a"] == out["a"] and final["stars"] == out["stars"] and
            abs(final["gas"]/out["gas"]-1) <= 1e-9, "history endpoint")
    prior = .2
    channels = ("heated", "cooled", "supernovae", "stellar_thermal")
    last = dict.fromkeys(channels, 0.)
    increments = []
    rate_change = 0.
    for row in table:
        dq = log10(row["a"]/prior)
        rate_change = max(rate_change, dq*log10(4.)/.25)
        if case != "zero":
            require(dq <= .005+5e-14 and rate_change <= (.001 if case == "fine" else .05)+1e-12,
                    "UV refinement")
        prior = row["a"]
        delta = [row[k]-last[k] for k in channels]
        increments.append(prior**2*fsum([delta[0], -delta[1], delta[2], -delta[3]]))
        last = row
    closure = abs(fsum(increments)-final["scaled_thermal"])/max(1e-100, fsum(map(abs, increments)))
    thermal = float((folder/"history.tsv").read_text().splitlines()[-1].split()[3])
    require(abs(thermal/out["thermal"]-1) < 1e-9, "thermal sum")
    source = {k: final[k] for k in ("formed", "expected", "drawn", "returned", "heated",
                                    "cooled", "supernovae", "stellar_thermal", "scaled_thermal")}
    out.update(sources=source, source_energy_residual=closure, max_dex_step=rate_change,
               history=table, rates=flow, source_table_sha256=sha256(
                   (folder/"sources.tsv").read_bytes()).hexdigest(),
               adaptive_updates=len(re.findall(r"^particle-blocks step=", log, re.M)))
    return out
