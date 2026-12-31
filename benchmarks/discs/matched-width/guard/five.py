"""Independently compare restored 512² histories to pinned 533b933fe rows. See FIVE.md."""
import argparse
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parent/"sheet"/"533b933f"/"runs"
CASES = {
    "2-10-512-1": "4184a99606f3a261930e99147ce359f68ce9852bc00bfee2eaa533842d5ee595",
    "2-20-512-1": "3921030b883589e2fa2072a0efe4203cf245b1c32a047880ad92b4e339be1ed0",
    "2-50-512-1": "32f1858c98ad071213107fff78c05dc09c53ede9fa70d357552d96d9d23a2686",
    "53-20-512-1": "2ce0eaa344ab807628a02868f22bc72f779c503749e7d6ac097e90b6b55ffff8",
    "53-50-512-1": "440d37e6250d38bd1a267886f69d9107e2f73b49df3f57ecbc4dab5ffd6499bf",
}
BASE = "t steps halved pressure q reynolds gravity viscous kinetic potential cooled rho_min rho_max p_min open seconds"
FAST = BASE.replace("kinetic potential cooled", "maxwell kinetic magnetic potential cooled ohmic").replace(
    "open seconds", "open divergence seconds")
CLOCK = ("steps", "halved")
EXTREMA = ("rho_min", "rho_max", "p_min")
TOTALS = ("pressure", "q", "reynolds", "gravity", "viscous", "kinetic", "potential", "cooled")
MAGNETIC = ("maxwell", "magnetic", "ohmic", "divergence")
FIELD = re.compile(r"-?[0-9]\.[0-9]{9}e[+-]?[0-9]{1,3}")
BUDGET = Decimal("1e-10")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read(raw, header):
    if not raw.endswith(b"\n"):
        raise ValueError(f"line {raw.count(bytes([10]))+1}: incomplete final row")
    head, *lines = raw.decode("ascii").splitlines()
    fields = header.split()
    if head.split("\t") != fields or not lines:
        raise ValueError("line 1: wrong header or no measurements")
    rows = []
    for n, line in enumerate(lines):
        cells = line.split("\t")
        where = f"line {n+2}, expected time {n/4:g}"
        if len(cells) != len(fields) or n > 2400:
            raise ValueError(f"{where}: wrong column count or excess rows")
        r = {}
        for k, token in zip(fields, cells):
            if k in CLOCK:
                valid = re.fullmatch(r"[0-9]{1,20}", token)
            elif k in ("t", "seconds"):
                valid = re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", token)
            else:
                valid = FIELD.fullmatch(token)
            if not valid:
                raise ValueError(f"{where}: malformed {k} = {token!r}")
            r[k] = Decimal(token)
            if not r[k].is_finite() or not (abs(r[k]) <= Decimal("1.7976931348623157e308")):
                raise ValueError(f"{where}: nonfinite {k} = {token!r}")
        if r["t"] != Decimal(n)/4:
            raise ValueError(f"{where}: actual time {r['t']}")
        rows.append(r)
    return rows


def summary(rows):
    violations = {}
    for i, r in enumerate(rows):
        def require(condition, key):
            if not condition and key not in violations:
                violations[key] = dict(line=i+2, time=float(r["t"]), row={k: str(v) for k, v in r.items()})

        for k in ("rho_min", "pressure", "p_min", "q"):
            require(r[k] > 0, k)
        require(r["rho_max"] >= r["rho_min"], "density range")
        require(r["p_min"] <= r["pressure"], "pressure range")
        require(r["kinetic"] >= 0, "kinetic")
        require(r["cooled"] >= (rows[i-1]["cooled"] if i else 0), "cooled")
        for k in MAGNETIC:
            require(r.get(k, 0) == 0, k)
        require(0 <= r["open"] <= BUDGET, "open")
        if i:
            require(r["steps"] > rows[i-1]["steps"], "steps")
            require(r["halved"] >= rows[i-1]["halved"], "halved")
        else:
            require(r["steps"] == r["halved"] == 0, "initial counters")
    last = rows[-1]
    repeated = last["halved"]/last["steps"] if last["steps"] else None
    if last["t"] == 600:
        require(repeated is not None and repeated <= Decimal("0.05"), "repeated")
    return dict(rows=len(rows), end=float(last["t"]), steps=int(last["steps"]), halved=int(last["halved"]),
                repeated=float(repeated) if repeated is not None else None, violations=violations,
                max_open=str(max(r["open"] for r in rows)), min_pressure=str(min(r["p_min"] for r in rows)),
                min_density=str(min(r["rho_min"] for r in rows)), peak_density=str(max(r["rho_max"] for r in rows)))


