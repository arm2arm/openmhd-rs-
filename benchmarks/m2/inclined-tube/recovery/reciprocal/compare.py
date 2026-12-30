"""Reciprocal and crossed Figure 15 measurements on paired magnetic states."""
from hashlib import sha256
import json
import lzma
import math
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "same-state"))
from measure import (CLOCKS, METRICS, PIN, RULES, SCALE, TERMS, TOL, checked,
                     comparison, numbers, parse_case, require, rows, scaled)
from extract import stage

OLD_JOBS = "843b82fff477cc43c64993b0c676660e6b28b361fabb326322f472e140df9784"
OLD_REPORT = "95e1883b711ab88ec2aa513b4a8fe271ed6d7245244bd414a5c78e4d639e03f5"
KIND = {"d": "drift", "l": "local"}
FULL = ("dd", "dl", "ld", "ll")
EMF = ("raw", "correction", "native_net", "native_minus_common")


def effects(dd, dl, ld, ll):
    # Average the two paths around a 2 x 2 design. Keep the interaction.
    a, b = dd-ld, dl-ll
    c, d = dd-dl, ld-ll
    state, predictor = (a+b)/2, (c+d)/2
    require(abs(a-b-c+d) <= TOL and abs(state+predictor-dd+ll) <= TOL,
            "effect closure")
    return dict(total=dd-ll, incoming=state, predictor=predictor, interaction=a-b,
                incoming_at_d=a, incoming_at_l=b, predictor_at_d=c, predictor_at_l=d)


def native_rates(prior, raw, final, common, dt, b2, maximum):
    # Bound scalar discrepancies with the measured maximum vector discrepancy.
    # For energy use | ||u||² - ||v||² | <= ||u-v|| (||u|| + ||v||).
    r = maximum*SCALE/math.sqrt(b2)
    require(abs(final["energy"]-common["energy"]) <=
            r*(math.sqrt(final["energy"])+math.sqrt(common["energy"]))+TOL
            and abs(final["axial"]-common["axial"]) <= r+TOL
            and abs(final["translation"]-common["translation"]) <= maximum+TOL,
            "native discrepancy")
    result = {}
    for key in METRICS:
        x, y = raw[key]-prior[key], final[key]-raw[key]
        z, e = final[key]-prior[key], final[key]-common[key]
        require(abs(x+y-z) <= TOL, "native correction")
        result[key] = dict(zip(EMF, (v/dt for v in (x, y, z, e))))
    return result


def field_hashes(blob, n, j):
    # The independent LL replay checks the frame length, clock, paired
    # row layout, both fields and conserved totals before extracting hashes.
    count = 2*n**3
    start = len(f"PAIRED_TUBE_1 {n}\n")+j*(8+208*count)+8
    data = memoryview(blob)[start:start+208*count]
    require(len(data) == 208*count, "short paired field")
    h = [sha256(), sha256()]
    for row in struct.iter_unpack("<80x24s56x24s24x", data):
        for digest, b in zip(h, row):
            digest.update(b)
    return dict(zip(KIND, (x.hexdigest() for x in h)))


def agree(a, b):
    require(a["field_digest"] == b["field_digest"] and all(
        a["rules"][name]["hashes"]["opening_flux"] ==
        b["rules"][name]["hashes"]["opening_flux"] for name in RULES),
        "predictor changed opening input")


def archived_first(case, gas, flux):
    rule = case["rules"]["drift"]
    for i, key in enumerate(("opening_flux", "predictor_flux")):
        require(rule["hashes"][key] == gas[i].split()[2], "first Drift flux")
    x, y = stage(gas[1], 1, 20), stage(flux[1], 1, 19)
    discrepancy = 0.
    for values, measured in [(x[:3], rule["emf"]["final"]),
                             (x[3:6], rule["emf"]["raw"]),
                             (y[:3], rule["fields"]["target"])]:
        previous = scaled([*values, 0.], case["initial_b2"])
        for key in ("energy", "axial", "mean_over_scale"):
            discrepancy = max(discrepancy, abs(measured[key]-previous[key]))
    require(discrepancy <= TOL, "first Drift moments")
    return discrepancy


