#!/usr/bin/env python3
"""Replay live and passive gas quadrature sites on the short C2 volume histories."""
import argparse
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

sys.path.append(str(Path(__file__).resolve().parent.parent))
import review as v


REGIMES = ("static", "expanding")
POLICIES = ("fresh", "retained")
SAMPLES = tuple((p, level) for p in POLICIES for level in range(3))
BASE = ("integrated", 0)
QUALITY = 2e-9
COLUMNS = dict(SITES="regime policy level", REFERENCE="i side",
               SITE="policy level count payload sha", ACC="species id x y z")


def label(variant):
    return "-".join(map(str, variant))


def receipt(directory, case, run, binary):
    name = label(case)
    v.require(run["args"] == ["timeout", "900", "./solver", "sites", *map(str, case)]
              and run["inputs"] == {"solver": binary} and run["return_code"] == 0
              and run["cpu"] == run["threads"] == 1 and run["memory"] == "2Gi"
              and run["compression"] == "gzip" and run["trailing_lfs_removed"] in (0, 1),
              "site command or resources "+name)
    arch, cpu, _, memory = run["resources"]
    v.require((arch, cpu, memory) == ("x86_64", "1", "2147483648"), "observed resources "+name)
    packed = (directory/(name+".txt.gz")).read_bytes()
    v.require(sha256(packed).hexdigest() == run["archived_sha256"], "archive hash "+name)
    raw = gzip.decompress(packed)
    v.require(sha256(raw+b"\n"*run["trailing_lfs_removed"]).hexdigest() == run["output_sha256"],
              "output hash "+name)
    return raw


class Records(v.Records):
    """Remove only complete references in their registered positions."""

    def __init__(self, raw):
        super().__init__(raw)
        self.canonical = []

    def extra(self, tag, **expected):
        tokens = next(self.lines, "").split()
        keys = COLUMNS[tag].split()
        v.require(len(tokens) == len(keys)+1 and tokens[0] == tag, "missing or malformed "+tag)
        row = {}
        for key, part in zip(keys, tokens[1:]):
            name, eq, value = part.partition("=")
            v.require(name == key and eq and value, tag+" column "+key)
            if key in ("i", "id", "level", "count", "payload"):
                v.require(re.fullmatch("[0-9]+", value), "bad integer "+key)
                value = int(value)
            elif key in v.XYZ:
                value = float(value)
                v.require(math.isfinite(value), "nonfinite acceleration")
            row[key] = value
        v.require(all(row[k] == x for k, x in expected.items()), tag+" identity")
        return row

    def site(self, variant):
        p, level = variant
        header = self.extra("SITE", policy=p, level=level)
        v.require(header["count"] == 2592*8**level and 0 < header["payload"] <= 64*2**20
                  and v.DIGEST.fullmatch(header["sha"]), "site inventory, payload or digest")
        field = {s: [self.extra("ACC", species=s, id=j) for j in range(v.N)] for s in v.SPECIES}
        return header, field

    def reference(self, i, side, variant):
        self.extra("REFERENCE", i=i, side=side)
        base = self.take("FORCE", i=i, side="base"), self.field(i, "base")
        fine = self.take("REFINE")
        v.require(fine["status"] == "ok", "missing integrated refinement")
        variants = SAMPLES if variant == BASE else (variant,)
        refined = fine, self.field(i, "refine")
        return base, refined, {label(k): self.site(k) for k in variants}

    def keep(self, count):
        rows = [next(self.lines, "") for _ in range(count)]
        v.require(all(rows), "truncated trajectory")
        self.canonical.extend(rows)
        return v.Records("\n".join(rows).encode("ascii"))

    def history(self, regime, variant):
        self.extra("SITES", regime=regime, policy=variant[0], level=variant[1])
        block = 1+2*v.N  # STATE/GAS/DM or FORCE/FIELD
        self.keep(1+block)
        kicks = []
        for i in range(1, 5):
            sides = ("open", "close")
            reference = [self.reference(i, s, variant) for s in sides]
            for side, extra in zip(sides, reference):
                r = self.keep(block)
                applied = r.take("FORCE", i=i, side=side), r.field(i, side)
                kicks.append((*extra, applied))
            self.keep(3*v.N+1+block)  # all faces, step, new state
        self.keep(1)  # restart
        r = self.keep(block)
        final = r.take("REFINE")
        v.require(final["status"] == "ok", "missing final refinement")
        row, field = kicks[-1][1]
        v.require(r.field(4, "refine") == field and all(
            final[k] == row[k] for k in ("evaluations", "u", "du", "net", "half_m_phi", "identity")),
            "different final integrated reference")
        self.keep(1)
        v.require(next(self.lines, None) is None, "trailing site records")
        raw = ("\n".join(self.canonical)+"\n").encode("ascii")
        return v.read(raw, (regime, "offset", 30, 4)), kicks


