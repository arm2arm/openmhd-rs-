"""Replay command receipts and compare source tables with physical records."""

import csv
from hashlib import sha256
import json
from math import fsum, isfinite, pi
from pathlib import Path
import re

from checkpoint import decode, require

MATTER = 3 * 0.308 * 100**2 * 50**3 / (8 * pi * 43.0187083681447)
BARYONS = MATTER * (0.0482 / 0.308)
TOL = 1e-11


def sha(data):
    return sha256(data).hexdigest()


def verify_receipt(entry, prefix, name, args, cpu, memory, *, threads=1):
    lines = entry["receipt"].splitlines()
    require(entry["source"].startswith(prefix) and entry["name"] == name, "workflow")
    require((entry["cpu"], entry["threads"], entry["memory"]) == (cpu, threads, memory), "resources")
    require(entry["args"] == args, name + " command")
    for path, digest in entry["inputs"].items():
        require(digest + "  " + path in lines, path + " input")
    text = entry["progress"]
    digest = sha(text.encode())
    require(entry["output_sha256"] == digest and lines[-2:] == ["status 0", digest + "  progress"],
            name + " exit or progress")
    return text


def evidence(driver, prefix, group):
    here = Path(driver.__file__).resolve().parent
    receipts = json.loads((here / "evidence/receipts.json").read_bytes())
    require(set(receipts) == driver.CASES, "workflow list")
    files = {}
    for key, entry in receipts.items():
        n = int(key[-1])
        name = f"om26-{group}{prefix}{key}-box.1"
        text = verify_receipt(entry, prefix, name, ["timeout", "900", "python3", "-B", "case.py", key],
                              n, "8Gi")
        require(text.splitlines()[-1] == "verified " + key, "incomplete run")
        require(sha((here / "case.py").read_bytes()) == entry["inputs"]["case.py"], "driver")
        args = driver.inputs(key)
        cmd = ["./bin/mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(n), "./solver", *args]
        require("COMMAND " + json.dumps(cmd) in text, "unexpected solver arguments")
        if key in driver.READS:
            prior = here / "evidence" / (driver.READS[key] + ".xz")
            digest = sha(prior.read_bytes())
            require("INPUT " + digest in text and entry["inputs"]["previous.xz"] == digest,
                    "changed continuation")
        if key not in driver.WRITES:
            expect = ("different distributed checkpoint settings" if key == "clock3"
                      else "winds require a single process")
            require(expect in text and f"REFUSED {key} unchanged" in text and "OUTPUT " not in text,
                    "rejection")
            continue
        pids = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
        require(sorted(int(r) for r, _ in pids) == list(range(n)) and
                len(set(p for _, p in pids)) == n, "MPI process set")
        blob = (here / "evidence" / (key + ".xz")).read_bytes()
        require(f"OUTPUT {sha(blob)} {len(blob)}" in text, key + " archive")
        digests = json.loads(next(s[6:] for s in text.splitlines() if s.startswith("FILES ")))
        require(digests[f"a-{args[3]}.bin"] == digests["restart.bin"], "endpoint snapshot")
        data = driver.unpack(blob)
        require(set(p for p in digests if p.endswith(".tsv")) == set(p for p in data if p.endswith(".tsv")),
                "history list")
        require(all(sha(b) == digests[path] for path, b in data.items()), key + " file digests")
        files[key] = data
    for part in ("solver", "mpi.tar", "case.py"):
        require(len({v["inputs"][part] for v in receipts.values()}) == 1, "changed " + part)
    return files, receipts


def check(x, y, field):
    require(isfinite(x) and isfinite(y), field + " nonfinite")
    delta = abs(x - y) / max(abs(x), abs(y)) if x or y else 0.
    require(delta <= TOL, f"{field} relative difference {delta} ({x} vs {y})")
    return delta


def rows(content):
    result = []
    for record in csv.DictReader(content.decode().splitlines(), delimiter="\t"):
        values = {k: int(v, 16) if k in ("id", "parent") else float(v)
                  for k, v in record.items()}
        require(all(map(isfinite, values.values())), "nonfinite table")
        result.append(values)
    return result


def compare_tables(a, b):
    require(len(a) == len(b), "row counts")
    largest = 0.
    for left, right in zip(a, b, strict=True):
        require(left.keys() == right.keys(), "column names")
        for field in left:
            largest = max(largest, check(left[field], right[field], field))
    return largest


def check_snapshot(state, initial_metals):
    check(state["dark"], MATTER - BARYONS, "dark mass")
    check(state["volume"], 50.**3, "box volume")
    records, hole = state["birth_records"], state["hole"]
    mass = state["gas"] + fsum(s[5] for s in records) + (hole[6] if hole else 0)
    metals = state["gas_metals"] + fsum(s[6] for s in records) + (hole[7] if hole else 0)
    return (check(mass, BARYONS, "snapshot mass"),
            check(metals, initial_metals + state["total"][5], "snapshot metals"))


def audit(data, ranks, cells, target, first, end, sink=False, dense=False, *, particle_eta=None, wind=None,
          magnetic=None):
    state = decode(data["restart.bin"], ranks, cells, target, first, end, sink,
                   particle_eta=particle_eta, wind=wind, magnetic=magnetic)
    metals = BARYONS * 0.001 if dense else 0.
    mass_err, metal_err = check_snapshot(state, metals)
    sources = rows(data["sources.tsv"])
    holes = rows(data["holes.tsv"]) if sink else []
    births = sorted((b for name, buf in data.items() if name.startswith("births-rank-")
                     for b in rows(buf)), key=lambda b: b["id"])
    require(len(births) == state["stars"], "number of birth records")
    for birth, saved in zip(births, state["birth_records"], strict=True):
        names = "id parent step a elapsed_s mass metals thermal".split()
        require(tuple(birth[k] for k in names) == saved[:8], "stellar identity or transfers")
    steps = state["steps"]
    require(len(sources) == steps and len(holes) == (steps if sink else 0), "history length")
    require(sources[-1]["a"] == end and sources[-1]["stars"] == state["stars"], "history endpoint")
    require(int(data["history.tsv"].splitlines()[-1].split()[1]) == steps, "box history endpoint")
    for j, s in enumerate(sources, start=1):
        require(s["step"] == j and s["dt_s"] > 0 and s["gas"] > 0, "source history")
        require(s["expected_sfr_msun_yr"] > 0 if dense else s["expected_sfr_msun_yr"] >= 0, "SFR")
        check(s["expected_sfr_msun_yr"], s["expected_step"] * 1.e10 / 0.678 * 31557600 / s["dt_s"],
              "expected locked mass per year")
        group = [b for b in births if b["step"] == j]
        require(all(b["a"] == s["a"] and b["elapsed_s"] == s["elapsed_s"] for b in group),
                "birth epoch")
        require(sum(b["step"] <= j for b in births) == s["stars"], "stepwise birth counts")
        check(fsum(b["mass"] for b in group), s["drawn_step"], "step stellar mass")
        for total, step in (("drawn", "drawn_step"), ("expected", "expected_step"),
                            ("elapsed_s", "dt_s")):
            check(fsum(row[step] for row in sources[:j]), s[total], total)
        h = holes[j-1] if sink else {}
        if sink:
            require(h["step"] == j and h["a"] == s["a"] and h["active_since"] == 0.0101 and
                    h["host_stars"] >= 1.2 and h["seeded"] == 0.002, "seed activation")
            require(h["accreted_step"] == h["heat_step"] == 0. if j == 1 else
                    h["actual_kg_s"] > 0 and h["accreted_step"] > 0 and h["heat_step"] > 0, "accretion")
            check(h["mass"], h["seeded"] + h["accreted"], "hole mass")
            check(h["heat_step"], 0.005 * h["accreted_step"] * 299792.458**2, "K08 heat")
        mass_err = max(mass_err, check(s["gas"] + s["drawn"] + h.get("mass", 0.), BARYONS, "mass"))
        z = s["gas_metals"] + s["stellar_metals"] + h.get("metals", 0.)
        metal_err = max(metal_err, check(z, metals + s["new_metals"], "metals"))
    for name in ("gas", "gas_metals"):
        check(state[name], sources[-1][name], name)
    check(state["expected_by_cell"], sources[-1]["expected_step"], "cell expectations")
    names = ("elapsed_s formed returned expected drawn new_metals stellar_metals cooled heated "
             "supernovae stellar_thermal stellar_kinetic scaled_thermal scaled_binding px py pz").split()
    require(tuple(sources[-1][k] for k in names) == state["total"], "source totals in file")
    if sink:
        names = ("x y z u v w mass metals active_since host_stars radius_kpc_h density_kg_m3 sound_m_s "
                 "bondi_kg_s eddington_kg_s seeded_step accreted_step heat_step swallowed_step "
                 "seeded accreted heat swallowed scaled_exchange").split()
        # holes.tsv records cumulative scaled exchange. Its step value is
        # only stored in the checkpoint, between the other two budgets.
        h = state["hole"]
        require([holes[-1][k] for k in names] == h[:19] + h[20:], "sink in file")
        before = holes[-2]["scaled_exchange"] if steps > 1 else 0.
        check(before + h[19], h[24], "cumulative hole exchange")
    report = {k: state[k] for k in ("steps", "epoch", "repeated", "hashes", "stars", "pages", "gas", "dark")}
    report.update(baryon_error=mass_err, metal_error=metal_err, sfr_msun_yr=sources[-1]["expected_sfr_msun_yr"])
    if wind is not None:
        report.update({name: state[name] for name in ("positive_credits", "wind", "momentum")})
    if magnetic is not None:
        report.update({name: state[name] for name in ("magnetic", "field_energy", "peak_potential")})
    return report, sources, holes, births
