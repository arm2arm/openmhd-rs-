"""Aggregate a complete, hash-bound two-field comparison on REANA."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys


def digest(raw):
    return sha256(raw).hexdigest()


def write(name, data):
    Path(name).write_text(json.dumps(data, sort_keys=True, indent=2, allow_nan=False)+"\n")
    print(name, digest(Path(name).read_bytes()))


def reduce(checksum):
    raw = Path("plan.json").read_bytes()
    if sys.platform != "linux" or digest(raw) != checksum:
        raise ValueError("execution environment or plan")
    plan = json.loads(raw)
    for name, expected in plan["inputs"].items():
        if digest(Path(name).read_bytes()) != expected:
            raise ValueError(name)
    inputs = json.loads(Path("records.json").read_bytes())
    build = inputs["build"]
    assert build["revision"] == plan["revision"] and build["plan"] == plan["build"]
    assert inputs["run"]["status"] == "finished"
    records = inputs["records"]
    receipts = dict(source=plan["revision"], inputs=plan["inputs"], plan=checksum,
                    build=build, build_run=inputs["run"], cases={})
    epochs = {f"q{j}": 10**(-j/8) for j in range(9)} | {"a200": .2, "a205": .205}
    cases = {mode+"-"+key: dict(mode=mode, a=a) for mode in ("zero", "synthetic")
             for key, a in epochs.items()}
    tests = {f"control-{i}": dict(test=t) for i, t in enumerate(build["methods"]["tests"])}
    assert len(tests) == 6 and set(records) == set(tests) | set(cases)
    errors, failures, rows, selected = {}, {}, [], {}
    for key, case in (tests | cases).items():
        record = records[key]
        result = record["result"]
        request = result["plan"]
        assert request["case"] == case and request["build"] == plan["build"]
        assert request["revision"] == plan["revision"] and record["run"]["status"] == "finished"
        assert request["binary"] == build["tests" if key in tests else "solver"]
        receipts["cases"][key] = dict(run=record["run"], log=result["log_sha256"],
            result=record["sha256"], plan=result["plan_sha256"], seconds=result["seconds"],
            passed=result["passed"], inputs=request["inputs"])
        if key in tests:
            assert result["passed"]
            continue
        if result["failures"]:
            failures[key] = result["failures"]
        for quantity, error in result["errors"].items():
            errors[quantity] = max(error, errors.get(quantity, 0.))
        selected[key] = dict(targets=result["targets"], checks=result["errors"], joins={})
        for name in ("fixed", "published", "ionized", "atomic", "thermal"):
            join = result["joins"].get(name)
            row = dict(case=key, scale=case["a"], rule=name, measured=bool(join))
            if join:
                (_, _, h, temperature, energy, pressure) = join["samples"][0]
                thermal = join["thermal"]
                slopes = join.get("slopes", [None, None])
                row.update(n_H_cm3=join["n"], ordinary_roots=len(thermal),
                           thermal_K=thermal[0]["t"] if len(thermal) == 1 else None,
                           h=h, hot_K=temperature, u_J_kg=energy, pressure_Pa=pressure,
                           jump_ionized=join["jump"]["ionized"], jump_atomic=join["jump"]["atomic"],
                           jump_thermal=join["jump"].get("thermal"), dense_cool=join["regimes"][1],
                           densities=join["rows"], min_slope=slopes[0], max_slope=slopes[1],
                           peak_residual=join["peak"])
                selected[key]["joins"][name] = dict(regimes=join["regimes"], thermal=thermal,
                                                    samples=join["samples"])
            rows.append(row)
    summary = dict(source=plan["revision"], comparisons=len(cases), failures=failures, errors=errors,
                   sample_columns=["k", "n_H_cm3", "h", "hot_K", "u_J_kg", "pressure_Pa"],
                   fields={}, evidence=selected)
    for field in ("zero", "synthetic"):
        values = [r for r in rows if r["case"].startswith(field+"-") and r["measured"]]
        summary["fields"][field] = {}
        for rule in ("fixed", "published", "ionized", "atomic", "thermal"):
            group = [r for r in values if r["rule"] == rule]
            stats = dict(epochs=len(group), densities=sum(r["densities"] for r in group),
                         entries=sum(r["dense_cool"] == "Entry" for r in group))
            for metric in ("n_H_cm3", "jump_ionized", "jump_atomic", "jump_thermal", "thermal_K",
                           "hot_K", "min_slope", "max_slope", "peak_residual"):
                observed = [r[metric] for r in group if r[metric] is not None]
                if observed:
                    stats[metric] = [min(observed), max(observed)]
            summary["fields"][field][rule] = stats
    with Path("comparison.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    receipts["comparison.csv"] = digest(Path("comparison.csv").read_bytes())
    write("overview.json", summary)
    receipts["overview.json"] = digest(Path("overview.json").read_bytes())
    write("receipts.json", receipts)
    print("Cases with failed checks", failures)


if __name__ == "__main__":
    reduce(sys.argv[1])