def metrics(errors, weights):
    v.require(len(errors) == len(weights) > 0 and all(m > 0 for m in weights), "metric inventory")
    return dict(maximum=max(errors), rms=math.sqrt(math.fsum(e*e for e in errors)/len(errors)),
                weighted_rms=math.sqrt(math.fsum(m*e*e for m, e in zip(weights, errors))/math.fsum(weights)))


def acceleration(field, ref, bodies, impulse=None):
    """Euclidean acceleration differences by ID, never a componentwise maximum."""
    result = {}
    for s in v.SPECIES:
        errors = [v.norm(v.delta(v.vector(f), v.vector(g))) for f, g in zip(field[s], ref[s])]
        result[s] = metrics(errors, [p["mass"] for p in bodies[s]])
        if impulse is not None:
            factor, ledger = impulse
            for j, error in enumerate(errors):
                ledger[s][j].append(factor*error)
    return result


def kick_bound(ledger):
    """Keep the same ID while summing over opening and closing impulses."""
    out = {}
    for s in v.SPECIES:
        v.require(len(ledger[s]) == v.N and all(len(r) == 8 for r in ledger[s]), "kick inventory")
        values = [math.fsum(r) for r in ledger[s]]
        out[s] = dict(maximum=max(values), id=values.index(max(values)))
    return out


def continuity(before, after):
    v.require(before.keys() == after.keys(), "different variant set")
    for key in before:
        v.require(before[key] == after[key], "changed site digest, payload or force at shared boundary")


def repeat_reference(before, after):
    """A closing and next opening have the same masses and positions."""
    for (a, x), (b, y) in zip(before[:2], after[:2]):
        v.require(all(a[k] == b[k] for k in a.keys()-{"i", "side"}), "changed reference summary")
        for s in v.SPECIES:
            for f, g in zip(x[s], y[s]):
                v.require(v.vector(f) == v.vector(g) and f["phi"] == g["phi"], "changed reference field")


def selected(variant, base, samples, applied):
    (f, integrated), (g, actual) = base, applied
    for key in ("nodes", "entries", "evaluations", "pm_energy", "diagonal", "short_gas",
                "short_cross", "short_points", "u", "u_gas", "half_m_phi"):
        v.require(f[key] == g[key], "different integrated diagnostic "+key)
    chosen = integrated if variant == BASE else samples[label(variant)][1]
    for s in v.SPECIES:
        for x, y, z in zip(actual[s], chosen[s], integrated[s]):
            v.require(v.vector(x) == v.vector(y) and x["phi"] == z["phi"],
                      "selected acceleration or diagnostic potential mismatch")


def net(field, bodies):
    value = v.norm(v.sum_vectors([v.scalar(p["mass"], v.vector(f)) for s in v.SPECIES
                                  for p, f in zip(bodies[s], field[s])]))
    v.require(value <= v.FORCE_TOL, "nonreciprocal sample")
    return value


