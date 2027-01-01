"""One frozen gas checkpoint. Read only the original, hash-bound state on REANA."""
import gzip
from hashlib import sha256
import json
from math import fsum, isfinite
from pathlib import Path
from struct import iter_unpack, pack, unpack_from
import subprocess
import sys

from compare import COLD, SN, U4, Reference
from reference import GIGAYEAR, MP, X, need, root, state

A = .205
MODES = ("zero", "synthetic")
RULES = ("fixed", "ionized", "atomic")
TIMES = (1, 4, 8)


def sha(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def independent(mode, rule, epoch=A):
    # At exactly the join the evaporation factor is A0. Eliminate the
    # cloud fraction calorically and bisect the hot-phase loss residual.
    reference = Reference("zero", 1.) if rule == "fixed" else Reference(mode, epoch)
    sn = .75*SN
    gain = (.1*sn-.9*COLD)/(2.1*GIGAYEAR)

    def difference(log_n):
        n = 10.**log_n
        target = state(n, reference.rates, temperature=1e4)[0] if rule == "atomic" else U4
        hot = (target-COLD)/(sn/1001)
        need(0 < hot < 1, "hot fraction")
        gas = state(n*hot, reference.rates, u=COLD+sn/1001)
        return hot*reference.loss(n*hot, gas)/gain-(1-hot)
    return 10.**root(difference, -8., 4.)


def read_checkpoint(parent, minimum):
    raw = Path("state.bin").read_bytes()
    need(sha256(raw).hexdigest() == parent["checkpoint"] and parent["a"] == A, "endpoint")
    key = sha256(raw[:2016]).digest()
    need(raw[2016:2048] == key, "header")
    tag = pack("<8sQdd", b"C3part03", 2, .001, 8.)
    if parent["radiation"]:
        fields = parent["radiation"].split()
        need(fields[:3] == ["C3UV1", "synthetic-v1", "dark-through-onset"], "public field")
        tag += b"C3rad001"+bytes.fromhex(fields[6])
    need(raw.startswith(tag), "radiation and clock")
    header = raw[len(tag):2016]
    n = parent["gas_cells"]
    need(n in (32**3, 64**3) and unpack_from("<Q", header, 216)[0] == n, "count")
    anchor = 13041 if n == 32**3 else 126830
    need(unpack_from("<8sddQ8sdd", header) ==
         (b"C3k08v01", .202, 245., anchor, b"C3wind01", .25, 2.), "source")
    mass, length = unpack_from("<dd", header, 56+11*8)
    a, first, threshold = unpack_from("<3d", header, 240)
    need((a, first, threshold) == (A, .2, parent["threshold"]), "epoch and fixed threshold")
    factor = mass/(length*A)**3
    saved, selected, digest = [], {}, sha256()
    pos = 2048
    for start in range(0, n, 256):
        block = raw[pos:pos+256*120]
        check = sha256(key+pack("<Q", pos)+block).digest()
        pos += 256*120
        need(raw[pos:pos+32] == check, "page")
        pos += 32
        digest.update(block)
        for i, row in enumerate(iter_unpack("<15d", block), start):
            m, e, _, volume = row[3:7]
            thermal = e-.5*fsum(p*p for p in row[7:10])/m
            rho = m/volume*factor
            z, cold = row[10:12]
            need(all(map(isfinite, row)) and thermal > 0 and volume > 0 and
                 0 <= cold < m and 0 <= z <= m, "gas")
            saved.append((m, thermal, rho))
            if rho > minimum or cold > 0:
                selected[i] = [m*mass, cold*mass, z*mass, thermal*mass*1e6/A**2,
                               volume*(A*length)**3]
    need(len(saved) == n and digest.hexdigest() == parent["rows"], "gas rows")
    dense = [m for m, _, rho in saved if rho > threshold]
    need(len(dense) == parent["dense_cells"], "dense count")
    for value, label in [(fsum(m for m, _, _ in saved), "gas"),
                         (fsum(e for _, e, _ in saved), "thermal"),
                         (fsum(dense), "dense_mass")]:
        need(abs(value-parent[label]) <= 1e-12*parent[label], label)
    return selected, mass


def invoke(cells):
    text = "".join(" ".join(map(str, [i]+row))+"\n" for i, row in cells.items())
    process = subprocess.run(["./response"], text=True, input=text,
                             capture_output=True, timeout=360)
    if process.returncode:
        raise RuntimeError(process.stderr[-1200:])
    joins, rows = {}, {}
    for line in process.stdout.splitlines():
        task, mode, rule, tail = line.split(" ", 3)
        key = mode+"-"+rule
        if task == "JOIN":
            need(key not in joins, "duplicate threshold")
            joins[key] = json.loads(tail)
        else:
            index, phase, calls, data = tail.split(" ", 3)
            group = key, int(index), int(calls)
            need(task == "CELL" and group not in rows, "duplicate response")
            rows[group] = phase, json.loads(data)
    need(set(joins) == {m+"-"+r for m in MODES for r in RULES} and
         len(rows) == len(joins)*len(cells)*len(TIMES), "coverage")
    return joins, rows


def inventory(row, cell):
    formed, locked, stellar_z, cooling, heating, wind, steps, refused, gas, cold, z, heat = row
    m, _, metals, thermal, _ = cell
    need(all(isfinite(v) and v >= 0 for v in row) and heat > 0 and gas > cold and steps > 0,
         "source output")
    return dict(mass=(gas+locked-m)/m, locked=(locked-.9*formed)/m,
                metals=(z+stellar_z-metals-.02*locked)/m,
                wind=(wind-.025*SN*formed)/thermal,
                energy=fsum((heat, -thermal, cooling, -heating, wind,
                             locked*COLD, -.1*SN*formed))/thermal)


def measure(parent):
    joins, _ = invoke({})
    thresholds = {}
    for mode in MODES:
        for rule in RULES:
            key = mode+"-"+rule
            rho, n, ion, atom = joins[key]
            reference = independent(mode, rule)
            need(abs(n/reference-1) <= 1e-8 and abs(n/(rho*X/MP*1e-6)-1) <= 1e-12,
                 "threshold "+key)
            if rule == "fixed":
                need(abs(rho/parent["threshold"]-1) <= 1e-12, "calibration")
            else:
                need(abs(ion if rule == "ionized" else atom) < 1e-9, "pressure "+key)
            thresholds[key] = dict(density=rho, nH=n, reference=reference,
                                   jump_ionized=ion, jump_atomic=atom)
    cells, unit = read_checkpoint(parent, min(r[0] for r in joins.values()))
    second, rows = invoke(cells)
    need(second == joins, "repeated joins")
    results = {}
    for key, entry in thresholds.items():
        above = [i for i, r in cells.items() if r[0]/r[4] > entry["density"]]
        levels = {}
        for times in TIMES:
            selected = {i: rows[key, i, times][1] for i in cells}
            checks = {i: inventory(r, cells[i]) for i, r in selected.items()}
            worst = max((abs(x) for r in checks.values() for x in r.values()), default=0.)
            def total(column):
                return fsum(r[column] for r in selected.values())
            levels[times] = dict(formed=total(0)/unit, locked=total(1)/unit, wind_J=total(5),
                                 cold=total(9)/unit, gas=total(8)/unit, steps=total(6),
                                 refused=total(7), worst=worst,
                                 forming=[i for i in cells if selected[i][0] > 0],
                                 rows=selected)
        four, eight = [levels[c]["formed"] for c in (4, 8)]
        diff = abs(four/eight-1) if eight else (0. if four == 0 else None)
        passed = diff is not None and diff <= .01 and all(row["worst"] <= 1e-9
                                                         for row in levels.values())
        results[key] = dict(above=above, above_mass=fsum(cells[i][0] for i in above)/unit,
                            phases={i: rows[key, i, 1][0] for i in cells},
                            levels=levels, refinement=diff, passed=passed)
    return dict(thresholds=thresholds, selected=cells, unit=unit,
                results=results, passed=all(x["passed"] for x in results.values()))


if __name__ == "__main__":
    need(sha("inputs.json") == sys.argv[1], "manifest")
    inputs = json.loads(Path("inputs.json").read_bytes())
    need(all(sha(f) == h for f, h in inputs.items()), "files")
    build = json.loads(Path("build.json").read_bytes())
    need(build["status"] == "finished" and all(c["status"] == 0 for c in build["commands"])
         and build["solver"]["gz"] == inputs["solver.gz"], "build")
    solver = Path("response")
    solver.write_bytes(gzip.decompress(Path("solver.gz").read_bytes()))
    solver.chmod(0o700)
    need(sha(solver) == build["solver"]["raw"], "binary")
    parent = json.loads(Path("parent.json").read_bytes())
    doc = dict(parent=parent, inputs=inputs, **measure(parent))
    path = Path("result.json")
    path.write_text(json.dumps(doc, sort_keys=True, indent=2, allow_nan=False)+"\n")
    print("Verified", sha(path))
