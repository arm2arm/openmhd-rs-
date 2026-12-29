#!/usr/bin/env python3
"""Replay the source-balanced sheet ladder, including each accepted stage-work integral."""
import argparse
from hashlib import sha256
from itertools import tee
import json
import math
from pathlib import Path
import re
import sys
import zlib

OLD = Path(__file__).resolve().parents[1]/"extended"
if (OLD/"extended.py").is_file():
    sys.path[:0] = [str(OLD), str(OLD/"stages")]
import extended as e
import stages as s

require = e.require


def inventory(jobs, archives, through):
    selected = e.inventory(through)
    physical = {k for k, job in jobs.items() if k.startswith(("g2-", "g53-", "control-"))
                or job["args"][2:3] == ["./solver"] or job["group"].startswith("bsh27r")}
    require(selected.keys() <= physical == set(archives) <= e.inventory(18).keys(),
            "incomplete or unexpected balanced histories")
    return selected


def packet(directory, job, binary, name, mode, cap, end):
    """Validate the new command and header before adapting them to the older receipt reader."""
    args = ["timeout", "5400", "./solver", "balanced", name, mode, str(cap), str(end)]
    require(job["args"] == args and job["group"] == f"bsh27r{end}"
            and all(type(job[k]) is int for k in ("return_code", "cpu", "threads", "trailing_lfs_removed")),
            "balanced command or resources")
    args[3] = "cadence"
    stream = e.packet(directory, dict(job, args=args), binary, name, mode, cap, end)
    require(next(stream, "") == f"SHEET_BALANCED_V1 {name} {mode} {cap} {end} {binary}\n",
            "balanced header")
    yield e.header(name, mode, cap, end, binary)
    for line in stream:
        if line.startswith("COMPLETE "):
            line += "\n"*job["trailing_lfs_removed"]
            require(re.fullmatch(r"COMPLETE [0-9a-f]{64}\n", line), "native completion")
        require(line.endswith("\n") and "\r" not in line, "native line ending")
        yield line


def initial(current, old, name, mode, cap, binary, prior):
    """The two operators share a seed. Their first attempted steps can differ."""
    require(next(current, "") == e.header(name, mode, cap, 6, binary)
            and next(old, "") == e.header(name, mode, cap, 6, prior), "seed headers")
    yield e.header(name, mode, cap, 6, binary)
    for tag in ("COLUMNS", "THERM", "FINE", "ROW"):
        line = next(current, "")
        require(line.startswith(tag+" ") and line == next(old, None), "changed initial "+tag)
        yield line
    for _ in old:  # Exhaust the pinned packet to verify the native output hash.
        pass
    yield from current