def reduce_case(history, kicks, variant):
    summary, frames = history
    out, ledger = [], {}
    for k, (base, refined, samples, applied) in enumerate(kicks):
        i, closing = divmod(k, 2)
        bodies = frames[i+closing][1]
        factor = summary["steps"][i]["k1" if closing else "k0"]
        if i and not closing:
            continuity(kicks[k-1][2], samples)
            repeat_reference(kicks[k-1], kicks[k])
        selected(variant, base, samples, applied)
        f, integrated = base
        fine, ref = refined
        v.check_force(f, integrated, bodies, "offset")
        v.refinement(fine, integrated, ref, bodies, f["u"])
        errors = acceleration(integrated, ref, bodies)
        du = fine["u"]-f["u"]
        v.require(max(abs(du), abs(fine["du"]), *(errors[s]["maximum"] for s in v.SPECIES))
                  <= QUALITY, "unresolved integrated force or binding")
        comparisons = {}
        for name, (header, field) in samples.items():
            if name not in ledger:
                ledger[name] = {s: [[] for _ in range(v.N)] for s in v.SPECIES}
            comparisons[name] = dict(header, net=net(field, bodies),
                                     **acceleration(field, ref, bodies, (factor, ledger[name])))
        out.append(dict(i=i+1, side="close" if closing else "open", factor=factor,
                        depth_change=errors, du=du, fine_net=fine["net"],
                        fine_evaluations=fine["evaluations"], samples=comparisons))
    return dict(trajectory=summary, kicks=out,
                impulse_bounds={name: kick_bound(rows) for name, rows in ledger.items()})


def sampling(kicks):
    """Compare levels at identical physical states, retaining every reversal or tie."""
    v.require([(r["i"], r["side"]) for r in kicks] ==
              [(i, s) for i in range(1, 5) for s in ("open", "close")], "passive kick inventory")
    failed = {p: [] for p in POLICIES}
    for r in kicks:
        v.require(set(r["samples"]) == set(map(label, SAMPLES)), "passive sample inventory")
        for p in POLICIES:
            for s in v.SPECIES:
                rms = [r["samples"][label((p, level))][s]["weighted_rms"] for level in range(3)]
                v.require(all(math.isfinite(x) and x >= 0 for x in rms), "invalid RMS")
                for level, (x, y) in enumerate(zip(rms, rms[1:])):
                    if y >= x:
                        failed[p].append(dict(i=r["i"], side=r["side"], species=s,
                                              from_level=level, before=x, after=y))
    return dict(passed=not failed["fresh"], comparisons_per_policy=32, nondecreasing=failed)


def state_difference(base, live):
    """Per-ID drift of live variables. Weights use integrated trajectory masses."""
    result = []
    for (state, x, _, _), (_, y, _, _) in zip(base, live):
        frame = dict(i=state["i"])
        for s in v.SPECIES:
            old, new = x[s], y[s]
            weights = [p["mass"] for p in old]

            def difference(get, periodic=False):
                def metric(a, b):
                    dx = v.delta(get(b), get(a))
                    return v.norm([math.remainder(t, 1.) for t in dx] if periodic else dx)
                return metrics([metric(a, b) for a, b in zip(old, new)], weights)

            frame[s] = dict(position=difference(v.vector, True),
                            q=difference(v.gas_q if s == "gas" else lambda r: v.vector(r, v.Q)))
            if s == "gas":
                frame[s]["centroid"] = difference(lambda r: v.vector(r, ("cx", "cy", "cz")), True)
                frame[s]["density"] = difference(lambda r: (r["mass"]/r["volume"],))
                for k in ("pressure", "mass", "volume", "energy", "width"):
                    frame[s][k] = difference(lambda r: (r[k],))
        result.append(frame)
    return result


