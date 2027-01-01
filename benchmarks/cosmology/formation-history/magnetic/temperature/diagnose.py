"""Direct primordial temperature distributions for the registered C3part04 runs."""
from hashlib import sha256
import gzip
import json
from math import fsum, isfinite
from pathlib import Path
from struct import iter_unpack, pack, unpack_from
import subprocess
import sys
import tempfile


REVISION = "854d6ffe27fcbd0396327680b526f232f0494408"
SOLVER = "5bd5fbbae77882f4d9ba67c16cd2ca58eaa5c5fda1b52f8a314d698606b1015e"
PARENTS = {
    32: "af8461883330280c0d6a83cacc11d2906c5fdd6d6c19edf2608dab7f59af98bf",
    64: "ad00da80139ff88a8ec16dd4b2630e0c45b5b96e21e17953e176166f99f173f8",
}
COMPRESSED = "4e1e1a1388b8e6b500efc2a0dbff02b2eba10f17ce0ab6e3d5f3d5f323f86785"
PROGRAM = "78c4aeaa7b97f4cd40e3ac6683ac9e3ff26dd30d34261c4cbe78f8e5347b0efe"
UV = "25c3a2a53edaa012cd57d5962002b3c64e300d585679ee2bbbf4bc184f6df64c"
GRID = "9f45b09b94ddfa82eb6ce251767f5ea25fd38077316ab703b6a3d4502a290fea"
A = .205


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(data):
    return sha256(data).hexdigest()


def describe(items):
    values = sorted(items)
    return [values[int(p*(len(values)-1))] for p in (0., .1, .5, .9, 1.)]


def header(record, data, case, ranks):
    plan, v = record["plan"], record["volume"]
    side = 32 if case.startswith("low-") else 64
    key = case.removeprefix("low-")
    require(key in ("zero", "direct", "gridfine") and ranks in ((8,) if side == 32 else (8, 16)),
            "unregistered case or rank count")
    raw = (json.dumps(plan, sort_keys=True, indent=2, allow_nan=False)+"\n").encode()
    require(record["passed"] and digest(raw) == record["plan_sha256"] and plan["case"] == case and
            plan["revision"] == REVISION and plan["binary"]["raw"] == SOLVER and
            plan["parent.bin"]["sha256"] == PARENTS[side] and plan["magnetic_seed"] == 1.e-14 and
            plan["ranks"] == v["ranks"] == ranks and v["gas_cells"] == v["dark_particles"] == side**3
            and v["a"] == A and v["steps"] > 0 and v["magnetic"]["seed"] == 1.e-14, "run receipt")
    require(digest(data) == v["checkpoint"] and sha256(data[:2016]).digest() == data[2016:2048],
            "checkpoint and header digests")
    prefix = pack("<8sQddd", b"C3part04", 2, 1.e-14, .001, 8.)
    if key == "gridfine":
        require(v["cooling"].split()[3:5] == [UV, GRID], "fine H/He grid")
        prefix += b"C3tab001"+bytes.fromhex(GRID)
    else:
        require(v["cooling"] is None, "unexpected grid")
    if key == "zero":
        require(v["radiation"] is None, "unexpected UV")
    else:
        require(v["radiation"].startswith("C3UV1 synthetic-v1 ") and
                v["radiation"].split()[6] == UV, "synthetic UV")
        prefix += b"C3rad001"+bytes.fromhex(UV)
    anchor = 13041 if side == 32 else 126830
    prefix += pack("<8sddQ8sdd", b"C3k08v01", .202, 245., anchor, b"C3wind01", .25, 2.)
    require(data.startswith(prefix), "clock, field and source controls")
    config = unpack_from("<13d2Q", data, len(prefix))
    counts = unpack_from("<4Q", data, len(prefix)+152)
    state = unpack_from("<11d3Q", data, len(prefix)+184)
    require(config[9:11] == (.678, .1) and config[13:] == (2*side, 4)
            and counts == (ranks, side**3, side**3, v["stars"])
            and state[:2] == (A, .2) and state[5] == 50. and state[11:13] == (2, v["steps"]),
            "volume, epoch and writer layout")
    return config[11]/(A*config[12])**3