def read(job, pair, n, j, b2, ref, digest, archive):
    text = job["progress"]
    require(rows(text, "PAIR ") == [[pair]] and f"PAIR_RULE={pair} " in job["args"][-1]
            and job["inputs"]["pairs.bin.xz"] == archive, "wrong pairing")
    data = parse_case(job, n, j*4*n, b2, ref[KIND[pair[0]]][j], KIND[pair[1]])
    require(data["field_digest"] == digest[pair[0]], "wrong incoming field")
    return add_emf(data, text)


def add_emf(data, text):
    b2 = data["initial_b2"]
    emf = rows(text, "EMF ")
    require(tuple(s[0] for s in emf) == tuple(data["rules"]), "EMF inventory")
    for name, *tokens in emf:
        rule = data["rules"][name]
        values = numbers(tokens, 8)
        raw, final = scaled(values[:4], b2), scaled(values[4:], b2)
        rates = native_rates(data["prior"], raw, final, rule["fields"]["final"],
                             data["dt"], b2, rule["native"]["final_difference"])
        rule["emf"] = dict(raw=raw, final=final, rates=rates)
    return data


def mesh(n, jobs, local):
    ref = json.loads(checked(f"report{n}.json", PIN[f"local{n}"]))
    files = (ref["run"] if n == 32 else ref["runs"]["local"])["files"]

    def content(name, ext):
        return lzma.decompress(checked(f"{name}{n}.xz", files[f"{name}.{ext}.xz"]))

    blob = content("pairs", "bin")
    cases = {}
    for j, clock in enumerate(CLOCKS):
        hashes = field_hashes(blob, n, j)
        ll = local[clock]
        require(ll["field_digest"] == hashes["l"], "archived Local input")
        group = {"ll": ll}
        for pair in (("dd",) if j == 0 else FULL[:-1]):
            job = jobs[f"n{n}-s{j*4*n}-{pair}"]
            group[pair] = read(job, pair, n, j, ll["initial_b2"], ref["frames"],
                               hashes, files["pairs.bin.xz"])
            require(group[pair]["gas"] == ll["gas"], "different coupled gas")
        if j == 0:
            agree(group["dd"], ll)
            gas, flux = [content(name, "txt").decode().splitlines() for name in ("stages", "flux")]
            group["dd"]["first_step_error"] = archived_first(group["dd"], gas, flux)
        else:
            agree(group["dd"], group["dl"])
            agree(group["ld"], ll)
        cases[clock] = group
    return cases


def compare(jobs):
    require(len(jobs) == 8 and len({j["name"] for j in jobs.values()}) == 8 and
            len({j["inputs"]["solver"] for j in jobs.values()}) == 1, "probe jobs")
    local = comparison(json.loads(checked("previous.json", OLD_JOBS)))
    require(local == json.loads(checked("accepted.json", OLD_REPORT)), "Local replay changed")
    coarse, fine = [mesh(n, jobs, local[key]) for n, key in ((16, "coarse"), (32, "fine"))]
    rates = {}
    for clock in CLOCKS:
        rates[clock] = {}
        for pair in coarse[clock]:
            by_name = {}
            for name in RULES:
                a, b = [m[clock][pair]["rules"][name] for m in (coarse, fine)]
                by_name[name] = {}
                for key in METRICS:
                    change = {t: b["rates"][key][t]-a["rates"][key][t] for t in TERMS}
                    if pair != "ll":
                        u, v = [x["emf"]["rates"][key] for x in (a, b)]
                        change.update({t: v[t]-u[t] for t in EMF})
                        require(abs(change["native_net"]-change["net"]
                                    - change["native_minus_common"]) <= TOL, "net closure")
                    by_name[name][key] = change
            rates[clock][pair] = by_name
    ep = rates["endpoint"]
    split = {name: {key: {term: effects(*(ep[p][name][key][term] for p in FULL))
                          for term in TERMS} for key in METRICS} for name in RULES}
    # The reused LL fields are fully archived in accepted.json.
    for grid in (coarse, fine):
        for group in grid.values():
            del group["ll"]
    return dict(coarse=coarse, fine=fine, fine_minus_coarse_rates=rates, endpoint_effects=split)


if __name__ == "__main__":
    print(json.dumps(compare(json.loads(Path("measurements.json").read_bytes())),
                     indent=2, sort_keys=True, allow_nan=False))