def compare(old, new):
    groups = {k: {} for k in ("clocks", "extrema", "one_digit", "beyond_print", "budget")}
    first = {}
    for i, (a, b) in enumerate(zip(old, new)):
        for k in CLOCK+EXTREMA+TOTALS+("open",):
            if a[k] == b[k]:
                continue
            delta = abs(a[k]-b[k])
            where = dict(line=i+2, time=float(a["t"]), field=k, reference=str(a[k]), candidate=str(b[k]))
            if k in TOTALS:
                unit = Decimal(1).scaleb(min(a[k].as_tuple().exponent, b[k].as_tuple().exponent))
                where["one_digit"] = str(unit)
                kind = "one_digit" if delta <= unit else "beyond_print"
            else:
                kind = "clocks" if k in CLOCK else "extrema" if k in EXTREMA else "budget"
            first.setdefault(kind, where)
            entry = groups[kind].setdefault(k, dict(count=0, first=where, max_abs="0"))
            entry["count"] += 1
            if delta > Decimal(entry["max_abs"]):
                entry.update(max_abs=str(delta), largest=where)
    hard = [first[k] for k in ("clocks", "extrema", "beyond_print") if k in first]
    coverage = len(new) >= len(old)
    valid = not (summary(old)["violations"] or summary(new)["violations"])
    state = "failed" if hard or not valid else "covered" if coverage else "incomplete"
    return dict(status=state, overlap_rows=min(len(new), len(old)), reference_covered=coverage,
                clocks_equal_on_overlap=not groups["clocks"], physical_checks=valid,
                exact_science_on_overlap=not hard and not groups["one_digit"],
                print_science_on_overlap=not hard, budget_exact_on_overlap=not groups["budget"],
                first_split=min(hard, key=lambda x: x["line"], default=None), first=first, differences=groups)


def history(folder):
    plain = folder/"history.tsv"
    if plain.exists():
        return plain.read_bytes()
    return gzip.decompress((folder/"history.tsv.gz").read_bytes())


def capture(case, mode):
    gas = case.split("-")[0]
    resumed = not (gas == "53" and mode == "conditional")
    label = ("cont1" if resumed else "")+mode+gas
    group = ("extg1r" if resumed else "gr1")+mode[0]+gas
    r, = json.loads((HERE/"logs"/(group+".json")).read_bytes())
    raw = (HERE/"logs"/(label+".txt")).read_bytes()
    d = json.loads(raw)
    binary = ("9c4b3557854ab098dce2739bd3a9dbb3b8ed05b0f1f97ae308402f7399218eba" if mode == "unconditional"
              else "7fed3e9da69658b143211f55b7a676d59de83767231c3b0fac033071efa19ff3")
    if (r["output_sha256"] != digest(raw) or r["inputs"]["solver"] != binary or d["binary"] != binary
            or d["args"][3:7] != ["2" if gas == "2" else "5/3", "20", "512", "1"]
            or d["rc"] or not d["log"].startswith("COMPLETE ")):
        raise ValueError("wrong captured job")
    return d["history"].encode(), r["name"]


def audit(case, reference, folder=None, mode=None):
    out = {}
    try:
        raw = history(reference/case)
        out["reference_sha256"] = digest(raw)
        if digest(raw) != CASES[case]:
            raise ValueError("reference SHA-256 mismatch")
        old = read(raw, BASE)
        out["reference"] = summary(old)
        if mode:
            raw, out["workflow"] = capture(case, mode)
        else:
            try:
                raw = history(folder/case)
            except FileNotFoundError:
                return dict(out, status="incomplete", reason="missing candidate")
        out["candidate_sha256"] = digest(raw)
        new = read(raw, FAST)
        out["candidate"] = summary(new)
        out.update(compare(old, new))
        return out
    except (OSError, EOFError, ValueError, KeyError) as e:
        return dict(out, status="failed", error=str(e))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path)
    parser.add_argument("--reference", type=Path, default=REFERENCE)
    parser.add_argument("--captures", action="store_true")
    args = parser.parse_args()
    if args.captures == bool(args.folder):
        parser.error("supply one candidate root or --captures")
    if args.captures:
        cases = {mode+" "+k: audit(k, args.reference, mode=mode) for mode in ("conditional", "unconditional")
                 for k in CASES if "-20-" in k}
    else:
        cases = {k: audit(k, args.reference, folder=args.folder) for k in CASES}
    states = {v["status"] for v in cases.values()}
    status = "failed" if "failed" in states else "incomplete" if "incomplete" in states else "covered"
    print(json.dumps(dict(status=status, cases=cases, captures=args.captures,
                          audit_sha256=digest(Path(__file__).read_bytes())), indent=2, sort_keys=True))
    return {"covered": 0, "failed": 1, "incomplete": 2}[status]


if __name__ == "__main__":
    sys.exit(main())
