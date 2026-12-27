#!/usr/bin/env python3
"""Replay unit integrals of accepted SSPRK powers against the failed radial histories."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys
import zlib


HERE = Path(__file__).resolve().parent
OLD = HERE.parent
MANIFEST = "3801bcbac01f098cc4fadd970fa6fac46b5175aceec24013b47fc9252bddb4fb"
REPORTS = {
    6: "1e7eb1b1ae7c50bc9580ab52cc10efba3857b6ced9cb8a6cbf2ec4314f340434",
    12: "6f873cf51d156401f6e846ab1b12c219b68642ddf0b795c067d2c011fdb1767f",
    18: "034f4ef8ffb518505c35a6b40357231f6d7329e915f419361e6923c38919ca0a",
}
CASES = {f"{name}-axis-{cap}-18": (name, cap) for name in ("g2", "g53") for cap in (256, 512)}
FAILED = sorted(key+"/"+span for key, (name, _) in CASES.items()
                for span in (["12-18", "15-16", "16-17", "17-18"] +
                             (["0-18", "13-14", "14-15"] if name == "g53" else [])))
S, AREA, TOL = 1.5, 64., 1e-11
POWERS = ("reynolds trace_adv trace_pressure riemann face face_seam viscous viscous_cell "
          "gravity seam orbit gravity_work background lab peculiar").split()
MAXIMA = ["max_lab", "max_peculiar", "max_viscous"]
DELTAS = ["d_shear_work", "d_seam", "d_orbit", "d_gravity_work", "d_background", "d_lab"]
FIELDS = POWERS+MAXIMA+DELTAS
RATES = (16, 32, 64)
DIGEST = r"[0-9a-f]{64}"


def require(ok, label):
    if not ok:
        raise ValueError(label)


def close(x, y, label):
    error = x-y
    require(math.isfinite(error) and abs(error) <= TOL, f"{label} discrepancy {error}")
    return error


def inventory(meta, files):
    binary = meta["binaries"]["sheet-onset"]
    require(re.fullmatch(DIGEST, binary) and re.fullmatch("[0-9a-f]{40}", meta["revision"])
            and meta["profile"] == "release" and meta["lto"] == "off" and meta["codegen_units"] == 16,
            "release identity")
    observed = {k for k, job in meta["runs"].items() if k.startswith(("g2-", "g53-", "control-"))
                or job["args"][2:3] == ["./solver"]}
    require(observed == CASES.keys() and set(files) == {k+".txt.gz" for k in CASES},
            "radial inventory")
    return binary


def packet(packed, job, binary, key):
    """Native stdout ends in LF even if the transfer stripped it from the stored log."""
    name, cap = CASES[key]
    args = ["timeout", "5400", "./solver", "stage-work", name, "axis", str(cap), "18"]
    lfs = job["trailing_lfs_removed"]
    require(job["args"] == args and job["inputs"] == {"solver": binary}
            and all(type(job[k]) is int for k in ("return_code", "cpu", "threads"))
            and job["return_code"] == 0 and job["threads"] == job["cpu"] == 1
            and job["memory"] == "2Gi" and job["compression"] == "gzip"
            and type(lfs) is int and lfs in (0, 1), key+" receipt")
    arch, cores, _, memory = job["resources"]
    require((arch, cores, memory) == ("x86_64", "1", "2147483648"), key+" observed resources")
    require(sha256(packed).hexdigest() == job["archived_sha256"], key+" archive digest")
    raw = gzip.decompress(packed)+b"\n"*lfs
    require(sha256(raw).hexdigest() == job["output_sha256"] and raw.endswith(b"\n")
            and b"\r" not in raw, key+" native output")
    return iter(raw.decode("ascii").splitlines(keepends=True))


def parse(line, unit, first, last):
    fields = line.split()
    require(len(fields) == len(FIELDS)+4 and fields[:4] == ["WORK", str(unit), str(first), str(last)]
            and first <= last and line.endswith("\n"), "WORK order or accepted steps")
    values = dict(zip(FIELDS, map(float, fields[4:])))
    require(all(map(math.isfinite, values.values())), "nonfinite work")
    require(all(0 <= values[k] <= TOL for k in MAXIMA), "instantaneous power identities")
    return dict(unit=unit, first_step=first, last_step=last, **values)


def strip(lines, work):
    """Consume exactly one additional record immediately after each positive integer ROW."""
    last = 0
    for line in lines:
        require(not line.startswith("WORK"), "misplaced work")
        if line.startswith("ROW "):
            fields = line.split()
            t = float(fields[1])
            if t > 0 and t.is_integer():
                require(t == len(work)+1 and t <= 18, "missing unit boundary")
                first, last = last+1, int(fields[2])
                work.append(parse(next(lines, ""), int(t), first, last))
        yield line
    require(len(work) == 18, "missing unit work")


class Witness:
    """Mask only the two identical rollback digests or a verified checkpoint digest."""

    def __init__(self):
        self.rollback = {}
        self.checkpoints = []
        self.complete = False

    def physical(self, line):
        require(not self.complete, "data after COMPLETE")
        if line.startswith("TRY ") and not line.endswith(" - -\n"):
            match = re.fullmatch(r"(TRY ([0-9]+) [^ \n]+ (?:face|transport) [1-3]) ("+DIGEST+r") \3\n", line)
            require(match, "rollback digest mismatch")
            prefix, step, digest = match.groups()
            require(self.rollback.setdefault(step, digest) == digest, "changed retry state")
            return prefix+"\n"
        if line.startswith(("CHECKPOINT ", "COMPLETE ")):
            match = re.fullmatch(r"(CHECKPOINT|COMPLETE) ("+DIGEST+r")\n", line)
            require(match, "checkpoint syntax")
            kind, digest = match.groups()
            if kind == "CHECKPOINT":
                self.checkpoints.append(digest)
            else:
                require(len(self.checkpoints) == 3 and digest == self.checkpoints[-1], "completion digest")
                self.complete = True
            return kind+"\n"
        return line


def matched(current, previous, name, cap, binary, old_binary, witness, lab):
    """Feed the pinned history to the original reader after matching every physical byte."""
    def header(digest):
        return f"SHEET_CADENCE_V1 {name} axis {cap} 18 {digest}\n"

    require(next(current, "") == header(binary) and next(previous, "") == header(old_binary),
            "executable/seed header")
    yield header(old_binary)
    old = Witness()
    cells = []
    for i, line in enumerate(previous):
        new = next(current, "")
        require(new and witness.physical(new) == old.physical(line), f"changed physical line {i+2}")
        if line.startswith("CELL "):
            cells.append(float(line.split()[-1]))
        if line.startswith("CHECKPOINT "):
            require(len(cells) == 128**2, "lab cell count")
            lab.append(math.fsum(cells)/AREA)
            cells.clear()
        yield line
    require(next(current, None) is None and old.complete and witness.complete, "incomplete physical history")


def balance(work, left, right, gamma):
    """Check integrated powers, independent exchange deltas and endpoint energies per area."""
    require(work and right["t"]-left["t"] == len(work)
            and left["steps"]+1 == work[0]["first_step"] and right["steps"] == work[-1]["last_step"],
            "work coverage")
    for j, unit in enumerate(work):
        require(unit["unit"] == left["t"]+j+1 and unit["first_step"] <= unit["last_step"]
                and (not j or unit["first_step"] == work[j-1]["last_step"]+1), "noncontiguous work")
    total = {k: math.fsum(u[k] for u in work) for k in POWERS+DELTAS}

    def change(k):
        return right[k]-left[k]

    lab = total["seam"]+total["orbit"]+total["gravity_work"]
    peculiar = total["face"]+total["viscous"]+total["gravity_work"]-total["background"]
    gravity = change("potential")+total["d_gravity_work"]-total["d_background"]-total["d_shear_work"]
    kinetic_heat = change("pressure")/(gamma-1)+change("kinetic")+change("magnetic")
    losses = change("cooled")
    require(losses > 0, "non-increasing cooling")
    errors = dict(lab=close(total["lab"], lab, "lab power"),
                  peculiar=close(total["peculiar"], peculiar, "peculiar power"),
                  viscous=close(total["viscous"], total["viscous_cell"], "viscous power"),
                  lab_energy=close(total["d_lab"]+losses, total["lab"], "lab energy"),
                  peculiar_energy=close(kinetic_heat+losses, total["peculiar"], "peculiar energy"),
                  gravity_balance=close(change("gravity_balance"), gravity, "gravity balance"),
                  blend=close(change("blend_work"), total["face"]-total["riemann"], "applied blend"))
    for k in ("seam", "orbit", "gravity_work", "background", "shear_work"):
        errors["d_"+k] = close(total["d_"+k], total["gravity" if k == "shear_work" else k], k)
    physical = total["face"]+total["viscous"]+total["gravity"]
    errors["discrete"] = close(kinetic_heat+change("potential")+losses-change("gravity_balance"),
                               physical, "discrete work")
    return total, errors


def decompose(total, rows, gamma, original):
    """Return signed rates and ratios. No term is subtracted from the physical gate."""
    a, b = rows[0], rows[-1]
    length = b["t"]-a["t"]
    require(length > 0 and len(rows) > 1, "window duration")
    cooling = (b["cooled"]-a["cooled"])/length
    require(cooling > 0, "cooling")
    storage = ((b["pressure"]-a["pressure"])/(gamma-1)
               +math.fsum(b[k]-a[k] for k in ("kinetic", "magnetic", "potential")))/length
    sampled = {k: S*math.fsum((l[k]+r[k])*(r["t"]-l["t"])/2 for l, r in zip(rows, rows[1:]))
               for k in ("reynolds", "viscous", "gravity")}
    terms = dict(advection=total["trace_adv"]-total["reynolds"], pressure=total["trace_pressure"],
                 riemann=total["riemann"]-total["trace_adv"]-total["trace_pressure"],
                 blend=total["face"]-total["riemann"],
                 gravity_balance=b["gravity_balance"]-a["gravity_balance"])
    terms.update({k+"_sampling": total[k]-sampled[k] for k in sampled})
    rates = {k: v/length for k, v in terms.items()}
    ratios = {k: v/cooling for k, v in rates.items()}
    power = math.fsum(sampled.values())/length
    residual = storage+cooling-power
    for k, value in (("storage", storage), ("cooling", cooling), ("shear_power", power),
                     ("residual", residual)):
        close(value*length, original[k]*length, "original integrated "+k)
    close(terms["blend"], original["blend_over_cooling"]*cooling*length, "original integrated blend")
    closure = close(math.fsum(terms.values()), original["residual"]*length, "integrated residual")
    require(abs(original["pressure_error"]) < .001 and
            original["passed"] is (abs(original["residual"]) < .1*cooling), "changed radial decision")
    return dict(storage=storage, cooling=cooling, shear_power=power, residual=original["residual"],
                residual_over_cooling=original["residual_over_cooling"], original_passed=original["passed"],
                signed_rates=rates, over_cooling=ratios, integrated_closure=closure)


def decisions(cases):
    """Preserve each of the 22 failures, at all three cadences and on the same histories."""
    spans = ({f"{j}-{j+1}" for j in range(18)} | {"0-6", "6-12", "12-18", "0-12", "0-18"})
    require(cases.keys() == CASES.keys(), "case inventory")
    failed = []
    for key, case in cases.items():
        require(case["windows"].keys() == spans, key+" window inventory")
        for span, window in case["windows"].items():
            verdict = window["passed"]
            require(window["samples"].keys() == {str(r) for r in RATES}
                    and all(s["original_passed"] is verdict for s in window["samples"].values()),
                    key+"/"+span+" sampling verdict")
            if not verdict:
                failed.append(key+"/"+span)
    require(sorted(failed) == FAILED, "changed radial failures")
    return sorted(failed)


def summary(windows):
    """Report each unit once. Segment and prefix records are held separately."""
    units = []
    for j in range(18):
        w = windows[f"{j}-{j+1}"]
        fine = w["samples"]["64"]
        terms = fine["over_cooling"]
        largest = max(terms, key=lambda k: abs(terms[k]))
        units.append(dict(end=j+1, passed=w["passed"], ratio=fine["residual_over_cooling"],
                          dominant=largest, signed=terms[largest], blend=terms["blend"],
                          signed_sampling=math.fsum(v for k, v in terms.items() if k.endswith("_sampling"))))
    peaks = {}
    for key in units:
        span = f'{key["end"]-1}-{key["end"]}'
        for k, v in windows[span]["samples"]["64"]["over_cooling"].items():
            if k not in peaks or abs(v) > abs(peaks[k]["signed"]):
                peaks[k] = dict(end=key["end"], signed=v)
    return dict(units_64=units, peaks_64=peaks, failed_units=sum(not r["passed"] for r in units),
                dominant_failed_64=Counter(r["dominant"] for r in units if not r["passed"]),
                max_abs_closure=max(abs(s["integrated_closure"]) for w in windows.values()
                                    for s in w["samples"].values()),
                max_abs_identities={k: max(abs(w["errors"][k]) for w in windows.values())
                                    for k in windows["0-1"]["errors"]})


def baseline(e):
    def pinned(path, digest):
        data = path.read_bytes()
        require(sha256(data).hexdigest() == digest, "changed original "+path.name)
        return json.loads(data, object_pairs_hook=e.unique)

    meta = pinned(OLD/"rows"/"provenance.json", MANIFEST)
    binary = e.build(meta)
    e.check_inventory(meta["runs"], (p.name[:-7] for p in (OLD/"rows").glob("*.txt.gz")), 18)
    reports = {}
    for end, digest in REPORTS.items():
        old = pinned(OLD/f"through-{end}.json", digest)
        require(old["binary"] == binary and old["revision"] == meta["revision"] and old["through"] == end
                and old["cases"].keys() == e.inventory(end).keys()
                and old["passed"] is (end != 18) and old["numerical"] is (end != 18)
                and old["failed_windows"] == (FAILED if end == 18 else []), "original decision")
        if end == 18:
            require(old["transport"] is True, "lost original transport verdict")
        reports[end] = old["cases"]
    return meta, reports


def original(e, meta, name, cap, end):
    """Restore the native final LF for comparisons, retaining the pinned receipt checks."""
    job = meta["runs"][f"{name}-axis-{cap}-{end}"]
    for line in e.packet(OLD/"rows", job, meta["binaries"]["sheet-onset"], name, "axis", cap, end):
        if line.startswith("COMPLETE "):
            line += "\n"*job["trailing_lfs_removed"]
        yield line


def case(e, key, current, binary, meta, decisions_by_end, initial):
    name, cap = CASES[key]
    old = meta["binaries"]["sheet-onset"]
    gamma = e.d.fixed.GAMMA[name]
    observed = e.c.History(gamma)
    work, witness = [], Witness()
    lab = [math.fsum(cell[4] for cell in e.o.seed(e.o.N, gamma, "axis"))/AREA]

    def prefix(stop):
        return e.prefix(original(e, meta, name, cap, stop), original(e, meta, name, cap, stop-6),
                        name, "axis", cap, stop, old)

    # Each extended reader consumes its previous capture through COMPLETE and EOF,
    # including the gzip and native digest checks. The current build is separately
    # matched to every original line with only the validated identifiers masked.
    raw = matched(strip(current, work), prefix(18), name, cap, binary, old, witness, lab)
    legacy = e.d.read(observed.strip(raw), name, "axis", cap, 18, old, initial,
                      e.c.History(gamma).strip(prefix(12)), trace=True)
    measured = e.measure(observed, legacy, 18)
    for end in REPORTS:
        ref = decisions_by_end[end][f"{name}-axis-{cap}-{end}"]
        require(ref["windows"].keys() == e.spans(end)
                and all(measured["windows"][k] == w for k, w in ref["windows"].items())
                and measured["legacy"]["checkpoints"][end] == ref["legacy"]["checkpoints"][str(end)],
                key+" earlier physical decision or checkpoint")
    require(len(lab) == 4 and len(work) == 18 and work[-1]["last_step"] == legacy["steps"],
            key+" observations")
    lab_errors = {str(b): close(math.fsum(w["d_lab"] for w in work[b-6:b]),
                                lab[b//6]-lab[b//6-1], "checkpoint lab energy")
                  for b in REPORTS}
    windows = {}
    for span, prior in measured["windows"].items():
        a, b = map(int, span.split("-"))
        rows = observed.fine[a*64:b*64+1]
        total, errors = balance(work[a:b], rows[0], rows[-1], gamma)
        samples = {}
        for rate in RATES:
            selected = rows[::64//rate]
            require(len(selected) == (b-a)*rate+1 and all(r["t"] == a+i/rate for i, r in enumerate(selected)),
                    "trapezoid inventory")
            samples[str(rate)] = decompose(total, selected, gamma, prior["samples"][str(rate)])
        windows[span] = dict(passed=prior["passed"], samples=samples, errors=errors,
                             pressure={k: row["pressure_error"] for k, row in prior["samples"].items()},
                             accepted_pressure_error=prior["accepted"]["pressure_error"])
    return dict(steps=legacy["steps"], accepted_stages=3*legacy["steps"],
                rejected=legacy["attempts"]-legacy["steps"], rollback=witness.rollback,
                checkpoints=witness.checkpoints, lab_energies=lab, lab_errors=lab_errors,
                max_stage_error={k: max(w[k] for w in work) for k in MAXIMA},
                work=work, windows=windows, summary=summary(windows))


def review(directory):
    sys.path.insert(0, str(OLD))
    import extended as e

    old, reports = baseline(e)
    source = (directory/"provenance.json").read_bytes()
    meta = json.loads(source, object_pairs_hook=e.unique)
    binary = inventory(meta, (p.name for p in directory.glob("*.txt.gz")))
    fixed = e.d.references()
    cases, inputs = {}, {}
    for key, (name, cap) in CASES.items():
        job = meta["runs"][key]
        current = packet((directory/(key+".txt.gz")).read_bytes(), job, binary, key)
        cases[key] = case(e, key, current, binary, old, reports, fixed[name+"-axis"][:1])
        inputs[key] = {k: job[k] for k in ("archived_sha256", "output_sha256")}
    failed = decisions(cases)
    return dict(binary=binary, revision=meta["revision"], manifest_sha256=sha256(source).hexdigest(),
                inputs=inputs, original=dict(reports_sha256=REPORTS, manifest_sha256=MANIFEST,
                                            binary=old["binaries"]["sheet-onset"], revision=old["revision"],
                                            passed=False, numerical=False, transport=True),
                cases=cases, failed_windows=failed, failed_count=len(failed),
                windows=sum(len(v["windows"]) for v in cases.values()),
                accounting_verified=True, physical_passed=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(review(args.rows), indent=2, allow_nan=False, sort_keys=True))
    except (OSError, EOFError, ValueError, TypeError, IndexError, KeyError, ArithmeticError, zlib.error) as exc:
        parser.exit(2, f"invalid stage-work audit: {exc}\n")