def baseline(directory, regime, frames):
    """Check all saved states by ID against the authenticated earlier four-step run."""
    archive = json.loads((directory/"expanding.json").read_bytes(), object_pairs_hook=v.unique)
    meta = json.loads((directory/"rows"/"provenance.json").read_bytes(), object_pairs_hook=v.unique)
    case = (regime, "offset", 30, 4)
    name = v.name(case)
    v.require(archive["passed"] is True and archive["through"] == "expanding"
              and archive["revision"] == meta["revision"]
              and archive["binary"] == meta["binaries"]["volume-expansion"], "parent archive")
    raw = v.receipt(directory/"rows", case, meta["runs"][name], archive["binary"])
    old, source = v.read(raw, case)
    v.require(all(old[k] == archive["cases"][name][k] for k in ("states", "forces", "restart"))
              and len(source) == len(frames) == 5, "old integrated inventory")
    errors = []
    for (a, x, _, _), (b, y, _, _) in zip(source, frames):
        for p, q in [(a, b), *((p, q) for s in v.SPECIES for p, q in zip(x[s], y[s]))]:
            for k in p.keys()-{"sha", "id", "i"}:
                errors.append(v.near(p[k], q[k], "integrated state "+k, 1e-11))
    return dict(scalars=len(errors), nonidentical=sum(e != 0 for e in errors),
                maximum=max(errors), old_output_sha256=meta["runs"][name]["output_sha256"])


def review(directory, through):
    directory = directory.resolve()
    previous = v.review(directory.parent.parent/"rows", "expanding")
    v.require(previous["passed"] is True, "original integrated controls")
    manifest = (directory/"provenance.json").read_bytes()
    meta = json.loads(manifest, object_pairs_hook=v.unique)
    binary = meta["binaries"]["volume-expansion"]
    v.require(v.DIGEST.fullmatch(binary) and re.fullmatch("[a-f0-9]{40}", meta["revision"])
              and meta["profile"] == "release" and meta["lto"] == "off" and meta["codegen_units"] == 16,
              "build identity")
    results, workflows = {}, set()
    for regime in REGIMES[:REGIMES.index(through)+1]:
        cases = {}
        for variant in (BASE, *SAMPLES):
            case = (regime, *variant)
            name = label(case)
            run = meta["runs"][name]
            v.require(run["name"] and run["name"] not in workflows, "duplicate workflow")
            workflows.add(run["name"])
            history, kicks = Records(receipt(directory, case, run, binary)).history(regime, variant)
            result = reduce_case(history, kicks, variant)
            if variant == BASE:
                integrated, initial = history, kicks[0]
                result["original_build"] = baseline(directory.parent.parent, regime, history[1])
                decision = sampling(result["kicks"])
            else:
                key = label(variant)
                v.require(history[1][0][:2] == integrated[1][0][:2] and kicks[0][:2] == initial[:2],
                          "different initial state or integrated reference")
                continuity({key: initial[2][key]}, kicks[0][2])
                result["state_drift"] = state_difference(integrated[1], history[1])
                result["versus_integrated"] = v.compare(integrated, history)
            cases[name] = result
        results[regime] = dict(cases=cases, sampling=decision)
    return dict(through=through, binary=binary, revision=meta["revision"],
                manifest=sha256(manifest).hexdigest(),
                binding="Integrated volume diagnostic on each trajectory, including sampled runs.",
                acceleration_reference="Depth 1 on the same state at each applied kick.",
                engineering_passed=True, sampling_passed=all(d["sampling"]["passed"] for d in results.values()),
                regimes=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", choices=REGIMES, required=True)
    args = parser.parse_args()
    try:
        report = review(args.rows, args.through)
        print(json.dumps(report, allow_nan=False, sort_keys=True, indent=2))
    except (ValueError, KeyError, TypeError, OSError, ArithmeticError, EOFError, IndexError) as error:
        parser.exit(2, f"engineering or replay failure: {error}\n")
    raise SystemExit(0 if report["sampling_passed"] else 1)