class Ledger:
    """Remove only the WORK rows. Leave the entire clock and cell stream for the earlier readers."""

    def __init__(self, end, *, n=e.o.N):
        self.end, self.n = end, n
        self.work, self.lab = [], []

    def strip(self, lines):
        last, energy = 0, []
        for line in lines:
            require(not line.startswith("WORK"), "unexpected WORK position")
            if line.startswith("ROW "):
                parts = line.split()
                t = float(parts[1])
                if t > 0 and t.is_integer():
                    require(t == len(self.work)+1 <= self.end, "missing unit boundary")
                    first, last = last+1, int(parts[2])
                    self.work.append(s.parse(next(lines, ""), int(t), first, last))
            elif line.startswith("CELL "):
                energy.append(float(line.split()[-1]))
            elif line.startswith("CHECKPOINT "):
                require(len(energy) == self.n**2 and len(self.work) == 6*(len(self.lab)+1),
                        "lab energy checkpoint")
                self.lab.append(math.fsum(energy)/s.AREA)
                energy.clear()
            yield line
        require(len(self.work) == self.end and 6*len(self.lab) == self.end and not energy,
                "incomplete unit work or checkpoints")

    def measure(self, history, case, initial_lab):
        legacy = case["legacy"]
        require(len(set(legacy["checkpoints"].values())) == self.end//6
                and self.work[-1]["last_step"] == legacy["steps"], "distinct checkpoints or steps")
        lab = [initial_lab, *self.lab]
        errors = {str(b): s.close(math.fsum(w["d_lab"] for w in self.work[b-6:b]),
                                  lab[b//6]-lab[b//6-1], "checkpoint lab energy")
                  for b in range(6, self.end+1, 6)}
        windows = {}
        for span, window in case["windows"].items():
            a, b = map(int, span.split("-"))
            rows = history.fine[a*64:b*64+1]
            total, checks = s.balance(self.work[a:b], rows[0], rows[-1], history.gamma)
            samples = {str(r): decompose(total, rows[::64//r], history.gamma, window["samples"][str(r)])
                       for r in s.RATES}
            windows[span] = dict(errors=checks, samples=samples, passed=window["passed"])
        return dict(work=self.work, lab_energies=lab, lab_errors=errors, windows=windows,
                    max_stage_error={k: max(w[k] for w in self.work) for k in s.MAXIMA})


def decompose(total, rows, gamma, sample):
    """Use the stage identities even when a pressure or energy measurement fails."""
    left, right = rows[0], rows[-1]
    width = right["t"]-left["t"]
    require(width > 0 and (left["t"], right["t"]) == (sample["start"], sample["end"]),
            "work sample coverage")
    cooling = right["cooled"]-left["cooled"]
    require(cooling > 0, "work cooling")
    storage = ((right["pressure"]-left["pressure"])/(gamma-1)
               + math.fsum(right[k]-left[k] for k in ("kinetic", "magnetic", "potential")))
    signed = dict(advection=total["trace_adv"]-total["reynolds"], pressure=total["trace_pressure"],
                  riemann=total["riemann"]-total["trace_adv"]-total["trace_pressure"],
                  blend=total["face"]-total["riemann"],
                  gravity_balance=right["gravity_balance"]-left["gravity_balance"])
    sampled = {}
    for k in ("reynolds", "viscous", "gravity"):
        sampled[k] = s.S*math.fsum((a[k]+b[k])*(b["t"]-a["t"])/2 for a, b in zip(rows, rows[1:]))
        s.close(sampled[k], width*s.S*sample[k], "integrated "+k)
        signed[k+"_sampling"] = total[k]-sampled[k]
    power = math.fsum(sampled.values())
    for k, measured in (("storage", storage), ("cooling", cooling), ("shear_power", power),
                        ("residual", storage+cooling-power)):
        s.close(measured, width*sample[k], "integrated "+k)
    s.close(signed["blend"], sample["blend_over_cooling"]*cooling, "integrated blend")
    closure = s.close(math.fsum(signed.values()), width*sample["residual"], "integrated residual")
    return dict(signed_rates={k: v/width for k, v in signed.items()},
                over_cooling={k: v/cooling for k, v in signed.items()}, integrated_closure=closure,
                residual_over_cooling=sample["residual_over_cooling"], passed=sample["passed"])


def review(directory, through):
    old, _ = s.baseline(e)
    source = (directory/"provenance.json").read_bytes()
    meta = json.loads(source, object_pairs_hook=e.unique)
    binary, jobs = e.build(meta), meta["runs"]
    selected = inventory(jobs, (p.name[:-7] for p in directory.glob("*.txt.gz")), through)
    fixed, cases = e.d.references(), {}
    for key, (name, mode, cap, end) in selected.items():
        gamma = e.d.fixed.GAMMA[name]
        current = packet(directory, jobs[key], binary, name, mode, cap, end)
        history, ledger = e.c.History(gamma), Ledger(end)
        previous = None
        if end == 6:
            prior = old["binaries"]["sheet-onset"]
            archived = e.packet(OLD/"rows", old["runs"][key], prior, name, mode, cap, end)
            raw = initial(current, archived, name, mode, cap, binary, prior)
        else:
            short = f"{name}-{mode}-{cap}-{end-6}"
            earlier, filtered = tee(packet(directory, jobs[short], binary, name, mode, cap, end-6))
            # Compare before stripping WORK, THERM and FINE, including every native digest.
            raw = e.prefix(current, earlier, name, mode, cap, end, binary)
            previous = e.c.History(gamma).strip(Ledger(end-6).strip(filtered))
        legacy = e.d.read(history.strip(ledger.strip(raw)), name, mode, cap, end, binary,
                          fixed[name+"-"+mode][:1], previous, trace=True)
        case = e.measure(history, legacy, end)
        case["physical_identity_through"] = 0
        lab0 = math.fsum(c[4] for c in e.o.seed(e.o.N, gamma, mode))/s.AREA
        case["stage_work"] = ledger.measure(history, case, lab0)
        if end > 6:
            for field in ("windows", "stage_work"):
                new, prev = case[field], cases[short][field]
                if field == "stage_work":
                    new, prev = new["windows"], prev["windows"]
                require(all(new[k] == w for k, w in prev.items()), key+" changed prefix measurements")
        cases[key] = case
    failed = sorted(key+"/"+span for key, case in cases.items() for span, w in case["windows"].items()
                    if not w["passed"])
    screens, score = e.transport(cases, through)
    return dict(through=through, binary=binary, revision=meta["revision"],
                manifest_sha256=sha256(source).hexdigest(),
                baseline=dict(manifest_sha256=s.MANIFEST, reports_sha256=s.REPORTS,
                              binary=old["binaries"]["sheet-onset"], revision=old["revision"],
                              passed=False, numerical=False, transport=True, failed_windows=s.FAILED),
                cases=cases, failed_windows=failed, failed_windows_16=e.coarse_failures(cases),
                absolute_cap_changes=e.cap_differences(cases, through), screens=screens,
                numerical=not failed, transport=score, passed=not failed and score is not False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", required=True, choices=e.o.ENDS, type=int)
    args = parser.parse_args()
    try:
        result = review(args.rows, args.through)
        print(json.dumps(result, indent=2, allow_nan=False, sort_keys=True))
    except (OSError, EOFError, ValueError, TypeError, IndexError, KeyError, ArithmeticError, zlib.error) as exc:
        parser.exit(2, f"invalid balanced sheet history: {exc}\n")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
