"""One rank-independent temperature reduction, run only in a retained REANA workspace."""
from hashlib import sha256
import gzip
import json
from math import fsum, isfinite
from pathlib import Path
from struct import iter_unpack, pack, unpack_from
import subprocess as sp
import sys

COMPRESSED = "4e1e1a1388b8e6b500efc2a0dbff02b2eba10f17ce0ab6e3d5f3d5f323f86785"
PROGRAM = "78c4aeaa7b97f4cd40e3ac6683ac9e3ff26dd30d34261c4cbe78f8e5347b0efe"


def digest(data):
    return sha256(data).hexdigest()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def describe(items):
    items.sort()
    return [items[int(p*(len(items)-1))] for p in (0., .1, .5, .9, 1.)]


def main(source, receipt):
    require(digest(Path("diagnose.py").read_bytes()) == source, "analysis source")
    path = Path("audit.json") if Path("audit.json").exists() else Path("result.json")
    require(digest(path.read_bytes()) == receipt, "original reader")
    record = json.loads(path.read_bytes())
    v = record["volume"]
    require(record["passed"] and v["a"] == .205, "completed history")
    data = Path("box/restart.bin").read_bytes()
    require(digest(data) == v["checkpoint"] and data[:8] == b"C3part03", "published endpoint")
    zero = v["radiation"] is None
    require(zero or v["radiation"].startswith("C3UV1 synthetic-v1 "), "public UV only")
    tag = (0 if zero else 40)+(40 if v.get("cooling") else 0)
    mass, length = unpack_from("<dd", data, 88+tag+11*8)
    factor = mass/(length*v["a"])**3
    pairs, masses, density, clouds = bytearray(), [], [], []
    n = v["gas_cells"]
    require(n in (32**3, 64**3) and n % (1024*v["ranks"]) == 0, "aligned partitions")
    pos = 2048
    for _ in range(n//256):
        end = pos+256*120
        for row in iter_unpack("<15d", data[pos:end]):
            m, e, _, volume = row[3:7]
            specific = (e-.5*fsum(p*p for p in row[7:10])/m)*1.e6/(m*v["a"]**2)
            rho = m/volume*factor
            require(rho > 0 and specific > 0 and isfinite(rho+specific), "physical row")
            pairs.extend(pack("<dd", rho, specific))
            masses.append(m)
            clouds.append(row[11])
            density.append(rho)
        pos = end+32
    require(len(masses) == n and fsum(masses) == v["gas"], "mass recovery")
    archive = Path("temperature.gz").read_bytes()
    require(digest(archive) == COMPRESSED, "temperature archive")
    solver = gzip.decompress(archive)
    require(digest(solver) == PROGRAM, "temperature program")
    binary = Path("temperature")
    binary.write_bytes(solver)
    binary.chmod(0o700)
    mode = "zero" if zero else "synthetic"
    solved = sp.run(["./temperature", mode, str(v["a"])], input=pairs, capture_output=True,
                    timeout=1500)
    print(solved.stderr.decode()[-500:], flush=True)
    require(solved.returncode == 0 and len(solved.stdout) == n*8, "one temperature per cell")
    trace = json.loads(solved.stderr)
    require(trace["model"] == "kwh96-cold-hot-v1" and trace["profile"] == mode and
            trace["cells"] == n and trace["a"] == v["a"] and
            trace["input_sha256"] == digest(pairs) and
            trace["output_sha256"] == digest(solved.stdout), "temperature receipt")
    temperatures = [x for x, in iter_unpack("<d", solved.stdout)]
    require(all(t > 0 and isfinite(t) for t in temperatures), "positive temperatures")
    total = fsum(masses)
    mass_mean = fsum(t*m for t, m in zip(temperatures, masses))/total
    hot = {str(cut): fsum(m for t, m in zip(temperatures, masses) if t >= cut)/total
           for cut in (1e4, 1e5, 1e6)}
    output = dict(case=record["plan"]["case"], receipt=receipt, checkpoint=v["checkpoint"],
                  source=source, mode=mode, state=digest(pairs), program=PROGRAM, cells=n,
                  temperature_digest=digest(solved.stdout), cloud_cells=sum(m > 0 for m in clouds),
                  cloud_mass_fraction=fsum(clouds)/total, temperatures_K=describe(temperatures),
                  density_kg_m3=describe(density), mass_mean_K=mass_mean, hot_mass_fractions=hot)
    require(output["density_kg_m3"] == v["density_kg_m3"], "density distribution")
    final = Path("temperature.json")
    final.write_text(json.dumps(output, sort_keys=True, indent=2, allow_nan=False)+"\n")
    print("Verified", digest(final.read_bytes()), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