def gas_pairs(data, v, factor):
    # At both registered resolutions each gas and dark owner ends on a page boundary.
    n, ranks, stars = v["gas_cells"], v["ranks"], v["stars"]
    pos = 2048

    def pages(name, size, groups):
        nonlocal pos
        checksum = sha256()
        for count in groups:
            for start in range(0, count, 256):
                end = pos+size*min(256, count-start)
                page = data[pos:end]
                expected = sha256(data[2016:2048]+pack("<Q", pos)+page).digest()
                require(data[end:end+32] == expected, name+" page")
                checksum.update(page)
                pos = end+32
                yield page
        require(checksum.hexdigest() == v["rows"][name], name+" rows")

    pairs = bytearray()
    masses, clouds, density, specific, heat, metals = [], [], [], [], [], []
    for page in pages("gas", 120, [n]):
        for row in iter_unpack("<15d", page):
            m, energy, _, volume = row[3:7]
            require(all(map(isfinite, row)) and volume > 0 and m > 0 and
                    0 <= row[10] <= m and 0 <= row[11] <= m, "gas row")
            thermal = energy-.5*fsum(p*p for p in row[7:10])/m
            rho = m/volume*factor
            u = 1.e6*thermal/(m*A*A)
            require(rho > 0 and u > 0 and isfinite(rho+u), "thermal state")
            pairs.extend(pack("<dd", rho, u))
            masses.append(m)
            clouds.append(row[11])
            metals.append(row[10])
            density.append(rho)
            specific.append(u)
            heat.append(thermal)
    # Each old writer owns a cyclic set of birth IDs, with a separate final page.
    by_rank = [len(range(i, stars, ranks)) for i in range(ranks)]
    for name, size, groups in (("dark", 56, [n]), ("stars", 112, by_rank), ("field", 32, [n])):
        for _ in pages(name, size, groups):
            pass
    require(pos == len(data) and len(masses) == n and fsum(masses) == v["gas"] and
            fsum(heat) == v["thermal"] and fsum(metals) == v["gas_metals"], "gas inventory")
    require(describe(density) == v["density_kg_m3"] and describe(specific) == v["specific_thermal_j_kg"],
            "proper density and specific energy")
    return pairs, masses, clouds


def temperatures(pairs, mode):
    archive = Path(__file__).with_name("temperature.gz").read_bytes()
    require(digest(archive) == COMPRESSED, "temperature archive")
    solver = gzip.decompress(archive)
    require(digest(solver) == PROGRAM, "temperature executable")
    with tempfile.TemporaryDirectory(dir=".") as scratch:
        program = Path(scratch).resolve()/"temperature"
        program.write_bytes(solver)
        program.chmod(0o700)
        proc = subprocess.run([program, mode, str(A)], input=pairs, capture_output=True,
                              check=True, timeout=1500)
    n = len(pairs)//16
    expected = dict(model="kwh96-cold-hot-v1", profile=mode, a=A, cells=n,
                    uv_sha256=UV if mode == "synthetic" else "0"*64,
                    input_sha256=digest(pairs), output_sha256=digest(proc.stdout))
    require(len(proc.stdout) == n*8 and json.loads(proc.stderr) == expected, "reader receipt")
    kelvin = [t for t, in iter_unpack("<d", proc.stdout)]
    require(all(.01 <= t <= 1.e10 for t in kelvin), "temperature range")
    return expected, kelvin


def statistics(temps, masses):
    mass = fsum(masses)
    require(mass > 0, "empty temperature sample")
    return dict(cells=len(temps), temperatures_K=describe(temps),
                mass_mean_K=fsum(t*m for t, m in zip(temps, masses, strict=True))/mass,
                hot_mass_fractions={str(cut): fsum(m for t, m in zip(temps, masses, strict=True)
                                                   if t >= cut)/mass for cut in (1.e4, 1.e5, 1.e6)})


def main(source, receipt, case, rank_count, run_dir="."):
    ranks = int(rank_count)
    path = Path(run_dir)
    raw = (path/"result.json").read_bytes()
    require(digest(Path(__file__).read_bytes()) == source and digest(raw) == receipt, "inputs")
    record = json.loads(raw)
    v = record["volume"]
    data = (path/"box/restart.bin").read_bytes()
    factor = header(record, data, case, ranks)
    pairs, masses, clouds = gas_pairs(data, v, factor)
    mode = "zero" if case.removeprefix("low-") == "zero" else "synthetic"
    trace, values = temperatures(pairs, mode)
    single = [i for i, cold in enumerate(clouds) if cold == 0]
    output = dict(case=case, ranks=ranks, a=A, receipt=receipt, checkpoint=v["checkpoint"],
                  revision=REVISION, solver=SOLVER, source=source, mode=mode, program=PROGRAM,
                  plan=record["plan_sha256"], state=trace["input_sha256"], reader=trace,
                  temperature_digest=trace["output_sha256"], cloud_cells=len(values)-len(single),
                  cloud_mass_fraction=fsum(clouds)/fsum(masses), density_kg_m3=v["density_kg_m3"],
                  cloud_free=statistics([values[i] for i in single], [masses[i] for i in single]),
                  **statistics(values, masses))
    payload = (json.dumps(output, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    with Path("temperature.json").open("xb") as stream:
        stream.write(payload)
    print("Verified", digest(payload), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
